"""Registro local de proyectos y espacios de trabajo aislados de UMA.

El navegador solo puede seleccionar proyectos ya registrados. El alta y la baja
se realizan desde el CLI local del operador. El registro nunca se expone con
rutas absolutas ni permite navegar fuera de la raíz registrada.
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import os
import secrets
import stat
import sys
import time
from pathlib import Path

MAX_PROJECTS = 100
MAX_ENTRIES = 300
MAX_FILE_BYTES = 256 * 1024
MAX_REGISTRY_BYTES = 1024 * 1024
MAX_SEARCH_DIRS = 200
MAX_SEARCH_FILES = 500
MAX_SEARCH_BYTES = 8 * 1024 * 1024
MAX_SEARCH_RESULTS = 100
MAX_SEARCH_QUERY = 200
PROTECTED_PARTS = {
    ".git", ".uma", ".ssh", ".aws", ".config", ".gnupg",
    ".npm", ".pki", "keychains", "node_modules", ".venv",
    "venv", "__pycache__", ".cache",
}
PROTECTED_PREFIXES = (".env",)
PROTECTED_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore")
PROTECTED_NAMES = {"credentials", "id_rsa", "id_ed25519", "known_hosts"}


class ProjectError(Exception):
    """Error seguro del registro o del explorador de proyectos."""


def _safe_component(value: str) -> bool:
    low = value.lower()
    return (low not in PROTECTED_PARTS
            and not any(low.startswith(prefix) for prefix in PROTECTED_PREFIXES)
            and low not in PROTECTED_NAMES
            and not any(low.endswith(suffix) for suffix in PROTECTED_SUFFIXES))


class ProjectRegistry:
    def __init__(self, state_dir=None):
        self.state_dir = Path(state_dir or (Path.home() / ".uma")).expanduser()
        if self.state_dir.is_symlink():
            raise ProjectError("La carpeta de estado no puede ser un enlace simbólico")
        self.state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.state_dir.is_dir() or self.state_dir.is_symlink():
            raise ProjectError("La carpeta de estado no es segura")
        os.chmod(self.state_dir, 0o700)
        self.file = self.state_dir / "projects.json"
        self.projects = []
        self.active_id = None
        self._load()

    def _load(self):
        if not hasattr(os, "O_NOFOLLOW"):
            raise ProjectError("El sistema no permite abrir el registro sin seguir enlaces")
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0) | os.O_NOFOLLOW
        try:
            fd = os.open(str(self.file), flags)
        except FileNotFoundError:
            raw = {}
        except OSError:
            raise ProjectError("El registro de proyectos no se puede abrir de forma segura") from None
        else:
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_REGISTRY_BYTES:
                    raise ProjectError("El registro de proyectos no es regular o supera el límite")
                os.fchmod(fd, 0o600)
                chunks = []
                total = 0
                while total <= MAX_REGISTRY_BYTES:
                    chunk = os.read(fd, min(65536, MAX_REGISTRY_BYTES + 1 - total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                if total > MAX_REGISTRY_BYTES:
                    raise ProjectError("El registro de proyectos supera el límite")
                try:
                    raw = json.loads(b"".join(chunks).decode("utf-8"))
                except (ValueError, UnicodeError, RecursionError):
                    raise ProjectError("El registro de proyectos está dañado; se conserva sin sobrescribir") from None
            finally:
                os.close(fd)
        if (not isinstance(raw, dict)
                or not isinstance(raw.get("projects", []), list)
                or len(raw.get("projects", [])) > MAX_PROJECTS
                or ("active_id" in raw and raw["active_id"] is not None
                    and not isinstance(raw["active_id"], str))):
            raise ProjectError("El registro de proyectos tiene una estructura no válida; se conserva sin sobrescribir")
        rows = raw.get("projects", [])
        active = raw.get("active_id")
        clean = []
        for item in rows[:MAX_PROJECTS] if isinstance(rows, list) else []:
            if not isinstance(item, dict):
                continue
            pid, name, path = item.get("id"), item.get("name"), item.get("path")
            if (not isinstance(pid, str) or len(pid) != 16
                    or not isinstance(name, str) or not name
                    or not isinstance(path, str)):
                continue
            try:
                resolved = Path(path).expanduser().resolve(strict=True)
                if not resolved.is_dir() or not self._root_allowed(resolved):
                    continue
            except (OSError, RuntimeError):
                continue
            clean.append({
                "id": pid, "name": name[:48], "path": str(resolved),
                "created": item.get("created") if isinstance(item.get("created"), (int, float)) else time.time(),
            })
        self.projects = clean
        self.active_id = active if any(p["id"] == active for p in clean) else (clean[0]["id"] if clean else None)
        if self.projects and self.active_id != active:
            self._save()

    def _save(self):
        if self.state_dir.is_symlink():
            raise ProjectError("La carpeta de estado dejó de ser segura")
        self.state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.state_dir.is_dir() or self.state_dir.is_symlink():
            raise ProjectError("La carpeta de estado dejó de ser segura")
        os.chmod(self.state_dir, 0o700)
        payload = json.dumps({"version": 1, "active_id": self.active_id,
                              "projects": self.projects}, ensure_ascii=False, separators=(",", ":"))
        temp = self.state_dir / (".projects-%d-%s.tmp" % (os.getpid(), secrets.token_hex(4)))
        fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(str(temp), str(self.file))
            try:
                directory_fd = os.open(str(self.state_dir), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                pass
        finally:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass

    def _root_allowed(self, root: Path) -> bool:
        if root == Path(root.anchor) or root == Path.home().resolve():
            return False
        if any(not _safe_component(part) for part in root.parts if part not in (root.anchor,)):
            return False
        home = Path.home().resolve()
        if home in root.parents and root == home:
            return False
        return True

    @staticmethod
    def _clean_name(value):
        if not isinstance(value, str):
            raise ProjectError("Nombre de proyecto no válido")
        name = " ".join(value.split()).strip()
        if not 2 <= len(name) <= 48 or any(ord(ch) < 32 for ch in name):
            raise ProjectError("El nombre debe tener entre 2 y 48 caracteres")
        if name in (".", "..") or "/" in name or "\\" in name:
            raise ProjectError("El nombre contiene caracteres no permitidos")
        return name

    def add(self, name, path):
        name = self._clean_name(name)
        try:
            root = Path(path).expanduser().resolve(strict=True)
        except (OSError, RuntimeError):
            raise ProjectError("La carpeta del proyecto no existe o no es accesible") from None
        if not root.is_dir():
            raise ProjectError("La ruta debe ser una carpeta")
        if not self._root_allowed(root):
            raise ProjectError("No se permite registrar esta ubicación protegida")
        if len(self.projects) >= MAX_PROJECTS:
            raise ProjectError("Se alcanzó el máximo de proyectos registrados")
        if any(p["name"].casefold() == name.casefold() for p in self.projects):
            raise ProjectError("Ya existe un proyecto con ese nombre")
        for item in self.projects:
            existing = Path(item["path"])
            if root == existing or root in existing.parents or existing in root.parents:
                raise ProjectError("Los espacios de trabajo no pueden superponerse")
        record = {"id": secrets.token_hex(8), "name": name,
                  "path": str(root), "created": time.time()}
        self.projects.append(record)
        if not self.active_id:
            self.active_id = record["id"]
        self._save()
        return self.public_record(record)

    def remove(self, project_id):
        item = self.get(project_id)
        self.projects = [p for p in self.projects if p["id"] != item["id"]]
        if self.active_id == item["id"]:
            self.active_id = self.projects[0]["id"] if self.projects else None
        self._save()
        return {"removed": item["id"], "active_id": self.active_id}

    def get(self, project_id=None):
        pid = project_id or self.active_id
        if not isinstance(pid, str):
            raise ProjectError("No hay un proyecto activo")
        for item in self.projects:
            if item["id"] == pid:
                root = Path(item["path"])
                try:
                    current = root.resolve(strict=True)
                except OSError:
                    raise ProjectError("La carpeta del proyecto ya no está disponible") from None
                if current != root or not current.is_dir():
                    raise ProjectError("La raíz del proyecto cambió; vuelve a registrarla")
                return dict(item)
        raise ProjectError("Proyecto no encontrado")

    def activate(self, project_id):
        item = self.get(project_id)
        self.active_id = item["id"]
        self._save()
        return self.public_record(item)

    def public_record(self, item):
        root = Path(item["path"])
        try:
            display = str(root.relative_to(Path.home().resolve()))
            if not display:
                display = root.name
        except ValueError:
            display = "…/" + root.name
        return {"id": item["id"], "name": item["name"], "location": display,
                "created": item["created"], "active": item["id"] == self.active_id}

    def refresh(self):
        """Recarga el registro para reflejar altas/bajas hechas por el CLI en otro proceso."""
        self._load()
        return self.list_projects()

    def list_projects(self):
        return {"projects": [self.public_record(p) for p in self.projects],
                "active_id": self.active_id, "limit": MAX_PROJECTS}

    def _safe_path(self, project, relative):
        if (not isinstance(relative, str) or len(relative) > 1024 or "\0" in relative or "\\" in relative):
            raise ProjectError("Ruta no válida")
        rel = Path(relative)
        if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
            raise ProjectError("Ruta fuera del proyecto")
        if any(not _safe_component(part) for part in rel.parts if part not in (".",)):
            raise ProjectError("Ruta protegida")
        root = Path(project["path"])
        candidate = root if relative in ("", ".") else root / rel
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, ValueError, RuntimeError):
            raise ProjectError("Ruta fuera del proyecto o inexistente") from None
        # No se siguen enlaces simbólicos, ni siquiera si apuntan dentro de la raíz.
        current = root
        for part in rel.parts if relative not in ("", ".") else ():
            current = current / part
            if current.is_symlink():
                raise ProjectError("No se permiten enlaces simbólicos")
        return resolved

    def workspace_list(self, project_id=None, relative="."):
        project = self.get(project_id)
        base = self._safe_path(project, relative)
        if not base.is_dir():
            raise ProjectError("La ruta no es una carpeta")
        entries = []
        def candidates():
            for item in base.iterdir():
                if not _safe_component(item.name) or item.is_symlink():
                    continue
                try:
                    info = item.stat()
                except OSError:
                    continue
                if item.is_dir():
                    kind = "directory"
                elif item.is_file():
                    kind = "file"
                else:
                    continue
                yield item, kind, info
        try:
            children = heapq.nsmallest(
                MAX_ENTRIES, candidates(),
                key=lambda row: (row[1] != "directory", row[0].name.casefold())
            )
        except OSError:
            raise ProjectError("No se pudo leer esta carpeta") from None
        for item, kind, info in children:
            readable = False
            if kind == "file":
                readable = info.st_size <= MAX_FILE_BYTES
                if readable:
                    try:
                        sample = item.read_bytes()[:4096]
                        sample.decode("utf-8")
                        readable = b"\0" not in sample
                    except (OSError, UnicodeError):
                        readable = False
            entries.append({"name": item.name, "type": kind,
                            "size": info.st_size if kind == "file" else None,
                            "modified": info.st_mtime, "readable": readable})
        return {"project_id": project["id"], "project": project["name"],
                "path": "." if relative in ("", ".") else str(Path(relative)),
                "entries": entries}

    def _open_project_file(self, project, relative):
        """Abre un archivo regular bajo la raíz sin seguir symlinks en POSIX."""
        root = Path(project["path"])
        parts = [part for part in Path(relative).parts if part not in ("", ".")]
        if not parts:
            raise ProjectError("La ruta no es un archivo")
        base_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        directory = getattr(os, "O_DIRECTORY", 0)
        nonblock = getattr(os, "O_NONBLOCK", 0)
        if not nofollow:
            # En plataformas sin O_NOFOLLOW se conserva la validación canónica
            # previa; Android/Linux usan la rama openat estricta de abajo.
            target = self._safe_path(project, relative)
            return os.open(str(target), base_flags | nonblock)

        if os.open in getattr(os, "supports_dir_fd", set()) and directory:
            current_fd = os.open(str(root), base_flags | directory | nofollow)
            try:
                for part in parts[:-1]:
                    next_fd = os.open(part, base_flags | directory | nofollow,
                                      dir_fd=current_fd)
                    os.close(current_fd)
                    current_fd = next_fd
                return os.open(parts[-1], base_flags | nofollow | nonblock,
                               dir_fd=current_fd)
            finally:
                os.close(current_fd)

        target = self._safe_path(project, relative)
        return os.open(str(target), base_flags | nofollow | nonblock)

    def workspace_read(self, project_id=None, relative=""):
        project = self.get(project_id)
        if not relative:
            raise ProjectError("Falta la ruta del archivo")
        self._safe_path(project, relative)
        fd = None
        try:
            fd = self._open_project_file(project, relative)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise ProjectError("La ruta no es un archivo regular")
            if info.st_size > MAX_FILE_BYTES:
                raise ProjectError("Archivo binario o demasiado grande")
            chunks = []
            total = 0
            while total <= MAX_FILE_BYTES:
                chunk = os.read(fd, min(65536, MAX_FILE_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            raw = b"".join(chunks)
            if total > MAX_FILE_BYTES or b"\0" in raw:
                raise ProjectError("Archivo binario o demasiado grande")
            content = raw.decode("utf-8")
        except ProjectError:
            raise
        except (OSError, UnicodeError, ValueError):
            raise ProjectError("No se pudo leer el archivo UTF-8") from None
        finally:
            if fd is not None:
                os.close(fd)
        return {"project_id": project["id"], "project": project["name"],
                "path": relative, "content": content, "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest()}


    def workspace_search(self, project_id=None, query="", relative="."):
        """Busca texto UTF-8 con límites estrictos y sin seguir enlaces simbólicos."""
        if not isinstance(query, str):
            raise ProjectError("Texto de búsqueda no válido")
        query = query.strip()
        if not query or len(query) > MAX_SEARCH_QUERY or "\0" in query:
            raise ProjectError("La búsqueda debe tener entre 1 y 200 caracteres")
        self._safe_path(self.get(project_id), relative)
        pending = [relative or "."]
        results = []
        scanned_files = 0
        scanned_bytes = 0
        scanned_dirs = 0
        truncated = False
        needle = query.casefold()
        while pending:
            if scanned_dirs >= MAX_SEARCH_DIRS or scanned_files >= MAX_SEARCH_FILES or scanned_bytes >= MAX_SEARCH_BYTES:
                truncated = True
                break
            folder = pending.pop()
            scanned_dirs += 1
            listing = self.workspace_list(project_id, folder)
            if len(listing["entries"]) >= MAX_ENTRIES:
                truncated = True
            for entry in listing["entries"]:
                rel = ("" if folder in ("", ".") else folder.rstrip("/") + "/") + entry["name"]
                if entry["type"] == "directory":
                    if len(pending) + scanned_dirs < MAX_SEARCH_DIRS:
                        pending.append(rel)
                    else:
                        truncated = True
                    continue
                if not entry.get("readable"):
                    continue
                scanned_files += 1
                size = entry.get("size") or 0
                if scanned_bytes + size > MAX_SEARCH_BYTES:
                    truncated = True
                    return {"project_id": listing["project_id"], "query": query,
                            "results": results, "scanned_files": scanned_files - 1,
                            "scanned_bytes": scanned_bytes, "truncated": True}
                try:
                    data = self.workspace_read(project_id, rel)
                except ProjectError:
                    continue
                scanned_bytes += data["size"]
                for line_number, line in enumerate(data["content"].splitlines(), 1):
                    if needle in line.casefold():
                        results.append({"path": rel, "line": line_number,
                                        "preview": line[:240]})
                        if len(results) >= MAX_SEARCH_RESULTS:
                            truncated = True
                            return {"project_id": listing["project_id"], "query": query,
                                    "results": results, "scanned_files": scanned_files,
                                    "scanned_bytes": scanned_bytes, "truncated": True}
        project = self.get(project_id)
        return {"project_id": project["id"], "query": query, "results": results,
                "scanned_files": scanned_files, "scanned_bytes": scanned_bytes,
                "truncated": truncated}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Administración local de proyectos UMA")
    parser.add_argument("--state", default=str(Path.home() / ".uma"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    add = sub.add_parser("add")
    add.add_argument("name")
    add.add_argument("path")
    remove = sub.add_parser("remove")
    remove.add_argument("project_id")
    activate = sub.add_parser("activate")
    activate.add_argument("project_id")
    args = parser.parse_args(argv)
    registry = ProjectRegistry(args.state)
    try:
        if args.command == "list":
            for item in registry.projects:
                marker = "*" if item["id"] == registry.active_id else " "
                print("%s %s [%s] %s" % (marker, item["name"], item["id"], item["path"]))
            if not registry.projects:
                print("No hay proyectos registrados.")
        elif args.command == "add":
            item = registry.add(args.name, args.path)
            print("Proyecto registrado: %s [%s]" % (item["name"], item["id"]))
        elif args.command == "activate":
            item = registry.activate(args.project_id)
            print("Proyecto activo: %s" % item["name"])
        elif args.command == "remove":
            result = registry.remove(args.project_id)
            print("Proyecto eliminado del registro: %s" % result["removed"])
    except ProjectError as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
