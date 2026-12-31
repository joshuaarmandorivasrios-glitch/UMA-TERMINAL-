"""Descriptor-relative, checksum-verified restoration for UMA state archives.

Archive members are extracted into a private staging directory. The destination
swap and cleanup are performed relative to an already-open parent directory so
path replacement and symlink races cannot redirect writes outside the target.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import secrets
import stat
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_EXPANDED_BYTES = 256 * 1024 * 1024
MAX_MEMBERS = 10000
_DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)


class BackupError(RuntimeError):
    pass


def _require_safe_dirfd():
    required = (os.open, os.mkdir, os.rename, os.unlink, os.rmdir, os.stat)
    if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or any(fn not in getattr(os, "supports_dir_fd", set()) for fn in required)):
        raise BackupError("El sistema no permite restaurar con operaciones relativas seguras")


def _open_directory(path, create=False):
    """Open every absolute path component without following symlinks.

    Android/Termux may deny opening '/' even though the app-private directory
    is accessible. In that case, anchor traversal at the exact Android app
    data directory alias and continue descriptor-relative from there.
    """
    absolute = Path(os.path.abspath(os.fspath(path)))
    try:
        fd = os.open(os.path.sep, _DIR_FLAGS)
        remaining = absolute.parts[1:]
    except PermissionError:
        parts = absolute.parts
        if (len(parts) < 4 or parts[1:3] != ("data", "data")
                or not parts[3] or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in parts[3])):
            raise
        android_root = Path("/data/user/0") / parts[3]
        expected = android_root.joinpath(*parts[4:])
        canonical = Path(os.path.realpath(absolute))
        if canonical != expected:
            raise BackupError("La ruta Android no coincide con el directorio privado esperado")
        fd = os.open(android_root, _DIR_FLAGS)
        remaining = parts[4:]
    try:
        for part in remaining:
            if part in ("", ".", ".."):
                raise BackupError("Ruta de directorio no válida")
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


def _open_regular_at(parent_fd, name, max_bytes, message):
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(name, flags, dir_fd=parent_fd)
    except OSError:
        raise BackupError(message) from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            raise BackupError(message)
        return fd
    except Exception:
        os.close(fd)
        raise


def _verified_archive_snapshot(archive_fd, parent_fd, archive_name):
    """Copy and verify one immutable snapshot; extraction uses these exact bytes."""
    checksum_fd = _open_regular_at(parent_fd, archive_name + ".sha256", 4096,
                                  "El checksum debe ser un archivo regular pequeño y seguro")
    try:
        raw = os.read(checksum_fd, 4097)
        if len(raw) > 4096:
            raise BackupError("El checksum supera el límite")
        try:
            fields = raw.decode("ascii").strip().split()
        except UnicodeError:
            raise BackupError("El checksum no tiene un formato válido") from None
    finally:
        os.close(checksum_fd)
    if not fields or len(fields[0]) != 64 or any(ch not in "0123456789abcdefABCDEF" for ch in fields[0]):
        raise BackupError("El checksum no tiene un formato válido")
    before = os.fstat(archive_fd)
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_ARCHIVE_BYTES:
        raise BackupError("El respaldo debe ser un archivo regular dentro del límite permitido")
    snapshot = tempfile.TemporaryFile(mode="w+b")
    digest = hashlib.sha256()
    total = 0
    try:
        os.lseek(archive_fd, 0, os.SEEK_SET)
        while True:
            chunk = os.read(archive_fd, 1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_ARCHIVE_BYTES:
                raise BackupError("El archivo de respaldo supera el límite permitido")
            digest.update(chunk)
            snapshot.write(chunk)
        after = os.fstat(archive_fd)
        before_id = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
        after_id = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
        if before_id != after_id or total != before.st_size:
            raise BackupError("El respaldo cambió durante su verificación")
        if not hmac.compare_digest(digest.hexdigest(), fields[0].lower()):
            raise BackupError("El checksum del respaldo no coincide")
        snapshot.flush()
        snapshot.seek(0)
        return snapshot
    except Exception:
        snapshot.close()
        raise


def _safe_members(bundle):
    members = bundle.getmembers()
    if len(members) > MAX_MEMBERS:
        raise BackupError("El respaldo contiene demasiadas entradas")
    total = 0
    seen = set()
    cleaned = []
    for member in members:
        name = member.name
        while name.startswith("./"):
            name = name[2:]
        if name in ("", "."):
            if member.isdir():
                continue
            raise BackupError("Entrada raíz del respaldo no válida")
        if "\\" in name or ":" in name or name.startswith("/"):
            raise BackupError("Nombre de archivo no portable")
        if member.isdir() and name.endswith("/"):
            name = name[:-1]
        parts = name.split("/")
        if any(part in ("", ".", "..") for part in parts):
            raise BackupError("El respaldo contiene una ruta fuera del directorio")
        relative = PurePosixPath(*parts)
        normalized = relative.as_posix()
        if normalized in seen:
            raise BackupError("El respaldo contiene rutas duplicadas")
        seen.add(normalized)
        if not (member.isdir() or member.isfile()) or member.issym() or member.islnk():
            raise BackupError("No se permiten enlaces ni archivos especiales en el respaldo")
        if member.isfile():
            if member.size < 0:
                raise BackupError("Tamaño de archivo no válido")
            total += member.size
            if total > MAX_EXPANDED_BYTES:
                raise BackupError("El respaldo supera el límite de extracción")
        cleaned.append((member, parts))
    return cleaned


def _open_subdirectory(root_fd, parts, create):
    fd = os.dup(root_fd)
    try:
        for part in parts:
            try:
                next_fd = os.open(part, _DIR_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o700, dir_fd=fd)
                next_fd = os.open(part, _DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except Exception:
        os.close(fd)
        raise


def _remove_tree_at(parent_fd, name):
    """Remove a tree without following links or traversing path strings."""
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(info.st_mode):
        os.unlink(name, dir_fd=parent_fd)
        return
    child_fd = os.open(name, _DIR_FLAGS, dir_fd=parent_fd)
    try:
        for child in os.listdir(child_fd):
            _remove_tree_at(child_fd, child)
    finally:
        os.close(child_fd)
    os.rmdir(name, dir_fd=parent_fd)


def _extract_to_stage(bundle, entries, stage_fd):
    for member, parts in entries:
        if member.isdir():
            directory_fd = _open_subdirectory(stage_fd, parts, True)
            try:
                os.fchmod(directory_fd, 0o700)
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
            continue
        parent_fd = _open_subdirectory(stage_fd, parts[:-1], True)
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            output_fd = os.open(parts[-1], flags, 0o600, dir_fd=parent_fd)
            try:
                source = bundle.extractfile(member)
                if source is None:
                    raise BackupError("No se pudo leer un archivo del respaldo")
                remaining = member.size
                with source:
                    while remaining:
                        chunk = source.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise BackupError("El respaldo terminó antes de completar un archivo")
                        view = memoryview(chunk)
                        while view:
                            written = os.write(output_fd, view)
                            if written <= 0:
                                raise BackupError("No se pudo completar un archivo restaurado")
                            view = view[written:]
                        remaining -= len(chunk)
                    if source.read(1):
                        raise BackupError("El archivo del respaldo supera su tamaño declarado")
                mode = member.mode & 0o700
                os.fchmod(output_fd, mode if mode else 0o600)
                os.fsync(output_fd)
            finally:
                os.close(output_fd)
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)


def restore_archive(archive_path, state_path):
    _require_safe_dirfd()
    archive_input = Path(os.path.abspath(os.path.expanduser(os.fspath(archive_path))))
    state_input = Path(os.path.abspath(os.path.expanduser(os.fspath(state_path))))
    if archive_input.name in ("", ".", "..") or state_input.name in ("", ".", ".."):
        raise BackupError("Ruta de respaldo o destino no válida")
    try:
        archive_parent_fd = _open_directory(archive_input.parent)
    except OSError:
        raise BackupError("La carpeta del respaldo contiene una ruta insegura o no disponible") from None
    archive_fd = None
    state_parent_fd = None
    stage_name = None
    old_name = None
    swapped = False
    try:
        archive_fd = _open_regular_at(
            archive_parent_fd, archive_input.name, MAX_ARCHIVE_BYTES,
            "El respaldo debe ser un archivo regular seguro dentro del límite permitido",
        )
        snapshot = _verified_archive_snapshot(archive_fd, archive_parent_fd, archive_input.name)
        state_parent_fd = _open_directory(state_input.parent, create=True)
        try:
            existing = os.stat(state_input.name, dir_fd=state_parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and not stat.S_ISDIR(existing.st_mode):
            raise BackupError("El destino de estado debe ser un directorio real, no un enlace ni archivo")

        stage_name = ".%s.restore-%s" % (state_input.name, secrets.token_hex(12))
        old_name = ".%s.previous-%s" % (state_input.name, secrets.token_hex(12))
        os.mkdir(stage_name, 0o700, dir_fd=state_parent_fd)
        stage_fd = os.open(stage_name, _DIR_FLAGS, dir_fd=state_parent_fd)
        try:
            with tarfile.open(fileobj=snapshot, mode="r:gz") as bundle:
                entries = _safe_members(bundle)
                _extract_to_stage(bundle, entries, stage_fd)
            os.fchmod(stage_fd, 0o700)
            os.fsync(stage_fd)
        finally:
            os.close(stage_fd)

        if existing is not None:
            os.rename(state_input.name, old_name, src_dir_fd=state_parent_fd, dst_dir_fd=state_parent_fd)
        try:
            os.rename(stage_name, state_input.name, src_dir_fd=state_parent_fd, dst_dir_fd=state_parent_fd)
            stage_name = None
            swapped = True
            os.fsync(state_parent_fd)
        except OSError:
            if existing is not None:
                os.rename(old_name, state_input.name, src_dir_fd=state_parent_fd, dst_dir_fd=state_parent_fd)
                old_name = None
            raise

        if old_name is not None:
            try:
                _remove_tree_at(state_parent_fd, old_name)
                old_name = None
                os.fsync(state_parent_fd)
            except OSError:
                # The new state is already committed. Keep the uniquely named
                # previous state for manual recovery instead of risking deletion.
                pass
        return {"restored": True, "state": str(state_input)}
    except BackupError:
        raise
    except (OSError, tarfile.TarError) as exc:
        raise BackupError("No se pudo restaurar el respaldo: " + str(exc)[:240]) from None
    finally:
        if state_parent_fd is not None:
            if stage_name is not None:
                try:
                    _remove_tree_at(state_parent_fd, stage_name)
                except OSError:
                    pass
            os.close(state_parent_fd)
        if "snapshot" in locals():
            snapshot.close()
        if archive_fd is not None:
            os.close(archive_fd)
        os.close(archive_parent_fd)


def main():
    parser = argparse.ArgumentParser(description="Restauración segura de respaldos UMA")
    parser.add_argument("archive")
    parser.add_argument("--state", required=True)
    args = parser.parse_args()
    try:
        result = restore_archive(args.archive, args.state)
    except (BackupError, OSError) as exc:
        parser.error(str(exc))
    print("Restauración segura completada: " + result["state"])


if __name__ == "__main__":
    main()
