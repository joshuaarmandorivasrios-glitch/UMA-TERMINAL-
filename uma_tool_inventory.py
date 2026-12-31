"""Inventario local de herramientas disponibles para UMA.

Solo detecta ejecutables y gestores presentes. No instala, actualiza ni ejecuta
herramientas; tampoco expone rutas absolutas al navegador.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from uma_devtools import TOOLS
from uma_packages import detect_managers
from uma_platform import capabilities_dict


def collect_tool_inventory(which=shutil.which, manager_detector=detect_managers):
    tools = []
    for tool_id, tool in TOOLS.items():
        executable = next((candidate for candidate in tool.candidates if which(candidate)), None)
        tools.append({
            "id": tool_id,
            "installed": executable is not None,
            "executable": Path(executable).name if executable else None,
        })
    managers = [
        {"id": item.id, "family": item.family}
        for item in manager_detector()
    ]
    return {
        "platform": capabilities_dict(),
        "architecture": os.uname().machine if hasattr(os, "uname") else "unknown",
        "tools": tools,
        "managers": managers,
        "mutations_enabled": False,
        "source": "local-host",
    }
