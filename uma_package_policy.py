"""Evaluación conservadora de compatibilidad para gestores de paquetes.

Este módulo solo informa compatibilidad del host y nunca ejecuta gestores.
La existencia de un gestor no garantiza que un paquete exista en sus repositorios.
"""
from __future__ import annotations

import platform as _platform


_ARCH_ALIASES = {
    "amd64": "x86_64",
    "x64": "x86_64",
    "x86-64": "x86_64",
    "arm64": "aarch64",
    "armv8": "aarch64",
    "armv8l": "aarch64",
    "armv7": "armv7l",
    "armv7a": "armv7l",
    "i386": "i686",
    "i486": "i686",
    "i586": "i686",
    "x86": "i686",
}

_SUPPORTED_ARCHES = {
    "aarch64", "armv7l", "i686", "x86_64",
}

_MANAGER_SYSTEMS = {
    "pkg": {"android"},
    "winget": {"windows"},
    "choco": {"windows"},
    "scoop": {"windows"},
    "apt": {"linux"},
    "dnf": {"linux"},
    "yum": {"linux"},
    "pacman": {"linux"},
    "zypper": {"linux"},
    "apk": {"linux"},
    "brew": {"linux", "macos"},
}


def normalize_architecture(value: str | None) -> str:
    """Normalize common architecture labels without guessing unknown values."""
    raw = value.strip().lower() if isinstance(value, str) else ""
    return _ARCH_ALIASES.get(raw, raw)


def normalize_system(system: str | None, platform_id: str | None = None) -> str:
    """Return android/linux/macos/windows/unknown from explicit host facts."""
    raw = system.strip().lower() if isinstance(system, str) else ""
    if raw in {"windows", "windows_nt", "win32"}:
        return "windows"
    if raw in {"darwin", "mac", "macos"}:
        return "macos"
    if raw == "linux":
        return "android" if platform_id == "android-termux" else "linux"
    if platform_id == "android-termux":
        return "android"
    return "unknown"


def assess_manager(manager_id: str, *, system: str, architecture: str,
                   platform_id: str | None = None) -> dict:
    """Assess host compatibility for one detected manager, without running it."""
    manager_id = manager_id if isinstance(manager_id, str) else ""
    platform_id = platform_id.strip().lower() if isinstance(platform_id, str) else None
    normalized_system = normalize_system(system, platform_id)
    normalized_arch = normalize_architecture(architecture)
    supported_systems = _MANAGER_SYSTEMS.get(manager_id, set())
    system_ok = normalized_system in supported_systems
    architecture_known = normalized_arch in _SUPPORTED_ARCHES
    if not supported_systems:
        reason = "Gestor fuera del catálogo de compatibilidad de UMA."
    elif not system_ok:
        reason = "El gestor detectado no corresponde al sistema operativo identificado."
    elif not architecture_known:
        reason = "Arquitectura no reconocida; se requiere revisión manual."
    else:
        reason = "Host compatible a nivel de sistema y arquitectura; el repositorio aún debe validar cada paquete."
    return {
        "manager": manager_id,
        "system": normalized_system,
        "architecture": normalized_arch or "unknown",
        "compatible": bool(system_ok and architecture_known),
        "system_compatible": bool(system_ok),
        "architecture_recognized": bool(architecture_known),
        "reason": reason,
        "package_repository_verified": False,
    }


def assess_detected_managers(managers, *, system: str | None = None,
                             architecture: str | None = None,
                             platform_id: str | None = None) -> dict:
    """Return a read-only compatibility report for all detected managers."""
    system_value = system if system is not None else _platform.system()
    architecture_value = architecture if architecture is not None else _platform.machine()
    rows = []
    for manager in managers or []:
        manager_id = getattr(manager, "id", None)
        if not isinstance(manager_id, str):
            continue
        rows.append(assess_manager(
            manager_id, system=system_value, architecture=architecture_value,
            platform_id=platform_id,
        ))
    return {
        "schema_version": 1,
        "system": normalize_system(system_value, platform_id),
        "architecture": normalize_architecture(architecture_value) or "unknown",
        "managers": rows,
        "mutations_enabled": False,
        "repository_validation": "not_performed",
        "source": "local-host",
    }
