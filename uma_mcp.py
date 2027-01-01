"""Local stdio MCP adapter for UMA Agent Bridge.

The adapter never exposes the human approval token. Mutating work is submitted
to the existing runtime and remains blocked until the operator approves it.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

PROTOCOL_VERSION = "2025-03-26"
MAX_LINE = 2_100_000


def tool_catalog():
    return [
        {"name": "uma_capabilities", "description": "Consultar capacidades reales del sistema anfitrión.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "uma_status", "description": "Consultar estado del Agent Bridge local.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "uma_queue", "description": "Consultar ocupación y límites de la cola local.",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "uma_jobs", "description": "Listar trabajos recientes del proyecto autorizado.",
         "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 100}},
                         "additionalProperties": False}},
        {"name": "uma_workspace_list", "description": "Listar archivos no protegidos del workspace autorizado.",
         "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "maxLength": 1024}},
                         "additionalProperties": False}},
        {"name": "uma_workspace_read", "description": "Leer un archivo de texto permitido del workspace autorizado.",
         "inputSchema": {"type": "object", "required": ["path"],
                         "properties": {"path": {"type": "string", "minLength": 1, "maxLength": 1024}},
                         "additionalProperties": False}},
        {"name": "uma_workspace_history", "description": "Consultar versiones de backup verificadas de un archivo del workspace autorizado; solo lectura, no restaura.",
         "inputSchema": {"type": "object", "required": ["path"],
                         "properties": {"path": {"type": "string", "minLength": 1, "maxLength": 1024},
                                        "limit": {"type": "integer", "minimum": 1, "maximum": 50}},
                         "additionalProperties": False}},
        {"name": "uma_workspace_recovery", "description": "Consultar un catálogo paginado de versiones verificadas del proyecto, incluidas rutas eliminadas; solo lectura.",
         "inputSchema": {"type": "object",
                         "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 100},
                                        "offset": {"type": "integer", "minimum": 0, "maximum": 10000}},
                         "additionalProperties": False}},
        {"name": "uma_workspace_retention_preview", "description": "Previsualizar candidatos de retención de backups del proyecto; solo lectura, nunca elimina copias.",
         "inputSchema": {"type": "object",
                         "properties": {"keep_latest_per_path": {"type": "integer", "minimum": 1, "maximum": 100},
                                        "older_than_days": {"type": "integer", "minimum": 1, "maximum": 3650}},
                         "additionalProperties": False}},
        {"name": "uma_submit_job", "description": "Proponer un trabajo UMA. Escrituras, borrados y ejecución quedan esperando aprobación humana local.",
         "inputSchema": {"type": "object", "required": ["title", "steps"],
                         "properties": {"title": {"type": "string", "minLength": 1, "maxLength": 200},
                                        "steps": {"type": "array", "minItems": 1, "maxItems": 32,
                                                  "items": {"type": "object"}}},
                         "additionalProperties": False}},
    ]


def _json_result(value, is_error=False):
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}],
            "isError": bool(is_error)}


def call_tool(name, arguments, bridge_call):
    if not isinstance(arguments, dict):
        raise ValueError("Los argumentos deben ser un objeto")
    if name == "uma_capabilities":
        result = bridge_call("GET", "/v1/capabilities")
    elif name == "uma_status":
        result = bridge_call("GET", "/health")
    elif name == "uma_queue":
        result = bridge_call("GET", "/v1/queue")
    elif name == "uma_jobs":
        limit = arguments.get("limit", 50)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit debe estar entre 1 y 100")
        result = bridge_call("GET", "/v1/jobs?limit=%d" % limit)
    elif name == "uma_workspace_list":
        path = arguments.get("path", ".")
        if not isinstance(path, str) or len(path) > 1024:
            raise ValueError("path no válido")
        result = bridge_call("GET", "/v1/workspace/list?" + urllib.parse.urlencode({"path": path}))
    elif name == "uma_workspace_read":
        path = arguments.get("path")
        if not isinstance(path, str) or not path or len(path) > 1024:
            raise ValueError("path no válido")
        result = bridge_call("GET", "/v1/workspace/read?" + urllib.parse.urlencode({"path": path}))
    elif name == "uma_workspace_history":
        path = arguments.get("path")
        limit = arguments.get("limit", 20)
        if (not isinstance(path, str) or not path or len(path) > 1024
                or path.startswith("/") or chr(92) in path or chr(0) in path
                or any(part == ".." for part in path.split("/"))):
            raise ValueError("path no válido")
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("limit debe estar entre 1 y 50")
        result = bridge_call("GET", "/v1/workspace/history?" + urllib.parse.urlencode({"path": path, "limit": limit}))
    elif name == "uma_workspace_recovery":
        limit = arguments.get("limit", 50)
        offset = arguments.get("offset", 0)
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit debe estar entre 1 y 100")
        if type(offset) is not int or not 0 <= offset <= 10000:
            raise ValueError("offset fuera de rango")
        result = bridge_call("GET", "/v1/workspace/recovery?" + urllib.parse.urlencode(
            {"limit": limit, "offset": offset}))
    elif name == "uma_workspace_retention_preview":
        keep_latest = arguments.get("keep_latest_per_path", 5)
        older_than = arguments.get("older_than_days", 30)
        if type(keep_latest) is not int or not 1 <= keep_latest <= 100:
            raise ValueError("keep_latest_per_path debe estar entre 1 y 100")
        if type(older_than) is not int or not 1 <= older_than <= 3650:
            raise ValueError("older_than_days debe estar entre 1 y 3650")
        result = bridge_call("GET", "/v1/workspace/retention/preview?" + urllib.parse.urlencode(
            {"keep_latest_per_path": keep_latest, "older_than_days": older_than}))
    elif name == "uma_submit_job":
        title, steps = arguments.get("title"), arguments.get("steps")
        if not isinstance(title, str) or not title.strip() or len(title) > 200:
            raise ValueError("title no válido")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 32 or any(not isinstance(x, dict) for x in steps):
            raise ValueError("steps debe contener entre 1 y 32 objetos")
        result = bridge_call("POST", "/v1/jobs", {"title": title, "steps": steps})
    else:
        raise ValueError("Herramienta UMA desconocida")
    return _json_result(result)


def handle_message(message, bridge_call):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": message.get("id") if isinstance(message, dict) else None,
                "error": {"code": -32600, "message": "Invalid Request"}}
    method = message.get("method")
    request_id = message.get("id")
    if not isinstance(method, str) or not method:
        return {"jsonrpc": "2.0", "id": request_id,
                "error": {"code": -32600, "message": "Invalid Request"}}
    params = message.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return {"jsonrpc": "2.0", "id": request_id,
                "error": {"code": -32602, "message": "Invalid params"}}
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "initialize":
        requested = params.get("protocolVersion", PROTOCOL_VERSION)
        version = requested if requested == PROTOCOL_VERSION else PROTOCOL_VERSION
        return {"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": version, "capabilities": {"tools": {}},
            "serverInfo": {"name": "uma-local-bridge", "version": "1.0.0"},
            "instructions": "UMA se ejecuta localmente. Las operaciones sensibles requieren aprobación humana en Termux."
        }}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": tool_catalog()}}
    if method == "tools/call":
        try:
            result = call_tool(params.get("name"), params.get("arguments", {}), bridge_call)
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except (ValueError, RuntimeError, OSError, TypeError, KeyError) as exc:
            return {"jsonrpc": "2.0", "id": request_id,
                    "result": _json_result({"error": str(exc)}, is_error=True)}
    if method and str(method).startswith("notifications/"):
        return None
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": -32601, "message": "Method not found"}}


class BridgeConnection:
    def __init__(self, state, base_url="http://127.0.0.1:8766"):
        parsed = urlsplit(base_url)
        try:
            valid_port = parsed.port is None or 1 <= parsed.port <= 65535
        except ValueError:
            valid_port = False
        if (parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "::1", "localhost")
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in ("", "/") or not valid_port):
            raise ValueError("MCP local solo admite Agent Bridge HTTP en loopback sin rutas adicionales")
        self.base_url = base_url.rstrip("/")
        state_path = Path(state).expanduser()
        if state_path.is_symlink():
            raise ValueError("La carpeta de estado MCP no puede ser un enlace simbólico")
        token_path = state_path / "agent.token"
        if not hasattr(os, "O_NOFOLLOW"):
            raise ValueError("El sistema no permite abrir agent.token sin seguir enlaces")
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            token_fd = os.open(str(token_path), flags)
        except OSError:
            raise ValueError("agent.token no se puede abrir de forma segura") from None
        try:
            info = os.fstat(token_fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("agent.token debe ser un archivo regular")
            if os.name == "posix" and info.st_mode & 0o077:
                raise ValueError("agent.token debe tener permisos privados 0600")
            if info.st_size > 4096:
                raise ValueError("agent.token supera el límite permitido")
            raw = os.read(token_fd, 4097)
            if len(raw) > 4096:
                raise ValueError("agent.token supera el límite permitido")
            try:
                self.token = raw.decode("utf-8").strip()
            except UnicodeError:
                raise ValueError("agent.token no contiene UTF-8 válido") from None
        finally:
            os.close(token_fd)
        if len(self.token) < 24:
            raise ValueError("Token local ausente o inválido")

    def __call__(self, method, path, data=None):
        raw = None if data is None else json.dumps(data).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=raw, method=method,
                                         headers={"Authorization": "Bearer " + self.token,
                                                  "Accept": "application/json",
                                                  "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read(1_000_001)
            if len(raw) > 1_000_000:
                raise RuntimeError("Respuesta del Agent Bridge demasiado grande")
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise RuntimeError("Respuesta del Agent Bridge no válida")
            return value
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read(65536).decode("utf-8"))
            except (ValueError, UnicodeError):
                detail = {"error": "respuesta HTTP no válida"}
            raise RuntimeError("Agent Bridge HTTP %d: %s" % (exc.code, str(detail.get("error", "error"))[:240])) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError("Agent Bridge local no disponible: " + str(exc)) from None


def main():
    state = os.environ.get("UMA_STATE", str(Path.home() / ".uma"))
    base_url = os.environ.get("UMA_AGENT_URL", "http://127.0.0.1:8766")
    try:
        bridge = BridgeConnection(state, base_url)
    except (OSError, ValueError) as exc:
        print("UMA MCP: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(1)
    for line in sys.stdin:
        if len(line.encode("utf-8")) > MAX_LINE:
            continue
        try:
            message = json.loads(line)
            reply = handle_message(message, bridge)
        except (ValueError, UnicodeError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
