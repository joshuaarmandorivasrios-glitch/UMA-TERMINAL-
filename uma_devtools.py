"""Diagnóstico y perfiles reproducibles de herramientas de desarrollo de UMA.

Solo inspecciona el host y genera planes de instalación revisables. No instala
paquetes automáticamente ni ejecuta gestores desde este módulo.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass

from uma_packages import detect_managers


@dataclass(frozen=True)
class Tool:
    id: str
    candidates: tuple[str, ...]
    version_args: tuple[str, ...]


@dataclass(frozen=True)
class Profile:
    id: str
    description: str
    required: tuple[str, ...]
    optional: tuple[str, ...]


TOOLS = {
    "python": Tool("python", ("python3", "python"), ("--version",)),
    "pip": Tool("pip", ("python3", "python"), ("-m", "pip", "--version")),
    "git": Tool("git", ("git",), ("--version",)),
    "node": Tool("node", ("node",), ("--version",)),
    "npm": Tool("npm", ("npm",), ("--version",)),
    "clang": Tool("clang", ("clang",), ("--version",)),
    "make": Tool("make", ("make",), ("--version",)),
    "cmake": Tool("cmake", ("cmake",), ("--version",)),
    "pkg-config": Tool("pkg-config", ("pkg-config",), ("--version",)),
    "uv": Tool("uv", ("uv",), ("--version",)),
    "gh": Tool("gh", ("gh",), ("--version",)),
    "adb": Tool("adb", ("adb",), ("version",)),
    "rustc": Tool("rustc", ("rustc",), ("--version",)),
    "cargo": Tool("cargo", ("cargo",), ("--version",)),
    "java": Tool("java", ("java",), ("-version",)),
}

PROFILES = {
    "nova": Profile(
        "nova", "Desarrollo Python y entrenamiento local de NOVA (sin modificar NOVA).",
        ("python", "pip", "git"), ("clang", "make", "cmake", "uv"),
    ),
    "python": Profile(
        "python", "Desarrollo general de proyectos Python.",
        ("python", "pip", "git"), ("clang", "make", "cmake", "uv"),
    ),
    "web": Profile(
        "web", "Desarrollo web con Node.js, npm y Git.",
        ("node", "npm", "git"), ("python", "gh"),
    ),
    "native": Profile(
        "native", "Compilación nativa y herramientas C/C++.",
        ("clang", "make", "cmake", "pkg-config", "git"), ("python", "rustc", "cargo"),
    ),
    "full": Profile(
        "full", "Conjunto amplio de herramientas para proyectos mixtos.",
        ("python", "pip", "git", "node", "npm", "clang", "make", "cmake", "pkg-config"),
        ("uv", "gh", "adb", "rustc", "cargo", "java"),
    ),
}

# Paquetes conocidos por familia. Las herramientas sin mapeo se muestran
# como pendientes manuales; nunca se adivina un nombre de paquete.
PACKAGE_NAMES = {
    "termux": {
        "python": "python", "pip": "python", "git": "git",
        "node": "nodejs-lts", "npm": "nodejs-lts", "clang": "clang",
        "make": "make", "cmake": "cmake", "pkg-config": "pkg-config",
        "gh": "gh", "adb": "android-tools", "rustc": "rust", "cargo": "rust",
        "java": "openjdk-21",
    },
    "debian": {
        "python": "python3", "pip": "python3-pip", "git": "git",
        "node": "nodejs", "npm": "npm", "clang": "clang",
        "make": "build-essential", "cmake": "cmake", "pkg-config": "pkg-config",
        "gh": "gh", "adb": "adb", "rustc": "rustc", "cargo": "cargo",
        "java": "default-jdk",
    },
    "fedora": {
        "python": "python3", "pip": "python3-pip", "git": "git",
        "node": "nodejs", "npm": "npm", "clang": "clang",
        "make": "make", "cmake": "cmake", "pkg-config": "pkgconf-pkg-config",
        "rustc": "rust", "cargo": "cargo", "java": "java-latest-openjdk",
    },
    "arch": {
        "python": "python", "pip": "python-pip", "git": "git",
        "node": "nodejs", "npm": "npm", "clang": "clang",
        "make": "make", "cmake": "cmake", "pkg-config": "pkgconf",
        "rustc": "rust", "cargo": "rust", "java": "jdk-openjdk",
    },
}


class DevToolsError(RuntimeError):
    pass


def _resolve(tool: Tool, which=shutil.which):
    for candidate in tool.candidates:
        path = which(candidate)
        if path:
            return candidate, path
    return None, None


def inspect_tool(tool_id: str, which=shutil.which, runner=subprocess.run, timeout=3):
    tool = TOOLS.get(tool_id)
    if tool is None:
        raise DevToolsError("Herramienta no reconocida")
    executable, path = _resolve(tool, which)
    if not path:
        return {"id": tool_id, "installed": False, "executable": None, "path": None, "version": None}
    args = [path, *tool.version_args]
    try:
        result = runner(args, capture_output=True, text=True, timeout=timeout, check=False)
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        version = next((line.strip() for line in output.splitlines() if line.strip()), None)
        if tool_id == "pip" and result.returncode != 0:
            return {"id": tool_id, "installed": False, "executable": executable,
                    "path": path, "version": None}
        if result.returncode != 0 and version is None:
            version = "disponible (versión no consultable)"
    except (OSError, subprocess.SubprocessError):
        version = "disponible (versión no consultable)"
    return {"id": tool_id, "installed": True, "executable": executable, "path": path, "version": version}


def inspect_profile(profile_id: str, which=shutil.which, runner=subprocess.run):
    profile = PROFILES.get(profile_id)
    if profile is None:
        raise DevToolsError("Perfil no reconocido. Usa 'list' para ver perfiles.")
    required = [inspect_tool(name, which, runner) for name in profile.required]
    optional = [inspect_tool(name, which, runner) for name in profile.optional]
    missing = [item["id"] for item in required if not item["installed"]]
    return {
        "profile": profile.id,
        "description": profile.description,
        "ready": not missing,
        "required": required,
        "optional": optional,
        "missing_required": missing,
    }


def build_install_plan(profile_id: str, family: str, missing=None):
    profile = PROFILES.get(profile_id)
    if profile is None:
        raise DevToolsError("Perfil no reconocido. Usa 'list' para ver perfiles.")
    selected = list(profile.required if missing is None else missing)
    mapping = PACKAGE_NAMES.get(family, {})
    packages, unmapped = [], []
    for tool_id in selected:
        package = mapping.get(tool_id)
        if package is None:
            unmapped.append(tool_id)
        elif package not in packages:
            packages.append(package)
    return {"profile": profile_id, "manager_family": family, "packages": packages, "unmapped_tools": unmapped}


def _print_json(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diagnóstico de herramientas de desarrollo UMA")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list")
    for action in ("show", "check", "plan"):
        item = sub.add_parser(action)
        item.add_argument("profile", choices=tuple(PROFILES))
        item.add_argument("--json", action="store_true")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.action == "list":
        for profile in PROFILES.values():
            print("%s — %s" % (profile.id, profile.description))
        return 0
    if args.action == "show":
        profile = PROFILES[args.profile]
        data = asdict(profile)
        if args.json:
            _print_json(data)
        else:
            print(profile.id + " — " + profile.description)
            print("Obligatorias: " + ", ".join(profile.required))
            print("Opcionales: " + ", ".join(profile.optional))
        return 0
    if args.action == "doctor":
        data = {name: inspect_tool(name) for name in TOOLS}
        if args.json:
            _print_json(data)
        else:
            for name, item in data.items():
                print(("%-12s" % name) + (item["version"] or "NO INSTALADO"))
        return 0
    if args.action == "check":
        data = inspect_profile(args.profile)
        if args.json:
            _print_json(data)
        else:
            print("%s: %s" % (args.profile, "LISTO" if data["ready"] else "FALTAN HERRAMIENTAS"))
            for item in data["required"]:
                print(("%-12s" % item["id"]) + (item["version"] or "NO INSTALADO"))
            if data["optional"]:
                print("Opcionales ausentes: " + ", ".join(x["id"] for x in data["optional"] if not x["installed"]))
        return 0 if data["ready"] else 1

    managers = detect_managers()
    if not managers:
        raise DevToolsError("No se detectó gestor de paquetes. Consulta el perfil y prepara herramientas manualmente.")
    family = managers[0].family
    check = inspect_profile(args.profile)
    plan = build_install_plan(args.profile, family, check["missing_required"])
    if args.json:
        _print_json(plan)
    else:
        print("Plan para perfil %s usando %s:" % (args.profile, family))
        if plan["packages"]:
            for package in plan["packages"]:
                print("  bash uma.sh packages install %s --yes" % package)
        else:
            print("  No hay paquetes mapeados automáticamente.")
        if plan["unmapped_tools"]:
            print("Revisión manual: " + ", ".join(plan["unmapped_tools"]))
        print("Este plan NO instala nada. Revisa cada paquete y ejecuta solo lo que autorices.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except DevToolsError as exc:
        print("UMA:", exc, file=sys.stderr)
        raise SystemExit(2)
