"""Safe, checksum-verified restoration for UMA state archives.

Archives are staged beside the target state directory and swapped atomically.
Only regular files and directories are accepted; links and special files are rejected.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import os
import shutil
import stat
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_EXPANDED_BYTES = 256 * 1024 * 1024
MAX_MEMBERS = 10000


class BackupError(RuntimeError):
    pass


def _verify_checksum(archive_fd: int, checksum_path: Path) -> None:
    if not hasattr(os, "O_NOFOLLOW"):
        raise BackupError("El sistema no permite verificar respaldos sin seguir enlaces")
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        checksum_fd = os.open(str(checksum_path), flags)
    except OSError:
        raise BackupError("El checksum no se puede abrir de forma segura") from None
    try:
        info = os.fstat(checksum_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
            raise BackupError("El checksum debe ser un archivo regular pequeño")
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
    digest = hashlib.sha256()
    os.lseek(archive_fd, 0, os.SEEK_SET)
    while True:
        chunk = os.read(archive_fd, 1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    os.lseek(archive_fd, 0, os.SEEK_SET)
    if not hmac.compare_digest(digest.hexdigest(), fields[0].lower()):
        raise BackupError("El checksum del respaldo no coincide")


def _safe_members(bundle: tarfile.TarFile):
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
        if "\\" in name or ":" in name:
            raise BackupError("Nombre de archivo no portable")
        relative = PurePosixPath(name)
        if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
            raise BackupError("El respaldo contiene una ruta fuera del directorio")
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
        cleaned.append((member, relative))
    return cleaned


def restore_archive(archive_path, state_path):
    archive_input = Path(archive_path).expanduser()
    if archive_input.is_symlink():
        raise BackupError("El respaldo no puede ser un enlace simbólico")
    archive = archive_input.resolve(strict=True)
    if not hasattr(os, "O_NOFOLLOW"):
        raise BackupError("El sistema no permite abrir respaldos sin seguir enlaces")
    try:
        archive_fd = os.open(str(archive), os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise BackupError("El respaldo no se puede abrir de forma segura") from None
    try:
        archive_info = os.fstat(archive_fd)
        if not stat.S_ISREG(archive_info.st_mode):
            raise BackupError("El respaldo debe ser un archivo regular")
        if archive_info.st_size > MAX_ARCHIVE_BYTES:
            raise BackupError("El archivo de respaldo supera el límite permitido")
        _verify_checksum(archive_fd, Path(str(archive) + ".sha256"))

        state_input = Path(state_path).expanduser()
        if state_input.name in ("", ".", ".."):
            raise BackupError("No se permite restaurar sobre la raíz del sistema")
        if state_input.is_symlink():
            raise BackupError("El destino de estado no puede ser un enlace simbólico")
        parent = state_input.parent.resolve()
        parent.mkdir(parents=True, exist_ok=True)
        state = parent / state_input.name
        if state == parent or state.is_symlink() or (state.exists() and not state.is_dir()):
            raise BackupError("El destino de estado no es un directorio seguro")

        staging = Path(tempfile.mkdtemp(prefix="." + state.name + ".restore-", dir=str(parent)))
        old = parent / ("." + state.name + ".previous-" + str(os.getpid()))
        try:
            with os.fdopen(os.dup(archive_fd), "rb") as archive_stream:
                with tarfile.open(fileobj=archive_stream, mode="r:gz") as bundle:
                    entries = _safe_members(bundle)
                    for member, relative in entries:
                        target = staging.joinpath(*relative.parts)
                        if member.isdir():
                            target.mkdir(parents=True, exist_ok=True, mode=0o700)
                            continue
                        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                        source = bundle.extractfile(member)
                        if source is None:
                            raise BackupError("No se pudo leer un archivo del respaldo")
                        remaining = member.size
                        with source, target.open("xb") as output:
                            while remaining:
                                chunk = source.read(min(1024 * 1024, remaining))
                                if not chunk:
                                    raise BackupError("El respaldo terminó antes de completar un archivo")
                                output.write(chunk)
                                remaining -= len(chunk)
                            if source.read(1):
                                raise BackupError("El archivo del respaldo supera su tamaño declarado")
                        mode = member.mode & 0o700
                        os.chmod(target, mode if mode else 0o600)
            for directory, _, _ in os.walk(staging, topdown=False):
                os.chmod(directory, 0o700)
            if old.exists() or old.is_symlink():
                raise BackupError("Ya existe una restauración anterior pendiente")
            had_state = state.exists()
            if had_state:
                os.replace(state, old)
            try:
                os.replace(staging, state)
            except OSError:
                if had_state and old.exists():
                    os.replace(old, state)
                raise
            if old.exists():
                try:
                    shutil.rmtree(old)
                except OSError:
                    pass
            return {"restored": True, "state": str(state)}
        except (OSError, tarfile.TarError) as exc:
            raise BackupError("No se pudo restaurar el respaldo: " + str(exc)) from None
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
    finally:
        os.close(archive_fd)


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
