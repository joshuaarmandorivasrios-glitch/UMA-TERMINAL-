"""Catálogo local de agentes y adaptadores CLI explícitos; nunca almacena credenciales."""
from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path

PROFILES = {
    "uma_runtime": {"name": "UMA Agent Runtime", "kind": "internal", "description": "Motor local de trabajos, permisos y aprobaciones.", "capabilities": ["workspace", "jobs", "audit", "human_approval"]},
    "nova": {"name": "NOVA", "kind": "command", "description": "Adaptador para el motor NOVA local; se configura por separado.", "capabilities": ["local_model", "text_generation"]},
    "claude": {"name": "Claude CLI", "kind": "command", "description": "Adaptador opcional al ejecutable local de Claude.", "capabilities": ["external_cli"]},
    "codex": {"name": "Codex CLI", "kind": "command", "description": "Adaptador opcional al ejecutable local Codex.", "capabilities": ["external_cli", "coding"]},
}


class AgentRegistry:
    def __init__(self, state_dir):
        self.state = Path(state_dir).expanduser().resolve()
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.state / "agents.json"
        try:
            os.chmod(self.state, 0o700)
        except OSError:
            pass

    def _load(self):
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, value):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)

    def configure(self, agent_id, executable):
        if agent_id not in PROFILES or PROFILES[agent_id]["kind"] != "command":
            raise ValueError("Perfil de agente no configurable")
        if not isinstance(executable, str) or not executable.strip() or len(executable) > 1024:
            raise ValueError("Indica un ejecutable válido")
        resolved = shutil.which(executable.strip())
        if not resolved:
            candidate = Path(executable).expanduser()
            if candidate.is_file() and os.access(candidate, os.X_OK):
                resolved = str(candidate.resolve())
        if not resolved or not os.path.isfile(resolved) or not os.access(resolved, os.X_OK):
            raise ValueError("No se encontró un ejecutable disponible")
        data = self._load()
        data[agent_id] = {"executable": str(Path(resolved).resolve())}
        self._save(data)
        return self.get(agent_id)

    def remove(self, agent_id):
        if agent_id not in PROFILES or PROFILES[agent_id]["kind"] != "command":
            raise ValueError("Perfil de agente no configurable")
        data = self._load()
        data.pop(agent_id, None)
        self._save(data)
        return {"id": agent_id, "configured": False}

    def get(self, agent_id, runtime_connected=False):
        if agent_id not in PROFILES:
            raise ValueError("Agente desconocido")
        profile = PROFILES[agent_id]
        if profile["kind"] == "internal":
            status = "connected" if runtime_connected else "offline"
            configured = True
        else:
            executable = self._load().get(agent_id, {}).get("executable")
            configured = bool(executable and os.path.isfile(executable) and os.access(executable, os.X_OK))
            status = "adapter_ready" if configured else "not_configured"
        return {"id": agent_id, "name": profile["name"], "kind": profile["kind"],
                "description": profile["description"], "capabilities": list(profile["capabilities"]),
                "configured": configured, "status": status}

    def list_agents(self, runtime_connected=False):
        return {"agents": [self.get(key, runtime_connected) for key in PROFILES]}


def main():
    parser = argparse.ArgumentParser(description="UMA independent agent adapter registry")
    parser.add_argument("--state", default=str(Path.home() / ".uma"))
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="list agent profiles and adapter readiness")
    configure = sub.add_parser("set", help="configure a local executable adapter")
    configure.add_argument("agent_id", choices=("nova", "claude", "codex"))
    configure.add_argument("executable")
    remove = sub.add_parser("remove", help="remove a local executable adapter")
    remove.add_argument("agent_id", choices=("nova", "claude", "codex"))
    args = parser.parse_args()
    registry = AgentRegistry(args.state)
    try:
        if args.action == "list":
            for row in registry.list_agents()["agents"]:
                print("%-12s %-20s %s" % (row["id"], row["status"], row["name"]))
        elif args.action == "set":
            row = registry.configure(args.agent_id, args.executable)
            print("Adaptador configurado: %s (%s)" % (row["name"], row["status"]))
            print("Nota: ejecutable detectado; todavía no se inicia una conversación.")
        elif args.action == "remove":
            registry.remove(args.agent_id)
            print("Adaptador eliminado: %s" % args.agent_id)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
