"""UMA embedded Python bootstrap for the independent Android app.

This smoke test imports the real local core modules without starting services.
"""
from __future__ import annotations

import importlib
import json
import os
import sys

CORE_MODULES = (
    "uma_audit",
    "agent_runtime",
    "uma_backup",
    "uma_projects",
    "uma_git",
    "uma_agents",
    "uma_diagnostics",
    "uma_platform",
    "uma_scheduler",
    "uma_packages",
    "uma_linux_env",
    "uma_run",
    "uma_devtools",
    "uma_telemetry",
    "uma_tool_inventory",
    "uma_terminal",
    "agent_bridge",
    "uma_console",
)


def self_test(state_dir: str) -> dict:
    root = os.path.abspath(state_dir)
    state = os.path.join(root, ".uma")
    os.makedirs(state, mode=0o700, exist_ok=True)
    os.chmod(state, 0o700)
    loaded = []
    failures = {}
    for name in CORE_MODULES:
        try:
            importlib.import_module(name)
            loaded.append(name)
        except Exception as exc:
            failures[name] = (type(exc).__name__ + ": " + str(exc))[:500]
    return {
        "ok": not failures,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "loaded": loaded,
        "failures": failures,
        "state_dir": state,
    }


def health() -> str:
    return json.dumps({"ok": True, "python": sys.version.split()[0]}, separators=(",", ":"))
