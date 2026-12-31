#!/usr/bin/env python3
"""Diagnóstico local de UMA. No envía datos ni muestra credenciales."""
from __future__ import annotations

import json
import os
import shutil
import socket
import stat
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from uma_audit import AuditError, HashChainAuditLog


def inspect_token(path: Path):
    """Valida un token privado sin seguir symlinks ni devolver su contenido."""
    if not hasattr(os, "O_NOFOLLOW"):
        return False, "el sistema no permite abrir sin seguir enlaces", None
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | os.O_NOFOLLOW
    try:
        fd = os.open(str(path), flags)
    except FileNotFoundError:
        return False, "no existe", None
    except OSError:
        return False, "no se pudo abrir de forma segura", None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return False, "no es un archivo regular", None
        if info.st_mode & 0o077:
            return False, "permisos demasiado abiertos (se requiere 600)", None
        if info.st_size > 4096:
            return False, "supera el límite de tamaño", None
        raw = os.read(fd, 4097)
        if len(raw) > 4096:
            return False, "supera el límite de tamaño", None
        try:
            token = raw.decode("utf-8").strip()
        except UnicodeError:
            return False, "no contiene texto UTF-8 válido", None
        if len(token) < 24:
            return False, "contenido demasiado corto", None
        return True, "archivo privado válido", token
    finally:
        os.close(fd)


def request_json(url: str, token: str | None = None, timeout: float = 2.5):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError("HTTP %s" % response.status)
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise RuntimeError("respuesta demasiado grande")
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError("respuesta JSON no válida")
    return value


def port_open(port: int, timeout: float = 0.4) -> bool:
    sock = socket.socket()
    sock.settimeout(timeout)
    try:
        return sock.connect_ex(("127.0.0.1", port)) == 0
    finally:
        sock.close()


def diagnose(state: Path, root: Path):
    results = []

    def add(level, label, detail):
        results.append((level, label, detail))

    state_safe = not state.is_symlink()
    if not state_safe:
        add("ERROR", "Carpeta de estado", "La ruta de estado es un enlace simbólico.")
    elif state.exists() and state.is_dir():
        add("OK", "Carpeta de estado", "Disponible.")
    else:
        add("WARN", "Carpeta de estado", "Todavía no existe; Agent Bridge la crea al iniciarse.")

    python_ok = sys.version_info >= (3, 10)
    add("OK" if python_ok else "ERROR", "Python",
        sys.version.split()[0] + (" · compatible" if python_ok else " · se requiere Python 3.10 o superior"))

    for filename in (
        "agent_bridge.py", "agent_runtime.py", "uma_console.py", "uma_terminal.py",
        "uma_scheduler.py", "uma_backup.py", "uma_audit.py", "uma_mcp.py",
        "uma_projects.py", "uma_run.py", "uma_devtools.py", "uma_packages.py",
        "uma_linux_env.py", "agentctl.py",
    ):
        add("OK" if (root / filename).is_file() else "ERROR",
            "Código " + filename,
            "Encontrado." if (root / filename).is_file() else "Falta el archivo.")

    audit_path = state / "agent-audit.jsonl"
    if state_safe and audit_path.is_symlink():
        add("ERROR", "Auditoría local", "El archivo de auditoría es un enlace simbólico.")
    elif state_safe and audit_path.is_file():
        try:
            audit = HashChainAuditLog(audit_path)
            report = audit.verify()
            add("OK" if report.get("valid") else "ERROR", "Auditoría local",
                "%s registro(s) verificados." % report.get("records", 0))
        except (AuditError, OSError):
            add("ERROR", "Auditoría local", "No se pudo verificar la cadena; no se modificó el registro.")
    else:
        add("WARN", "Auditoría local", "Todavía no existe un registro persistido.")

    for label, filename in (("Token Agent Bridge", "agent.token"),
                            ("Token de aprobación", "agent-approval.token")):
        if state_safe:
            ok, detail, token_value = inspect_token(state / filename)
        else:
            ok, detail, token_value = False, "carpeta de estado insegura", None
        add("OK" if ok else "ERROR", label, detail + ". Nunca se muestra el contenido.")

    agent_url = os.environ.get("UMA_AGENT_URL", "")
    if not agent_url and state_safe:
        try:
            args_fd = os.open(str(state / "agent-args"), os.O_RDONLY | os.O_NOFOLLOW)
            try:
                args_raw = os.read(args_fd, 4097).decode("utf-8").splitlines()
            finally:
                os.close(args_fd)
            if len(args_raw) >= 2 and args_raw[1].isdigit() and 1 <= int(args_raw[1]) <= 65535:
                agent_url = "http://127.0.0.1:" + args_raw[1]
        except (OSError, UnicodeError):
            pass
    agent_url = agent_url or "http://127.0.0.1:8766"
    try:
        parsed = urllib.parse.urlsplit(agent_url)
        valid_url = (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")
                     and parsed.path in ("", "/") and not parsed.username and not parsed.password
                     and not parsed.query and not parsed.fragment and (parsed.port is None or 1 <= parsed.port <= 65535))
    except ValueError:
        valid_url = False
    if not valid_url:
        add("ERROR", "Dirección Agent Bridge", "UMA_AGENT_URL debe apuntar a una dirección HTTP loopback válida.")
        agent_url = "http://127.0.0.1:8766"

    ok, _, token = inspect_token(state / "agent.token") if state_safe else (False, "", None)
    if ok and token:
        try:
            health = request_json(agent_url.rstrip("/") + "/health", token)
            ready = health.get("status") == "ready"
            add("OK" if ready else "ERROR", "Agent Bridge",
                "Conectado y listo." if ready else "Respondió, pero no está listo.")
        except urllib.error.HTTPError as exc:
            add("ERROR", "Agent Bridge", "Rechazó la conexión (HTTP %s). Revisa token y puerto." % exc.code)
        except (OSError, ValueError, RuntimeError) as exc:
            add("ERROR", "Agent Bridge", "No responde: %s." % type(exc).__name__)
    else:
        add("ERROR", "Agent Bridge", "No se pudo comprobar porque el token local no es válido.")

    if port_open(4174):
        try:
            request_json("http://127.0.0.1:4174/api/diagnostics?limit=1")
            add("OK", "API de consola (4174)", "Responde correctamente.")
            try:
                status = request_json("http://127.0.0.1:4174/api/status")
                connected = status.get("connected") is True
                add("OK" if connected else "WARN", "Agent Bridge desde consola",
                    "Conectado." if connected else "Desconectado: " + str(status.get("error", "sin detalle"))[:140])
            except (OSError, ValueError, RuntimeError, urllib.error.HTTPError):
                add("WARN", "Agent Bridge desde consola", "No se pudo consultar; revisa el estado del puente.")
            try:
                request_json("http://127.0.0.1:4174/api/queue")
                add("OK", "Cola local", "Consulta correcta.")
            except (OSError, ValueError, RuntimeError, urllib.error.HTTPError) as exc:
                add("WARN", "Cola local", "No disponible: %s." % type(exc).__name__)
        except (OSError, ValueError, RuntimeError, urllib.error.HTTPError) as exc:
            add("ERROR", "API de consola (4174)", "No respondió correctamente: %s." % type(exc).__name__)
    else:
        add("WARN", "API de consola (4174)", "Apagada. Se inicia con bash uma-web.sh dev.")

    if port_open(5173):
        try:
            with urllib.request.urlopen("http://127.0.0.1:5173/", timeout=2.5) as response:
                html = response.read(200_000).decode("utf-8", "replace")
                web_ok = response.status == 200 and 'id="root"' in html
            add("OK" if web_ok else "ERROR", "Operations Studio (5173)",
                "Vite/React responde en loopback." if web_ok else "Respuesta web inesperada.")
        except (OSError, ValueError, urllib.error.HTTPError) as exc:
            add("ERROR", "Operations Studio (5173)", "No respondió correctamente: %s." % type(exc).__name__)
    else:
        add("WARN", "Operations Studio (5173)", "Vista apagada. Se inicia con bash uma-web.sh dev.")

    web_assets = all((root / "web" / "console" / name).is_file()
                     for name in ("index.html", "app.js", "styles.css"))
    add("OK" if web_assets else "ERROR", "Recursos fallback",
        "HTML, JavaScript y estilos disponibles." if web_assets else "Faltan recursos en web/console.")

    react_assets = all((root / "apps" / "web" / name).is_file()
                       for name in ("package.json", "package-lock.json", "index.html", "vite.config.ts"))
    react_sources = all((root / "apps" / "web" / "src" / name).is_file()
                        for name in ("App.tsx", "TerminalView.tsx", "styles.css", "main.tsx"))
    add("OK" if react_assets and react_sources else "ERROR", "Recursos Operations Studio",
        "Fuentes React, TypeScript y lockfile disponibles." if react_assets and react_sources
        else "Faltan fuentes o manifiestos en apps/web.")

    return results


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Diagnóstico privado y local de UMA")
    parser.add_argument("--state", default=os.environ.get("UMA_STATE", str(Path.home() / ".uma")))
    args = parser.parse_args()
    state = Path(args.state).expanduser()
    root = Path(__file__).resolve().parent
    print("\nUMA · DIAGNÓSTICO LOCAL")
    print("No se envían datos a Internet ni se imprimen tokens.\n")
    results = diagnose(state, root)
    for level, label, detail in results:
        print("[%-5s] %-27s %s" % (level, label, detail))
    errors = sum(level == "ERROR" for level, _, _ in results)
    warnings = sum(level == "WARN" for level, _, _ in results)
    print("\nResultado: %d error(es), %d aviso(s)." % (errors, warnings))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
