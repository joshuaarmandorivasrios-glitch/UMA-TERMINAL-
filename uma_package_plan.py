"""Planes de operaciones de paquetes: preflight local, sin ejecutar comandos."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil

from uma_packages import PackageError, build_command
from uma_package_policy import assess_manager


_PACKAGE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+_.:@-]{0,159}$")
_ALLOWED_ACTIONS = {"install", "remove"}
_KNOWN_MANAGERS = {"pkg", "apt", "dnf", "yum", "pacman", "zypper",
                   "apk", "brew", "winget", "choco", "scoop"}


def _executable_available(executable: str) -> bool:
    if not isinstance(executable, str) or not executable:
        return False
    if os.path.isabs(executable) or os.sep in executable:
        return os.path.isfile(executable) and os.access(executable, os.X_OK)
    return shutil.which(executable) is not None


def plan_package_operation(manager, action: str, package: str, *,
                           system: str, architecture: str,
                           platform_id: str | None = None) -> dict:
    """Create a reviewable plan. This function never invokes a package manager."""
    if action not in _ALLOWED_ACTIONS:
        raise PackageError("El plan solo admite instalar o quitar un paquete individual")
    if not isinstance(package, str) or not _PACKAGE_ID.fullmatch(package) or ".." in package:
        raise PackageError("Identificador de paquete no válido; usa un nombre simple sin opciones ni rutas")
    if manager is None or manager.id not in _KNOWN_MANAGERS:
        raise PackageError("Gestor desconocido o no detectado")
    compatibility = assess_manager(
        manager.id, system=system, architecture=architecture,
        platform_id=platform_id,
    )
    executable_present = _executable_available(manager.executable)
    checks = [
        {"id": "known_manager", "passed": True, "detail": "Gestor incluido en el catálogo fijo de UMA."},
        {"id": "host_compatibility", "passed": compatibility["compatible"],
         "detail": compatibility["reason"]},
        {"id": "executable_present", "passed": executable_present,
         "detail": "Ejecutable detectado." if executable_present else "El ejecutable ya no está disponible."},
        {"id": "package_identifier", "passed": True, "detail": "Identificador validado; no se permiten opciones ni rutas."},
    ]
    blocked = any(not item["passed"] for item in checks)
    command = []
    if not blocked:
        try:
            argv = build_command(manager, action, package, confirmed=False)
            command = [manager.id, *argv[1:]]
        except PackageError:
            checks.append({"id": "command_template", "passed": False,
                           "detail": "No se pudo construir un comando desde el catálogo fijo."})
            blocked = True
    plan_material = {
        "manager": manager.id, "action": action, "package": package,
        "system": compatibility["system"], "architecture": compatibility["architecture"],
        "command": command,
    }
    fingerprint = hashlib.sha256(json.dumps(
        plan_material, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")).hexdigest()
    return {
        "schema_version": 1,
        "plan_id": fingerprint[:24],
        "fingerprint": fingerprint,
        "status": "blocked" if blocked else "review_required",
        "manager": manager.id,
        "action": action,
        "package": package,
        "host": {"system": compatibility["system"],
                 "architecture": compatibility["architecture"]},
        "preflight": checks,
        "command_argv": command,
        "repository_validation": "not_performed",
        "repository_verification_required": True,
        "approval_required": True,
        "execution_enabled": False,
        "dry_run": True,
        "postflight": {"status": "not_run", "checks": []},
        "rollback": {"supported": False,
                     "reason": "La reversión automática no se promete para gestores nativos; se requiere un plan separado."},
        "warnings": [
            "La disponibilidad y versión del paquete no se han consultado en el repositorio.",
            "Este plan no ejecuta búsquedas, descargas, instalaciones ni eliminaciones.",
            "La aprobación de este plan no está conectada a un ejecutor en esta versión.",
        ],
    }
