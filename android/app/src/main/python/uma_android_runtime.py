"""Embedded UMA runtime and local services for the standalone Android app."""
from __future__ import annotations

import base64
import hashlib
import importlib
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from http.server import ThreadingHTTPServer

CORE_MODULES = (
    "uma_audit", "uma_backup_history", "agent_runtime", "uma_backup", "uma_projects", "uma_git",
    "uma_agents", "uma_diagnostics", "uma_platform", "uma_scheduler",
    "uma_packages", "uma_linux_env", "uma_run", "uma_devtools",
    "uma_telemetry", "uma_tool_inventory", "uma_terminal",
    "agent_bridge", "uma_console", "uma_mcp",
)
_services = None
_services_lock = threading.RLock()


def self_test(state_dir: str) -> str:
    root = os.path.abspath(state_dir)
    state = os.path.join(root, ".uma")
    os.makedirs(state, mode=0o700, exist_ok=True)
    os.chmod(state, 0o700)
    loaded, failures = [], {}
    for name in CORE_MODULES:
        try:
            importlib.import_module(name)
            loaded.append(name)
        except Exception as exc:
            failures[name] = (type(exc).__name__ + ": " + str(exc))[:500]
    process_ok, process_error = False, None
    try:
        probe = subprocess.run(
            ["/system/bin/sh", "-c", "printf UMA_ANDROID_SUBPROCESS_OK"],
            capture_output=True, text=True, timeout=20, check=False,
        )
        process_ok = probe.returncode == 0 and probe.stdout.strip() == "UMA_ANDROID_SUBPROCESS_OK"
        if not process_ok:
            process_error = ("exit=" + str(probe.returncode) + " stderr=" + probe.stderr[:300])
    except Exception as exc:
        process_error = (type(exc).__name__ + ": " + str(exc))[:500]
    return json.dumps({
        "ok": not failures,
        "subprocess_ok": process_ok,
        "subprocess_error": process_error,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "loaded": loaded,
        "failures": failures,
    }, ensure_ascii=False, separators=(",", ":"))


def start_services(project_root: str, state_dir: str, dist_dir: str, local_token: str) -> str:
    global _services
    with _services_lock:
        if _services:
            return json.dumps({"ok": True, "console_port": _services["console"].server_address[1],
                               "agent_port": _services["bridge"].server_address[1]})
        root = Path(project_root).expanduser().resolve()
        state = Path(state_dir).expanduser().resolve()
        dist = Path(dist_dir).expanduser().resolve()
        if root == state or root in state.parents or state in root.parents:
            raise ValueError("El estado privado debe estar separado del workspace")
        if not isinstance(local_token, str) or len(local_token) < 32:
            raise ValueError("Token local de aplicación no válido")
        if not root.is_dir() or not (dist / "index.html").is_file():
            raise ValueError("No existe el workspace o el build de Operations Studio")
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(state, 0o700)
        # Chaquopy runs inside Android's app sandbox: '/' is intentionally
        # inaccessible. Restrict secure descriptor traversal to this app's
        # private files directory rather than weakening symlink protections.
        private_root = state.parent.resolve(strict=True)
        if state.resolve(strict=True).parent != private_root:
            raise ValueError("El estado Android debe ser hijo directo del almacenamiento privado")
        os.environ["UMA_ANDROID_PRIVATE_ROOT"] = str(private_root)
        os.environ["PATH"] = "/system/bin:/system/xbin:" + os.environ.get("PATH", "")
        from agent_bridge import write_private_token, make_handler as bridge_handler
        from agent_runtime import AgentRuntime
        from uma_scheduler import LocalScheduler
        from uma_console import BridgeClient, make_handler as console_handler
        from uma_terminal import TerminalManager
        from uma_projects import ProjectRegistry
        from uma_diagnostics import DiagnosticStore
        from uma_agents import AgentRegistry

        agent_token = secrets.token_urlsafe(36)
        approval_token = secrets.token_urlsafe(36)
        agent_token_file = state / "agent.token"
        approval_token_file = state / "agent-approval.token"
        write_private_token(agent_token_file, agent_token)
        write_private_token(approval_token_file, approval_token)
        runtime = AgentRuntime(root, state, agent_token)
        scheduler = LocalScheduler(runtime, state)
        projects = ProjectRegistry(state)
        projects.refresh()
        if not projects.list_projects()["projects"]:
            projects.add("Mi espacio", str(root))
        diagnostics = DiagnosticStore(state)
        agents = AgentRegistry(state)
        terminal = TerminalManager(root, state_dir=state / "terminal", project_registry=projects)
        terminal_probe = None
        try:
            terminal_probe = terminal.create(title="Prueba interna Android")
            terminal.write(terminal_probe["id"], "echo UMA_ANDROID_CORE_PTY_OK" + chr(10))
            deadline = time.monotonic() + 6
            terminal_output = ""
            while time.monotonic() < deadline:
                chunk = terminal.read(terminal_probe["id"], 0)
                terminal_output = base64.b64decode(chunk["data"]).decode("utf-8", "replace")
                if "UMA_ANDROID_CORE_PTY_OK" in terminal_output:
                    break
                time.sleep(0.1)
            if "UMA_ANDROID_CORE_PTY_OK" not in terminal_output:
                raise RuntimeError("La PTY Python no completó su prueba de entrada/salida")
        finally:
            if terminal_probe:
                terminal.delete(terminal_probe["id"])

        bridge = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            bridge_handler(runtime, hashlib.sha256(approval_token.encode()).digest(), scheduler),
        )
        bridge.daemon_threads = True
        scheduler_thread = threading.Thread(target=scheduler.run_forever, name="uma-android-scheduler", daemon=True)
        bridge_thread = threading.Thread(target=bridge.serve_forever, name="uma-android-agent-bridge", daemon=True)
        scheduler_thread.start()
        bridge_thread.start()

        bridge_client = BridgeClient(
            "http://127.0.0.1:%d" % bridge.server_address[1],
            agent_token_file,
        )
        console = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            console_handler(dist, bridge_client, terminal, projects, diagnostics, agents, local_token),
        )
        console.daemon_threads = True
        console_thread = threading.Thread(target=console.serve_forever, name="uma-android-console", daemon=True)
        console_thread.start()
        _services = {
            "runtime": runtime, "scheduler": scheduler, "scheduler_thread": scheduler_thread,
            "bridge": bridge, "bridge_thread": bridge_thread,
            "console": console, "console_thread": console_thread, "terminal": terminal,
            "projects": projects, "state": state,
        }
        return json.dumps({
            "ok": True,
            "console_port": console.server_address[1],
            "agent_port": bridge.server_address[1],
            "project_count": len(projects.list_projects()["projects"]),
            "terminal_smoke_ok": True,
            "python": sys.version.split()[0],
        }, separators=(",", ":"))


def get_approval_details(job_id: str) -> str:
    if not isinstance(job_id, str) or not 1 <= len(job_id) <= 64:
        return json.dumps({"ok": False, "error": "ID de trabajo no válido"})
    with _services_lock:
        if not _services:
            return json.dumps({"ok": False, "error": "El núcleo UMA no está activo"})
        pending = _services["runtime"].pending_approval(job_id)
        if not pending:
            return json.dumps({"ok": False, "error": "No hay una aprobación pendiente"})
        return json.dumps({
            "ok": True, "job_id": job_id, "step_index": pending["index"],
            "step": pending["step"], "expires_in_seconds": pending["expires_in_seconds"],
        }, ensure_ascii=False)


def approve_job(job_id: str) -> str:
    if not isinstance(job_id, str) or not 1 <= len(job_id) <= 64:
        return json.dumps({"ok": False, "error": "ID de trabajo no válido"})
    with _services_lock:
        if not _services:
            return json.dumps({"ok": False, "error": "El núcleo UMA no está activo"})
        runtime = _services["runtime"]
        pending = runtime.pending_approval(job_id)
        if not pending:
            return json.dumps({"ok": False, "error": "La aprobación ya no está pendiente"})
        try:
            job = runtime.approve(job_id, pending["index"], pending["fingerprint"])
        except Exception as exc:
            return json.dumps({"ok": False, "error": (type(exc).__name__ + ": " + str(exc))[:400]})
        return json.dumps({"ok": True, "job_id": job_id, "status": job.get("status", "queued")})


def stop_services() -> str:
    global _services
    with _services_lock:
        services = _services
        _services = None
    if not services:
        return json.dumps({"ok": True, "stopped": False})
    errors = []
    try:
        services["terminal"].close_all()
    except Exception as exc:
        errors.append("terminal: " + str(exc)[:200])
    try:
        services["scheduler"].stop()
    except Exception as exc:
        errors.append("scheduler: " + str(exc)[:200])
    for key in ("console", "bridge"):
        server = services.get(key)
        if server:
            try:
                server.shutdown()
                server.server_close()
            except Exception as exc:
                errors.append(key + ": " + str(exc)[:200])
    return json.dumps({"ok": not errors, "stopped": True, "errors": errors})


def health() -> str:
    return json.dumps({"ok": True, "python": sys.version.split()[0]}, separators=(",", ":"))
