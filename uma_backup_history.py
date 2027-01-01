"""Índice verificable del historial de backups del Workspace UMA.

Los blobs permanecen opacos; el manifiesto liga cada uno a la raíz del proyecto,
ruta relativa, operación, fecha, tamaño y SHA-256. No implementa restauración.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import secrets
import stat
import tempfile
import threading

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:  # POSIX
    msvcrt = None
import time
from pathlib import Path, PurePosixPath

MAX_BACKUP_BYTES = 16 * 1024 * 1024
MAX_INDEX_BYTES = 8 * 1024 * 1024
MAX_INDEX_ENTRIES = 10000
MAX_HISTORY_LIMIT = 50
MAX_RETENTION_CANDIDATES = 200
_NAME_RE = re.compile(r"^[0-9]+-[0-9a-f]{16}-.{1,255}$")
_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


class BackupHistoryError(Exception):
    """Índice o blob de backup no válido."""


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupHistory:
    VERSION = 1

    def __init__(self, root, state):
        self.root = Path(root).expanduser().resolve(strict=True)
        self.state = Path(os.path.abspath(os.fspath(Path(state).expanduser())))
        self.index = self.state / "agent-backups-index.json"
        self.backups = self.state / "agent-backups"
        self.project_fingerprint = _digest(os.fsencode(str(self.root)))
        self.lock = threading.RLock()

    @staticmethod
    def _safe_relative(relative):
        if not isinstance(relative, str) or not relative or len(relative) > 1024:
            raise BackupHistoryError("Ruta de historial no válida")
        if "\x00" in relative or "\\" in relative:
            raise BackupHistoryError("Ruta de historial no válida")
        path = PurePosixPath(relative)
        if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
            raise BackupHistoryError("La ruta debe ser relativa y normalizada")
        return path.as_posix()

    @contextlib.contextmanager
    def _process_lock(self):
        """Serialize index transactions across UMA processes, not only threads."""
        lock_path = self.state / ".agent-backups.lock"
        flags = (os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_BINARY", 0))
        try:
            try:
                before = os.lstat(lock_path)
            except FileNotFoundError:
                before = None
            if before is not None and not stat.S_ISREG(before.st_mode):
                raise BackupHistoryError("El bloqueo del historial no es un archivo regular")
            fd = os.open(lock_path, flags, 0o600)
        except BackupHistoryError:
            raise
        except OSError:
            raise BackupHistoryError("No se pudo abrir el bloqueo del historial de forma segura") from None
        locked = False
        try:
            info = os.fstat(fd)
            current = os.lstat(lock_path)
            if (not stat.S_ISREG(info.st_mode) or not stat.S_ISREG(current.st_mode)
                    or not os.path.samestat(info, current)
                    or (before is not None and not os.path.samestat(before, info))):
                raise BackupHistoryError("El bloqueo del historial cambió o no es un archivo regular")
            # os.fchmod is Unix-only. Windows keeps the inherited ACL from the
            # private UMA state directory; POSIX enforces mode 0600 on the fd.
            chmod_fd = getattr(os, "fchmod", None)
            if callable(chmod_fd):
                chmod_fd(fd, 0o600)
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
                locked = True
            elif msvcrt is not None:
                if info.st_size == 0:
                    os.write(fd, b"\0")
                    os.fsync(fd)
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                locked = True
            else:
                raise BackupHistoryError("El sistema no ofrece bloqueo entre procesos")
            yield
        except BackupHistoryError:
            raise
        except OSError:
            raise BackupHistoryError("Falló el bloqueo entre procesos del historial") from None
        finally:
            if locked:
                try:
                    if fcntl is not None:
                        fcntl.flock(fd, fcntl.LOCK_UN)
                    elif msvcrt is not None:
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                finally:
                    os.close(fd)
            else:
                os.close(fd)

    def _load(self):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(self.index, flags)
        except FileNotFoundError:
            return []
        except OSError:
            raise BackupHistoryError("No se pudo abrir el índice de backups de forma segura") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_INDEX_BYTES:
                raise BackupHistoryError("El índice de backups no es regular o supera el límite")
            chunks, total = [], 0
            while total <= MAX_INDEX_BYTES:
                chunk = os.read(fd, min(65536, MAX_INDEX_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > MAX_INDEX_BYTES:
                raise BackupHistoryError("El índice de backups supera el límite")
        finally:
            os.close(fd)
        try:
            value = json.loads(b"".join(chunks).decode("utf-8"))
        except (UnicodeError, ValueError, RecursionError):
            raise BackupHistoryError("El índice de backups está dañado") from None
        if (not isinstance(value, dict) or value.get("version") != self.VERSION
                or not isinstance(value.get("entries"), list)
                or len(value["entries"]) > MAX_INDEX_ENTRIES):
            raise BackupHistoryError("El índice de backups tiene un esquema no compatible")
        clean = []
        for item in value["entries"]:
            if not isinstance(item, dict):
                raise BackupHistoryError("El índice contiene una entrada inválida")
            name = item.get("blob")
            fingerprint = item.get("project")
            relative = item.get("path")
            operation = item.get("operation")
            created = item.get("created")
            size = item.get("size")
            digest = item.get("sha256")
            if (not isinstance(name, str) or not _NAME_RE.fullmatch(name)
                    or not isinstance(fingerprint, str) or not _HEX_RE.fullmatch(fingerprint)
                    or (relative is not None and (not isinstance(relative, str)
                        or self._safe_relative(relative) != relative))
                    or operation not in ("overwrite", "delete", "legacy")
                    or type(created) not in (int, float) or created < 0
                    or type(size) is not int or not 0 <= size <= MAX_BACKUP_BYTES
                    or not isinstance(digest, str) or not _HEX_RE.fullmatch(digest)):
                raise BackupHistoryError("El índice contiene metadatos inválidos")
            clean.append(item)
        return clean

    def _save(self, entries):
        raw = json.dumps({"version": self.VERSION, "entries": entries},
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if len(raw) > MAX_INDEX_BYTES:
            raise BackupHistoryError("El índice de backups alcanzó su límite")
        descriptor, temp_name = tempfile.mkstemp(prefix=".uma-backup-index-", suffix=".tmp",
                                                  dir=str(self.state))
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, 0o600)
            os.replace(temp_name, self.index)
            try:
                directory_fd = os.open(self.state, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                pass
        finally:
            try:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
            except OSError:
                pass

    def record(self, blob_name, relative_path, operation, data):
        if not isinstance(data, bytes) or len(data) > MAX_BACKUP_BYTES:
            raise BackupHistoryError("Contenido de backup inválido o demasiado grande")
        if not isinstance(blob_name, str) or not _NAME_RE.fullmatch(blob_name):
            raise BackupHistoryError("Identificador de backup inválido")
        if operation not in ("overwrite", "delete", "legacy"):
            raise BackupHistoryError("Operación de backup no válida")
        path = None if relative_path is None else self._safe_relative(relative_path)
        item = {"blob": blob_name, "project": self.project_fingerprint, "path": path,
                "operation": operation, "created": time.time(), "size": len(data),
                "sha256": _digest(data)}
        with self.lock, self._process_lock():
            entries = self._load()
            if len(entries) >= MAX_INDEX_ENTRIES:
                raise BackupHistoryError("El historial alcanzó su límite; no se descartaron metadatos")
            if any(row["blob"] == blob_name for row in entries):
                raise BackupHistoryError("El identificador de backup ya está registrado")
            entries.append(item)
            self._save(entries)
        return dict(item)

    def _read_blob(self, name, expected_size):
        directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            directory_fd = os.open(self.backups, directory_flags)
        except OSError:
            return None
        try:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
            try:
                fd = os.open(name, flags, dir_fd=directory_fd)
            except OSError:
                return None
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size != expected_size:
                    return None
                chunks, total = [], 0
                while total <= MAX_BACKUP_BYTES:
                    chunk = os.read(fd, min(65536, MAX_BACKUP_BYTES + 1 - total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                if total != expected_size or total > MAX_BACKUP_BYTES:
                    return None
                return b"".join(chunks)
            finally:
                os.close(fd)
        finally:
            os.close(directory_fd)

    def restore_data(self, backup_id, relative_path):
        """Return verified bytes only for one indexed backup bound to this project/path."""
        if not isinstance(backup_id, str) or not _NAME_RE.fullmatch(backup_id):
            raise BackupHistoryError("Identificador de backup inválido")
        path = self._safe_relative(relative_path)
        with self.lock, self._process_lock():
            entries = self._load()
            matches = [row for row in entries
                       if row["blob"] == backup_id
                       and row["project"] == self.project_fingerprint
                       and row["path"] == path
                       and row["operation"] in ("overwrite", "delete")]
            if len(matches) != 1:
                raise BackupHistoryError("La versión no pertenece a este proyecto y ruta")
            row = matches[0]
            data = self._read_blob(row["blob"], row["size"])
            if data is None or _digest(data) != row["sha256"]:
                raise BackupHistoryError("La copia está dañada o no supera la verificación SHA-256")
            return data, dict(row)

    def _storage_health(self, entries):
        """Inspect backup directory metadata without following links or deleting anything."""
        registered = {row["blob"] for row in entries}
        current = [row for row in entries if row["project"] == self.project_fingerprint]
        present = set()
        orphan_count = orphan_bytes = unsafe_count = scanned = 0
        truncated = False
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            directory_fd = os.open(self.backups, flags)
        except FileNotFoundError:
            directory_fd = None
        except OSError:
            raise BackupHistoryError("No se pudo inspeccionar el almacén de backups de forma segura") from None
        if directory_fd is not None:
            try:
                with os.scandir(directory_fd) as iterator:
                    for entry in iterator:
                        scanned += 1
                        if scanned > MAX_INDEX_ENTRIES * 2:
                            truncated = True
                            break
                        try:
                            info = entry.stat(follow_symlinks=False)
                        except OSError:
                            unsafe_count += 1
                            continue
                        if not stat.S_ISREG(info.st_mode):
                            unsafe_count += 1
                            continue
                        if entry.name in registered:
                            present.add(entry.name)
                        else:
                            orphan_count += 1
                            orphan_bytes += max(0, info.st_size)
            finally:
                os.close(directory_fd)
        missing = len(registered - present)
        return {
            "storage_available": directory_fd is not None,
            "indexed_blobs_all_projects": len(registered),
            "indexed_blobs_current_project": len({row["blob"] for row in current}),
            "missing_or_nonregular_indexed": missing,
            "orphan_regular_files": orphan_count,
            "orphan_bytes": orphan_bytes,
            "unsafe_entries": unsafe_count,
            "scanned_entries": min(scanned, MAX_INDEX_ENTRIES * 2),
            "scan_truncated": truncated,
            "current_project_indexed_bytes": sum(row["size"] for row in current),
            "cleanup": "manual_review_only",
        }

    def catalog(self, limit=50, offset=0):
        """Return a bounded, integrity-checked catalog for this project, including deleted paths."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise BackupHistoryError("limit debe estar entre 1 y 100")
        if type(offset) is not int or not 0 <= offset <= MAX_INDEX_ENTRIES:
            raise BackupHistoryError("offset fuera de rango")
        with self.lock, self._process_lock():
            all_entries = self._load()
            entries = [dict(row) for row in all_entries
                       if row["project"] == self.project_fingerprint]
        entries.sort(key=lambda row: (row["created"], row["blob"]), reverse=True)
        total = len(entries)
        selected = entries[offset:offset + limit]
        versions = []
        verified = damaged = legacy = total_bytes = 0
        for row in selected:
            data = self._read_blob(row["blob"], row["size"])
            valid = data is not None and _digest(data) == row["sha256"]
            verified += int(valid)
            damaged += int(not valid)
            legacy += int(row["operation"] == "legacy" or row["path"] is None)
            total_bytes += row["size"]
            path = row["path"]
            state = "unassociated"
            if path is not None:
                target = self.root.joinpath(*PurePosixPath(path).parts)
                cursor = self.root
                safe = True
                for part in PurePosixPath(path).parts:
                    cursor = cursor / part
                    if cursor.is_symlink():
                        safe = False
                        break
                if safe and target.parent.is_dir():
                    state = "present" if target.is_file() else ("deleted" if not target.exists() else "unavailable")
                else:
                    state = "unavailable"
            versions.append({"id": row["blob"], "path": path, "operation": row["operation"],
                             "created": row["created"], "size": row["size"],
                             "sha256": row["sha256"], "integrity": "ok" if valid else "failed",
                             "current_state": state})
        return {"versions": versions, "count": total, "offset": offset,
                "next_offset": offset + len(selected) if offset + len(selected) < total else None,
                "page_count": len(versions),
                "page_stats": {"verified": verified, "damaged": damaged,
                               "legacy_or_unassociated": legacy, "bytes": total_bytes},
                "storage_health": self._storage_health(all_entries)}


    def retention_preview(self, keep_latest_per_path=5, older_than_days=30, now=None):
        """Return a read-only, integrity-checked retention preview for this project."""
        if type(keep_latest_per_path) is not int or not 1 <= keep_latest_per_path <= 100:
            raise BackupHistoryError("keep_latest_per_path debe estar entre 1 y 100")
        if type(older_than_days) is not int or not 1 <= older_than_days <= 3650:
            raise BackupHistoryError("older_than_days debe estar entre 1 y 3650")
        current_time = time.time() if now is None else now
        if (type(current_time) not in (int, float) or not math.isfinite(current_time)
                or current_time < 0):
            raise BackupHistoryError("La fecha de referencia no es válida")

        with self.lock, self._process_lock():
            all_entries = self._load()
        entries = [dict(row) for row in all_entries
                   if row["project"] == self.project_fingerprint]
        associated = [row for row in entries
                      if row["path"] is not None
                      and row["operation"] in ("overwrite", "delete")]
        excluded = {
            "legacy_or_unassociated": len(entries) - len(associated),
            "missing_or_nonregular": 0,
            "integrity_failed": 0,
            "younger_than_threshold": 0,
        }

        grouped = {}
        for row in associated:
            grouped.setdefault(row["path"], []).append(row)
        protected = []
        protected_ids = set()
        for versions in grouped.values():
            versions.sort(key=lambda row: (row["created"], row["blob"]), reverse=True)
            for row in versions[:keep_latest_per_path]:
                protected.append(row)
                protected_ids.add(row["blob"])

        cutoff = current_time - older_than_days * 86400
        candidates = []
        for row in associated:
            if row["blob"] in protected_ids:
                continue
            if row["created"] > cutoff:
                excluded["younger_than_threshold"] += 1
                continue
            data = self._read_blob(row["blob"], row["size"])
            if data is None:
                excluded["missing_or_nonregular"] += 1
                continue
            if _digest(data) != row["sha256"]:
                excluded["integrity_failed"] += 1
                continue
            candidates.append({
                "id": row["blob"],
                "path": row["path"],
                "operation": row["operation"],
                "created": row["created"],
                "age_days": max(0, int((current_time - row["created"]) // 86400)),
                "size": row["size"],
                "sha256": row["sha256"],
            })

        candidates.sort(key=lambda row: (row["created"], row["id"]))
        protected_bytes = sum(row["size"] for row in protected)
        candidate_bytes = sum(row["size"] for row in candidates)
        return {
            "mode": "preview_only",
            "dry_run": True,
            "deletion_enabled": False,
            "project_fingerprint": self.project_fingerprint,
            "generated_at": current_time,
            "policy": {
                "keep_latest_per_path": keep_latest_per_path,
                "older_than_days": older_than_days,
                "cutoff_timestamp": cutoff,
            },
            "candidate_count": len(candidates),
            "candidate_bytes": candidate_bytes,
            "candidates_truncated": len(candidates) > MAX_RETENTION_CANDIDATES,
            "candidates": candidates[:MAX_RETENTION_CANDIDATES],
            "protected_count": len(protected),
            "protected_bytes": protected_bytes,
            "excluded": excluded,
        }

    def history(self, relative_path, limit=20):
        path = self._safe_relative(relative_path)
        if type(limit) is not int or not 1 <= limit <= MAX_HISTORY_LIMIT:
            raise BackupHistoryError("limit debe estar entre 1 y 50")
        with self.lock, self._process_lock():
            entries = self._load()
        matching = [row for row in entries
                    if row["project"] == self.project_fingerprint and row["path"] == path]
        matching.sort(key=lambda row: (row["created"], row["blob"]), reverse=True)
        result = []
        for row in matching[:limit]:
            data = self._read_blob(row["blob"], row["size"])
            valid = data is not None and _digest(data) == row["sha256"]
            result.append({"id": row["blob"], "path": path, "operation": row["operation"],
                           "created": row["created"], "size": row["size"],
                           "sha256": row["sha256"], "integrity": "ok" if valid else "failed"})
        return {"path": path, "versions": result, "count": len(result)}
