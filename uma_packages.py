"""Detección y ejecución explícita de gestores nativos de paquetes de UMA.

UMA no emula un sistema operativo ni instala paquetes de forma silenciosa.
Selecciona un gestor presente en el host y ejecuta sus comandos con argv,
sin shell=True. Las operaciones que modifican el sistema requieren confirmación.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass


class PackageError(RuntimeError):
    pass


@dataclass(frozen=True)
class Manager:
    id: str
    executable: str
    family: str
    install: tuple[str, ...]
    remove: tuple[str, ...]
    search: tuple[str, ...]
    update: tuple[str, ...]
    upgrade: tuple[str, ...]
    list: tuple[str, ...]


def _candidates():
    if os.name == "nt":
        return [
            ("winget", "winget", "windows", ("install", "--id", "{name}", "--exact"), ("uninstall", "--id", "{name}", "--exact"), ("search", "{name}"), ("source", "update"), ("upgrade", "--all"), ("list",)),
            ("choco", "choco", "windows", ("install", "{name}", "-y"), ("uninstall", "{name}", "-y"), ("search", "{name}"), ("upgrade", "all", "-y"), ("upgrade", "all", "-y"), ("list", "--local-only")),
            ("scoop", "scoop", "windows", ("install", "{name}"), ("uninstall", "{name}"), ("search", "{name}"), ("update",), ("update", "*"), ("list",)),
        ]
    if "com.termux" in os.environ.get("PREFIX", "") or os.environ.get("TERMUX_VERSION"):
        return [
            ("pkg", "pkg", "termux", ("install", "{name}"), ("uninstall", "{name}"), ("search", "{name}"), ("update",), ("upgrade",), ("list-installed",)),
        ]
    return [
        ("apt", "apt", "debian", ("install", "{name}"), ("remove", "{name}"), ("search", "{name}"), ("update",), ("upgrade",), ("list", "--installed")),
        ("dnf", "dnf", "fedora", ("install", "{name}"), ("remove", "{name}"), ("search", "{name}"), ("check-update",), ("upgrade",), ("list", "installed")),
        ("yum", "yum", "rhel", ("install", "{name}"), ("remove", "{name}"), ("search", "{name}"), ("makecache",), ("update",), ("list", "installed")),
        ("pacman", "pacman", "arch", ("-S", "--needed", "{name}"), ("-R", "{name}"), ("-Ss", "{name}"), ("-Sy",), ("-Syu",), ("-Q")),
        ("zypper", "zypper", "suse", ("install", "{name}"), ("remove", "{name}"), ("search", "{name}"), ("refresh",), ("update",), ("packages", "--installed-only")),
        ("apk", "apk", "alpine", ("add", "{name}"), ("del", "{name}"), ("search", "{name}"), ("update",), ("upgrade",), ("info")),
        ("brew", "brew", "macos-linux", ("install", "{name}"), ("uninstall", "{name}"), ("search", "{name}"), ("update",), ("upgrade",), ("list", "--versions")),
    ]


def detect_managers():
    found = []
    for ident, executable, family, install, remove, search, update, upgrade, listed in _candidates():
        path = shutil.which(executable)
        if path:
            found.append(Manager(ident, path, family, install, remove, search, update, upgrade, listed))
    return found


def _valid_name(name):
    if not isinstance(name, str) or not name or len(name) > 160:
        raise PackageError("Nombre de paquete vacío o demasiado largo")
    if any(ch in name for ch in ("\x00", "\n", "\r")):
        raise PackageError("Nombre de paquete no válido")
    return name


def build_command(manager, action, package=None, *, confirmed=False):
    if action not in {"install", "remove", "search", "update", "upgrade", "list"}:
        raise PackageError("Operación no admitida")
    if action in {"install", "remove", "search"}:
        package = _valid_name(package)
    template = getattr(manager, action)
    args = [part.replace("{name}", package or "") for part in template]
    if confirmed and action in {"install", "remove", "update", "upgrade"}:
        confirmation = {
            "winget": ("--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"),
            "pkg": ("-y",), "apt": ("-y",), "dnf": ("-y",), "yum": ("-y",),
            "pacman": ("--noconfirm",), "zypper": ("--non-interactive",),
        }.get(manager.id, ())
        for flag in confirmation:
            if flag not in args:
                args.append(flag)
    return [manager.executable, *args]


def run_command(argv, *, check=False):
    if not argv or not isinstance(argv, (list, tuple)) or not all(isinstance(x, str) for x in argv):
        raise PackageError("Comando inválido")
    try:
        return subprocess.run(list(argv), check=check, shell=False)
    except FileNotFoundError:
        raise PackageError("El gestor dejó de estar disponible") from None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Gestores de paquetes nativos compatibles con UMA")
    parser.add_argument("action", choices=("detect", "install", "remove", "search", "update", "upgrade", "list"))
    parser.add_argument("package", nargs="?")
    parser.add_argument("--manager", help="ID del gestor detectado")
    parser.add_argument("--yes", action="store_true", help="Confirma que autorizas la operación de modificación")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    managers = detect_managers()
    if args.action == "detect":
        data = [asdict(m) for m in managers]
        print(json.dumps(data, ensure_ascii=False, indent=2) if args.json else
              ("\n".join("%s (%s): %s" % (m.id, m.family, m.executable) for m in managers) or "No se detectó un gestor de paquetes compatible."))
        return 0 if managers else 1
    if not managers:
        raise PackageError("No se detectó ningún gestor de paquetes compatible en este sistema")
    manager = next((m for m in managers if m.id == args.manager), None) if args.manager else managers[0]
    if manager is None:
        raise PackageError("El gestor solicitado no está instalado; usa 'detect' para ver opciones")
    command = build_command(manager, args.action, args.package, confirmed=args.yes)
    mutating = args.action in {"install", "remove", "update", "upgrade"}
    if mutating and not args.yes:
        print("Operación que modifica paquetes del sistema. Comando:", " ".join(command))
        print("Vuelve a ejecutarla con --yes después de revisar el comando.")
        return 2
    print("UMA package manager:", manager.id)
    return run_command(command).returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PackageError as exc:
        print("UMA:", exc, file=sys.stderr)
        raise SystemExit(2)
