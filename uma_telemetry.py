"""Lectura de telemetría básica del host usando solo la biblioteca estándar.

No recopila rutas de proyectos, nombres de usuario, procesos ni contenido de archivos.
Los campos no disponibles se devuelven como None.
"""
from __future__ import annotations

import os
import platform
import shutil
import time
from pathlib import Path


def _meminfo():
    values = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            key, _, rest = line.partition(":")
            fields = rest.strip().split()
            if fields:
                values[key] = int(fields[0]) * 1024
    except (OSError, ValueError):
        return None, None
    total = values.get("MemTotal")
    available = values.get("MemAvailable", values.get("MemFree"))
    return total, available


def collect_telemetry():
    """Return a privacy-minimized snapshot; never raises for optional metrics."""
    total_memory, available_memory = _meminfo()
    if total_memory is None and hasattr(os, "sysconf"):
        try:
            total_memory = int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
        except (OSError, ValueError, TypeError):
            total_memory = None
    try:
        disk = shutil.disk_usage(Path.home())
        disk_data = {"total_bytes": disk.total, "used_bytes": disk.used, "free_bytes": disk.free}
    except OSError:
        disk_data = {"total_bytes": None, "used_bytes": None, "free_bytes": None}
    try:
        load = list(os.getloadavg()) if hasattr(os, "getloadavg") else None
    except (OSError, ValueError):
        load = None
    try:
        uptime = float(Path("/proc/uptime").read_text(encoding="ascii").split()[0])
    except (OSError, ValueError, IndexError):
        uptime = None
    return {
        "platform": platform.system() or "unknown",
        "platform_release": platform.release()[:80],
        "architecture": platform.machine()[:40],
        "python_version": platform.python_version(),
        "cpu_count": os.cpu_count(),
        "load_average": load,
        "memory": {
            "total_bytes": total_memory,
            "available_bytes": available_memory,
        },
        "disk_home": disk_data,
        "uptime_seconds": uptime,
        "sampled_at": time.time(),
        "source": "local-host",
    }
