"""Inventario local, privado y de solo lectura de herramientas de UMA.

Solo consulta ejecutables conocidos y sus versiones con argumentos fijos,
sin shell y con timeout corto. Nunca devuelve rutas absolutas ni modifica
paquetes o configuración del host.
"""
from __future__ import annotations

import ntpath
from concurrent.futures import ThreadPoolExecutor
import os
import platform
import re
import sys

from uma_devtools import PROFILES, TOOLS, inspect_tool
from uma_packages import detect_managers
from uma_platform import capabilities_dict


PROBE_TIMEOUT_SECONDS = 0.5
MAX_PARALLEL_PROBES = 4


TOOL_CATEGORIES = {
    "python": "runtime", "node": "runtime", "java": "runtime", "rustc": "runtime",
    "pip": "package", "npm": "package", "cargo": "package",
    "git": "version_control", "gh": "version_control",
    "clang": "native_build", "make": "native_build", "cmake": "native_build",
    "pkg-config": "native_build", "adb": "android",
}


def _safe_basename(value):
    if not isinstance(value, str) or not value:
        return None
    # ntpath handles both Windows and POSIX separators on every host.
    name = ntpath.basename(value.replace("/", "\\"))
    return name[:80] or None


def _safe_version(value):
    if not isinstance(value, str):
        return None
    line = value.splitlines()[0].strip() if value.splitlines() else ""
    line = re.sub(r"(?i)\s+from\s+.*$", "", line)
    line = re.sub(r"[A-Za-z]:\\[^\s]+", "<ruta>", line)
    line = re.sub(r"/[^\s]+", "<ruta>", line)
    line = "".join(ch for ch in line if ch.isprintable())
    line = re.sub(r"\s+", " ", line).strip()
    return line[:120] or None

def _runtime_environment(platform_id):
    prefix = os.environ.get("PREFIX", "")
    if "com.termux" in prefix or os.environ.get("TERMUX_VERSION"):
        return "termux"
    if platform_id == "android-termux" or sys.platform.startswith("android") or os.environ.get("ANDROID_ROOT"):
        return "android"
    if platform_id == "windows":
        return "windows"
    if platform_id == "posix":
        return "linux_or_unix"
    return "unknown"


def collect_tool_inventory(
    which=None,
    manager_detector=detect_managers,
    inspector=inspect_tool,
    platform_info=capabilities_dict,
    machine=platform.machine,
    python_version=platform.python_version,
):
    """Return a bounded inventory with no absolute paths or mutating actions."""
    import shutil

    resolve = which or shutil.which
    platform_data = platform_info() or {}
    platform_id = str(platform_data.get("platform_id", "unknown"))[:48]
    detected_by_id = {}
    for tool_id, tool in TOOLS.items():
        detected = None
        for candidate in tool.candidates:
            detected = resolve(candidate)
            if detected:
                break
        detected_by_id[tool_id] = detected

    def probe(tool_id):
        try:
            return inspector(tool_id, which=resolve, timeout=PROBE_TIMEOUT_SECONDS)
        except Exception:
            return {"id": tool_id, "installed": True, "executable": None, "version": None}

    details_by_id = {}
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL_PROBES) as pool:
        futures = {
            tool_id: pool.submit(probe, tool_id)
            for tool_id, detected in detected_by_id.items() if detected
        }
        for tool_id, future in futures.items():
            try:
                details_by_id[tool_id] = future.result()
            except Exception:
                details_by_id[tool_id] = {
                    "id": tool_id, "installed": True, "executable": None, "version": None,
                }

    tools = []
    installed_by_id = {}
    for tool_id, tool in TOOLS.items():
        detected = detected_by_id[tool_id]
        details = details_by_id.get(tool_id, {
            "id": tool_id, "installed": False, "executable": None, "version": None,
        })
        installed = bool(details.get("installed")) if detected else False
        version = _safe_version(details.get("version")) if installed else None
        executable = _safe_basename(details.get("executable") or detected) if installed else None
        version_ok = bool(version) and "versión no consultable" not in version.lower()
        status = "missing" if not installed else ("available" if version_ok else "version_unavailable")
        installed_by_id[tool_id] = installed
        tools.append({
            "id": tool_id,
            "category": TOOL_CATEGORIES.get(tool_id, "other"),
            "installed": installed,
            "status": status,
            "executable": executable,
            "version": version,
        })

    profiles = []
    for profile in PROFILES.values():
        missing_required = [name for name in profile.required if not installed_by_id.get(name, False)]
        missing_optional = [name for name in profile.optional if not installed_by_id.get(name, False)]
        profiles.append({
            "id": profile.id,
            "description": profile.description[:180],
            "ready": not missing_required,
            "required_count": len(profile.required),
            "optional_count": len(profile.optional),
            "missing_required": missing_required,
            "missing_optional": missing_optional,
        })

    managers = []
    for item in manager_detector():
        managers.append({"id": str(item.id)[:40], "family": str(item.family)[:40]})

    try:
        architecture = str(machine() or "unknown")[:40]
    except Exception:
        architecture = "unknown"
    try:
        py_version = str(python_version() or "unknown")[:40]
    except Exception:
        py_version = "unknown"

    return {
        "schema_version": 2,
        "platform": platform_data,
        "architecture": architecture,
        "python_version": py_version,
        "runtime_environment": _runtime_environment(platform_id),
        "tools": tools,
        "profiles": profiles,
        "managers": managers,
        "mutations_enabled": False,
        "source": "local-host",
        "probe_policy": {"timeout_seconds": PROBE_TIMEOUT_SECONDS, "max_parallel_probes": MAX_PARALLEL_PROBES, "shell": False, "catalog_only": True},
    }
