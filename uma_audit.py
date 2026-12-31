"""Descriptor-relative, bounded hash-chained local audit log for UMA.

The chain provides tamper evidence, not protection against an attacker who can
rewrite both the file and the running user's files. Keep the state directory private.
"""
from __future__ import annotations

import hashlib
import fcntl
import hmac
import json
import os
import stat
import threading
import time
from pathlib import Path

MAX_AUDIT_BYTES = 5_000_000
_DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)


class AuditError(RuntimeError):
    """Audit log cannot safely accept or verify records."""


def _open_directory(path, create=False):
    absolute = Path(os.path.abspath(os.fspath(path)))
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise AuditError("El sistema no permite abrir directorios sin seguir enlaces")
    required = (os.open, os.mkdir)
    if any(fn not in getattr(os, "supports_dir_fd", set()) for fn in required):
        raise AuditError("El sistema no permite operaciones seguras relativas al directorio")
    try:
        fd = os.open(os.path.sep, _DIR_FLAGS)
        remaining = absolute.parts[1:]
    except PermissionError:
        # Android app sandboxes deny opening '/'. The embedding app may
        # authorize its exact private files directory as the traversal anchor.
        android_anchor = os.environ.get("UMA_ANDROID_PRIVATE_ROOT", "")
        if android_anchor:
            anchor = Path(os.path.abspath(android_anchor))
            try:
                relative = absolute.relative_to(anchor)
            except ValueError:
                raise AuditError("La ruta de auditoría no está dentro del almacenamiento privado autorizado") from None
            if not anchor.is_absolute() or ".." in relative.parts:
                raise AuditError("Ancla privada Android no válida")
            try:
                fd = os.open(str(anchor), _DIR_FLAGS)
            except OSError:
                raise AuditError("No se pudo abrir el almacenamiento privado Android") from None
            remaining = relative.parts
        else:
            parts = absolute.parts
            if (len(parts) < 5 or parts[1:4] != ("data", "data", "com.termux")
                    or parts[4] != "files"):
                raise
            fd = os.open("/data/data/com.termux/files", _DIR_FLAGS)
            remaining = parts[5:]
    try:
        for part in remaining:
            if part in ("", ".", ".."):
                raise AuditError("Ruta de auditoría no válida")
            try:
                next_fd = os.open(part, _DIR_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                next_fd = os.open(part, _DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except Exception:
        os.close(fd)
        raise

class HashChainAuditLog:
    def __init__(self, path, max_bytes=MAX_AUDIT_BYTES):
        self.path = Path(os.path.abspath(os.path.expanduser(os.fspath(path))))
        if self.path.name in ("", ".", ".."):
            raise AuditError("Nombre de archivo de auditoría no válido")
        self.max_bytes = max(1024, int(max_bytes))
        self.lock = threading.RLock()
        try:
            parent_fd = _open_directory(self.path.parent, create=True)
        except OSError:
            raise AuditError("La carpeta de auditoría contiene una ruta insegura o no disponible") from None
        try:
            parent_info = os.fstat(parent_fd)
            if not stat.S_ISDIR(parent_info.st_mode) or parent_info.st_mode & 0o077:
                raise AuditError("La carpeta de auditoría debe tener permisos privados (0700)")
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
        self.verify()

    @staticmethod
    def _digest(record):
        body = {key: value for key, value in record.items() if key != "hash"}
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _acquire_file_lock(parent_fd):
        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(".audit.lock", flags, 0o600, dir_fd=parent_fd)
        except OSError:
            raise AuditError("No se pudo abrir el bloqueo de auditoría de forma segura") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise AuditError("El bloqueo de auditoría no es un archivo regular")
            os.fchmod(fd, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX)
            return fd
        except Exception:
            os.close(fd)
            raise

    @staticmethod
    def _release_file_lock(fd):
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def _read_audit_bytes(self, parent_fd):
        if not hasattr(os, "O_NOFOLLOW"):
            raise AuditError("El sistema no permite leer auditoría sin seguir enlaces")
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            fd = os.open(self.path.name, flags, dir_fd=parent_fd)
        except FileNotFoundError:
            return None
        except OSError:
            raise AuditError("No se pudo abrir la auditoría local de forma segura") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise AuditError("La auditoría no es un archivo regular")
            if info.st_size > self.max_bytes:
                raise AuditError("La auditoría supera el límite; requiere archivado verificado")
            os.fchmod(fd, 0o600)
            chunks, total = [], 0
            while total <= self.max_bytes:
                chunk = os.read(fd, min(65536, self.max_bytes + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > self.max_bytes:
                raise AuditError("La auditoría supera el límite; requiere archivado verificado")
            return b"".join(chunks)
        finally:
            os.close(fd)

    def _verify_locked(self, parent_fd):
        raw = self._read_audit_bytes(parent_fd)
        if raw is None:
            return {"valid": True, "records": 0, "head": "0" * 64}
        previous = "0" * 64
        count = 0
        for number, line in enumerate(raw.splitlines(), 1):
            if not line:
                continue
            try:
                record = json.loads(line.decode("utf-8"))
            except (ValueError, UnicodeError):
                raise AuditError("Registro de auditoría ilegible en la línea %d" % number) from None
            if not isinstance(record, dict) or record.get("seq") != count + 1:
                raise AuditError("Secuencia de auditoría alterada en la línea %d" % number)
            if not hmac.compare_digest(str(record.get("prev", "")), previous):
                raise AuditError("Cadena de auditoría rota en la línea %d" % number)
            expected = self._digest(record)
            if not hmac.compare_digest(str(record.get("hash", "")), expected):
                raise AuditError("Huella de auditoría inválida en la línea %d" % number)
            previous = expected
            count += 1
        return {"valid": True, "records": count, "head": previous}

    def verify(self):
        with self.lock:
            try:
                parent_fd = _open_directory(self.path.parent)
            except OSError:
                raise AuditError("La carpeta de auditoría no está disponible de forma segura") from None
            lock_fd = None
            try:
                lock_fd = self._acquire_file_lock(parent_fd)
                return self._verify_locked(parent_fd)
            finally:
                if lock_fd is not None:
                    self._release_file_lock(lock_fd)
                os.close(parent_fd)

    def append(self, event):
        if not isinstance(event, dict):
            raise AuditError("El evento de auditoría debe ser un objeto")
        with self.lock:
            try:
                parent_fd = _open_directory(self.path.parent)
            except OSError:
                raise AuditError("La carpeta de auditoría no está disponible de forma segura") from None
            lock_fd = None
            try:
                lock_fd = self._acquire_file_lock(parent_fd)
                state = self._verify_locked(parent_fd)
                record = {
                    "seq": state["records"] + 1,
                    "time": time.time(),
                    "prev": state["head"],
                    "event": event,
                }
                record["hash"] = self._digest(record)
                encoded = (json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                if len(encoded) > self.max_bytes or state["records"] and len(encoded) > self.max_bytes:
                    raise AuditError("El evento supera el límite de auditoría")
                if not hasattr(os, "O_NOFOLLOW"):
                    raise AuditError("El sistema no permite escribir auditoría sin seguir enlaces")
                flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
                try:
                    fd = os.open(self.path.name, flags, 0o600, dir_fd=parent_fd)
                except OSError:
                    raise AuditError("No se pudo abrir la auditoría para escritura segura") from None
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode):
                        raise AuditError("La auditoría no es un archivo regular")
                    if info.st_size + len(encoded) > self.max_bytes:
                        raise AuditError("Auditoría llena; archiva y verifica antes de continuar")
                    os.fchmod(fd, 0o600)
                    view = memoryview(encoded)
                    while view:
                        written = os.write(fd, view)
                        if written <= 0:
                            raise AuditError("No se pudo completar la escritura de auditoría")
                        view = view[written:]
                    os.fsync(fd)
                finally:
                    os.close(fd)
                os.fsync(parent_fd)
                return {"seq": record["seq"], "hash": record["hash"]}
            finally:
                if lock_fd is not None:
                    self._release_file_lock(lock_fd)
                os.close(parent_fd)
