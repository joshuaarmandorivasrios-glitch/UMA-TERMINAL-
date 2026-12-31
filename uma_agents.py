"""Catálogo local de agentes y adaptadores CLI explícitos; nunca almacena credenciales."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import secrets
import stat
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
        fd = None
        try:
            flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(str(self.path), flags)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
                return {}
            raw = bytearray()
            while len(raw) <= 65536:
                chunk = os.read(fd, min(8192, 65537 - len(raw)))
                if not chunk:
                    break
                raw.extend(chunk)
            if len(raw) > 65536:
                return {}
            value = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeError, ValueError, TypeError):
            return {}
        finally:
            if fd is not None:
                os.close(fd)
        if not isinstance(value, dict):
            return {}
        clean = {}
        for agent_id in ("nova", "claude", "codex"):
            row = value.get(agent_id)
            executable = row.get("executable") if isinstance(row, dict) else None
            if isinstance(executable, str) and executable and len(executable) <= 1024 and "\\0" not in executable:
                clean[agent_id] = {"executable": executable}
        return clean

    def _save(self, value):
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.state, 0o700)
        payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        tmp = self.state / (".agents-%d-%s.tmp" % (os.getpid(), secrets.token_hex(4)))
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(str(tmp), str(self.path))
            os.chmod(self.path, 0o600)
        finally:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass

    def configure(self, agent_id, executable):
        if agent_id not in PROFILES or PROFILES[agent_id]["kind"] != "command":
            raise ValueError("Perfil de agente no configurable")
        if not isinstance(executable, str) or not executable.strip() or len(executable) > 1024 or "\\0" in executable:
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
