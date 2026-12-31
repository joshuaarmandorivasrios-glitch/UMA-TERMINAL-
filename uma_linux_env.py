"""Optional rootless Linux userland bridge for Termux via proot-distro."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys


class LinuxEnvError(RuntimeError):
    pass


def _termux():
    return os.name == "posix" and (
        "com.termux" in os.environ.get("PREFIX", "") or bool(os.environ.get("TERMUX_VERSION"))
    )


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:+-]{1,100}", value):
        raise LinuxEnvError("Nombre de distribución o imagen no válido")
    return value


def _binary():
    if not _termux():
        raise LinuxEnvError("El backend proot-distro de UMA está disponible únicamente dentro de Termux/Android")
    binary = shutil.which("proot-distro") or shutil.which("pd")
    if not binary:
        raise LinuxEnvError("Falta proot-distro. Instálalo explícitamente con: bash uma.sh packages install proot-distro --yes")
    return binary


def build_command(action, distro=None, command=None):
    binary = _binary()
    if action in {"list", "search"}:
        if action == "search":
            if not command:
                raise LinuxEnvError("Indica el nombre o filtro de imagen")
            return [binary, "search", _name(command)]
        return [binary, "list"]
    if action == "install":
        return [binary, "install", _name(distro)]
    if action == "remove":
        return [binary, "remove", _name(distro)]
    if action == "login":
        return [binary, "login", _name(distro)]
    if action == "run":
        if not command or not isinstance(command, list) or not all(isinstance(x, str) for x in command):
            raise LinuxEnvError("Indica un comando después de --")
        return [binary, "login", _name(distro), "--", *command]
    raise LinuxEnvError("Operación Linux no admitida")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Entornos Linux rootless opcionales para UMA en Termux")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    search = sub.add_parser("search")
    search.add_argument("query")
    for action in ("install", "remove", "login"):
        item = sub.add_parser(action)
        item.add_argument("distro")
        if action in {"install", "remove"}:
            item.add_argument("--yes", action="store_true", help="Confirma instalación o eliminación")
    run = sub.add_parser("run")
    run.add_argument("distro")
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.action in {"install", "remove"} and not args.yes:
        raise LinuxEnvError("Esta operación modifica o elimina un entorno. Repite con --yes tras revisar.")
    command = None
    if args.action == "search":
        command = args.query
    elif args.action == "run":
        command = args.command
        if command and command[0] == "--":
            command = command[1:]
    argv_out = build_command(args.action, getattr(args, "distro", None), command)
    print("UMA Linux environment:", args.action)
    return subprocess.run(argv_out, shell=False).returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except LinuxEnvError as exc:
        print("UMA:", exc, file=sys.stderr)
        raise SystemExit(2)
