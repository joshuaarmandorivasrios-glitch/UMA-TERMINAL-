"""Gestión Git local para proyectos registrados en UMA.

Las consultas son de solo lectura. Las mutaciones se ofrecen únicamente por CLI
interactiva, con confirmación explícita del operador.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from uma_projects import ProjectRegistry, ProjectError


class GitError(RuntimeError):
    pass


_PROTECTED = {".git", ".ssh", ".aws", ".gnupg", ".config", "credentials", "secrets"}
_SECRET_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"}


def safe_relative(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise GitError("Ruta Git no válida")
    path = Path(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in value.replace("\\", "/").split("/")):
        raise GitError("La ruta debe ser relativa al proyecto")
    parts = value.replace("\\", "/").split("/")
    if any(part.lower() in _PROTECTED or part.lower() in _SECRET_NAMES or part.lower().startswith(".env") for part in parts):
        raise GitError("Ruta protegida; no se permite mostrar ni modificar secretos")
    if any(part.lower().endswith((".pem", ".key", ".p12", ".pfx")) for part in parts):
        raise GitError("Archivo de credenciales protegido")
    return "/".join(parts)


class GitWorkspace:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise GitError("La carpeta del proyecto no existe")
        result = self._run(["rev-parse", "--show-toplevel"], check=False)
        if result.returncode != 0:
            raise GitError("El proyecto registrado no es un repositorio Git")
        top = Path(result.stdout.strip()).resolve()
        if top != self.root:
            raise GitError("Por seguridad, la raíz registrada debe coincidir con la raíz del repositorio Git")

    def _run(self, args, *, check=True, timeout=12, limit=1_000_000):
        env = os.environ.copy()
        env.update({"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0",
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_PAGER": "cat"})
        try:
            result = subprocess.run(
                ["git", "-c", "core.quotepath=false", *args],
                cwd=str(self.root), env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=timeout, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise GitError("Git no respondió dentro del límite permitido") from None
        if len(result.stdout) > limit or len(result.stderr) > 16384:
            raise GitError("La respuesta Git supera el límite de tamaño")
        result.stdout = result.stdout.decode("utf-8", "replace")
        result.stderr = result.stderr.decode("utf-8", "replace")
        if check and result.returncode:
            message = (result.stderr or result.stdout or "Operación Git fallida").strip()
            message = re.sub(r"(https?://)[^/@\\s]+:[^/@\\s]+@", r"\\1[credenciales]@", message)
            raise GitError(message[:500])
        return result

    def status(self):
        result = self._run(["status", "--porcelain=v1", "--branch", "--untracked-files=all"])
        lines = result.stdout.splitlines()
        header = lines[0] if lines else "## (sin rama)"
        branch = header[3:].split("...", 1)[0] if header.startswith("## ") else "(desconocida)"
        ahead = behind = 0
        match = re.search(r"\[([^]]+)\]", header)
        if match:
            ahead_match = re.search(r"ahead (\d+)", match.group(1))
            behind_match = re.search(r"behind (\d+)", match.group(1))
            ahead = int(ahead_match.group(1)) if ahead_match else 0
            behind = int(behind_match.group(1)) if behind_match else 0
        changes = []
        for line in lines[1:301]:
            if len(line) < 4:
                continue
            code, name = line[:2], line[3:]
            if name.startswith('"') and name.endswith('"'):
                name = name[1:-1]
            try:
                safe_relative(name)
            except GitError:
                name = "[ruta protegida omitida]"
            changes.append({"code": code, "path": name[:240]})
        return {"branch": branch[:120], "ahead": ahead, "behind": behind,
                "clean": len(lines) <= 1, "changes": changes, "change_count": len(changes)}

    def branches(self):
        local = self._run(["branch", "--format=%(refname:short)"]).stdout.splitlines()
        remote = self._run(["branch", "-r", "--format=%(refname:short)"]).stdout.splitlines()
        return {"local": [x[:120] for x in local[:100]],
                "remote": [x[:160] for x in remote[:100] if not x.endswith("/HEAD")]}

    def diff(self, path: str):
        relative = safe_relative(path)
        result = self._run(["diff", "HEAD", "--no-ext-diff", "--no-color", "--", relative],
                           check=False, limit=262144)
        if result.returncode:
            raise GitError("No se pudo obtener el diff")
        return {"path": relative, "diff": result.stdout, "truncated": False}

    def history(self):
        raw = self._run(["log", "-10", "--date=unix", "--pretty=format:%h%x09%s%x09%ct"],
                        check=False, limit=32768)
        if raw.returncode:
            return []
        rows = []
        for line in raw.stdout.splitlines():
            parts = line.split("\t", 2)
            if len(parts) == 3 and parts[2].isdigit():
                rows.append({"hash": parts[0][:12], "message": parts[1][:160], "time": int(parts[2])})
        return rows

    def _confirm(self, phrase: str):
        if not sys.stdin.isatty():
            raise GitError("Esta operación requiere una terminal interactiva del operador")
        print("Esta acción modificará el repositorio local o remoto.")
        answer = input("Escribe %s para confirmar: " % phrase).strip()
        if answer != phrase:
            raise GitError("Operación cancelada; no se realizaron cambios")

    def stage(self, paths):
        if not paths or len(paths) > 50:
            raise GitError("Indica entre 1 y 50 rutas exactas")
        safe = [safe_relative(p) for p in paths]
        self._confirm("STAGE")
        self._run(["add", "--", *safe])
        return self.status()

    def commit(self, message):
        if not isinstance(message, str) or not message.strip() or len(message) > 200:
            raise GitError("Mensaje de commit requerido (máximo 200 caracteres)")
        staged = self._run(["diff", "--cached", "--name-only"]).stdout.splitlines()
        if not staged:
            raise GitError("No hay cambios preparados para commit")
        for path in staged:
            safe_relative(path)
        self._confirm("COMMIT")
        self._run(["commit", "-m", message.strip()])
        return self.history()[:1]

    def pull(self):
        if not self.status()["clean"]:
            raise GitError("Guarda o prepara tus cambios antes de sincronizar con pull")
        self._confirm("PULL")
        self._run(["pull", "--ff-only"], timeout=60)
        return self.status()

    def push(self):
        state = self.status()
        if not state["clean"]:
            raise GitError("Guarda o prepara tus cambios antes de publicar con push")
        if state["behind"]:
            raise GitError("Primero integra los cambios remotos con pull --ff-only")
        self._confirm("PUSH")
        self._run(["push"], timeout=60)
        return self.status()

    def switch(self, branch: str, create=False):
        if not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", branch):
            raise GitError("Nombre de rama no válido")
        if ".." in branch or branch.endswith("/") or branch.endswith(".lock"):
            raise GitError("Nombre de rama no válido")
        state = self.status()
        if not state["clean"]:
            raise GitError("Guarda o descarta los cambios antes de cambiar de rama")
        self._confirm("BRANCH")
        self._run(["switch", "-c" if create else "", branch] if create else ["switch", branch])
        return self.status()


def main():
    parser = argparse.ArgumentParser(description="UMA Git local")
    parser.add_argument("--state", default=os.environ.get("UMA_STATE", str(Path.home() / ".uma")))
    parser.add_argument("command", choices=("status", "branches", "diff", "history", "stage", "commit", "pull", "push", "switch", "create-branch"))
    parser.add_argument("project_id")
    parser.add_argument("values", nargs="*")
    args = parser.parse_args()
    try:
        registry = ProjectRegistry(Path(args.state).expanduser())
        project = registry.get(args.project_id)
        git = GitWorkspace(project["path"])
        if args.command == "status":
            result = git.status()
        elif args.command == "branches":
            result = git.branches()
        elif args.command == "diff":
            if len(args.values) != 1:
                raise GitError("Indica una ruta")
            result = git.diff(args.values[0])
        elif args.command == "history":
            result = git.history()
        elif args.command == "stage":
            result = git.stage(args.values)
        elif args.command == "commit":
            result = git.commit(" ".join(args.values))
        elif args.command == "pull":
            result = git.pull()
        elif args.command == "push":
            result = git.push()
        else:
            if len(args.values) != 1:
                raise GitError("Indica el nombre de la rama")
            result = git.switch(args.values[0], create=args.command == "create-branch")
        import json
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (GitError, ProjectError) as exc:
        print("UMA Git: " + str(exc), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
