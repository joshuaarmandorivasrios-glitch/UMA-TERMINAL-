"""Consola web local de UMA con lectura y solicitudes de escritura aprobables.

Sirve el build de Vite y expone una API same-origin que consulta Agent Bridge.
Nunca entrega tokens al navegador ni expone endpoints de aprobación/escritura.
"""
from __future__ import annotations

import argparse
import ipaddress
import hmac
import json
import mimetypes
import os
import platform
import posixpath
import re
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agent_bridge import read_private_token
from uma_terminal import TerminalManager, TerminalError
from uma_projects import ProjectRegistry, ProjectError
from uma_git import GitWorkspace, GitError
from uma_diagnostics import DiagnosticStore
from uma_agents import AgentRegistry
from uma_telemetry import collect_telemetry
from uma_tool_inventory import collect_tool_inventory
from uma_packages import detect_managers
from uma_package_policy import assess_detected_managers
from uma_package_plan import plan_package_operation
from uma_package_metadata import query_package_metadata, PackageMetadataError
from uma_package_resolver import resolve_package_dependencies, PackageResolutionError
from uma_package_audit import audit_package_dependencies, PackageAuditError
from uma_packages import PackageError


def is_loopback_host(host: str) -> bool:
    value = (host or "").strip("[]").lower()
    if value == "localhost":
        return True
    try:
        return ipaddress.ip_address(value).is_loopback
    except ValueError:
        return False




def is_allowed_local_origin(origin: str, hostname: str, host_port,
                            server_port: int) -> bool:
    """Accept same-origin requests and the one fixed local Vite development origin."""
    try:
        parsed = urllib.parse.urlsplit(origin)
        origin_host = parsed.hostname or ""
        origin_port = parsed.port
    except ValueError:
        return False
    if (parsed.scheme != "http" or not is_loopback_host(origin_host)
            or parsed.username or parsed.password or parsed.path not in ("", "/")
            or parsed.query or parsed.fragment):
        return False
    same_origin = (origin_host.lower() == hostname.lower()
                   and origin_port == host_port == server_port)
    vite_dev_origin = (origin == "http://127.0.0.1:5173"
                       and hostname.lower() == "127.0.0.1"
                       and host_port == server_port)
    return same_origin or vite_dev_origin

def validate_bridge_url(value: str) -> str:
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme != "http" or not parsed.hostname or not is_loopback_host(parsed.hostname):
        raise ValueError("UMA Agent Bridge debe usar HTTP en una dirección loopback local")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("URL del Agent Bridge no válida")
    if parsed.path not in ("", "/"):
        raise ValueError("La URL del Agent Bridge no debe incluir rutas")
    if parsed.port is not None and not 1 <= parsed.port <= 65535:
        raise ValueError("Puerto del Agent Bridge no válido")
    return value.rstrip("/")


class BridgeClient:
    def __init__(self, url: str, token_file: Path):
        self.url = validate_bridge_url(url)
        self.token_file = token_file

    def _token(self) -> str:
        try:
            return read_private_token(self.token_file)
        except FileNotFoundError:
            raise RuntimeError("No se encontró el token local del agente") from None
        except ValueError as exc:
            raise RuntimeError("El token local del agente no es seguro: " + str(exc)) from None

    def get(self, path: str):
        return self._request("GET", path)

    def post(self, path: str, payload):
        return self._request("POST", path, payload)

    def _request(self, method: str, path: str, payload=None):
        if not path.startswith("/") or ".." in path.split("/"):
            raise RuntimeError("Ruta interna no válida")
        headers = {"Authorization": "Bearer " + self._token(), "Accept": "application/json"}
        raw_body = None
        if payload is not None:
            raw_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.url + path, data=raw_body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status not in (200, 202):
                    raise RuntimeError("Agent Bridge no disponible")
                raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise RuntimeError("Respuesta del Agent Bridge demasiado grande")
                value = json.loads(raw.decode("utf-8"))
                if not isinstance(value, dict):
                    raise RuntimeError("Respuesta del Agent Bridge no válida")
                return value
        except urllib.error.HTTPError as exc:
            raise RuntimeError("Agent Bridge rechazó la operación (HTTP %s)" % exc.code) from None
        except ConnectionRefusedError:
            raise RuntimeError("Conexión rechazada: Agent Bridge no está escuchando en el puerto configurado") from None
        except TimeoutError:
            raise RuntimeError("Tiempo de espera agotado al consultar Agent Bridge") from None
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, ConnectionRefusedError):
                message = "Conexión rechazada: Agent Bridge no está escuchando"
            elif isinstance(reason, TimeoutError):
                message = "Tiempo de espera agotado al consultar Agent Bridge"
            else:
                message = "No se pudo conectar con Agent Bridge (" + type(reason).__name__ + ")"
            raise RuntimeError(message) from None
        except (OSError, ValueError, UnicodeError) as exc:
            raise RuntimeError("Respuesta local no válida o fallo de E/S (" + type(exc).__name__ + ")") from None


def safe_jobs(value):
    rows = value.get("jobs", [])
    if not isinstance(rows, list):
        return []
    result = []
    for job in rows[:50]:
        if not isinstance(job, dict):
            continue
        job_id = job.get("id")
        if not isinstance(job_id, str) or len(job_id) > 64:
            continue
        steps = job.get("steps", [])
        results = job.get("results", [])
        result.append({
            "id": job_id,
            "title": str(job.get("title", "Trabajo UMA"))[:120],
            "status": str(job.get("status", "unknown"))[:32],
            "created": job.get("created") if isinstance(job.get("created"), (int, float)) else None,
            "updated": job.get("updated") if isinstance(job.get("updated"), (int, float)) else None,
            "step_count": len(steps) if isinstance(steps, list) else 0,
            "completed_count": len(results) if isinstance(results, list) else 0,
            "approval_required": job.get("status") == "approval_required",
        })
    return result


def safe_queue(value):
    raw = value.get("counts", {}) if isinstance(value, dict) else {}
    allowed = ("queued", "running", "approval_required", "completed", "failed", "cancelled")
    counts = {key: max(0, min(int(raw.get(key, 0)), 100000)) if isinstance(raw, dict) and type(raw.get(key, 0)) is int else 0 for key in allowed}
    active = sum(counts[key] for key in ("queued", "running", "approval_required"))
    return {"counts": counts, "active": active,
            "max_active": max(1, min(int(value.get("max_active", 100)), 1000)) if type(value.get("max_active", 100)) is int else 100,
            "max_workers": max(1, min(int(value.get("max_workers", 2)), 4)) if type(value.get("max_workers", 2)) is int else 2}


def safe_events(value):
    rows = value.get("events", [])
    if not isinstance(rows, list):
        return {"events": [], "next": 0}
    result = []
    for event in rows[:100]:
        if not isinstance(event, dict):
            continue
        detail = event.get("detail")
        safe_detail = {}
        if isinstance(detail, dict):
            if isinstance(detail.get("op"), str) and len(detail["op"]) <= 24:
                safe_detail["op"] = detail["op"]
            if type(detail.get("index")) is int:
                safe_detail["index"] = detail["index"]
            if type(detail.get("steps")) is int:
                safe_detail["steps"] = detail["steps"]
        result.append({
            "time": event.get("time") if isinstance(event.get("time"), (int, float)) else None,
            "job_id": str(event.get("job_id", ""))[:64],
            "type": str(event.get("type", "event"))[:48],
            "detail": safe_detail,
        })
    next_value = value.get("next", 0)
    return {"events": result, "next": next_value if type(next_value) is int else 0}


def safe_workspace_list(value):
    if not isinstance(value, dict) or not isinstance(value.get("entries"), list):
        raise RuntimeError("Listado del espacio de trabajo no válido")
    entries = []
    for item in value["entries"][:300]:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        kind = item.get("type")
        if not isinstance(name, str) or not name or name in (".", "..") or "/" in name or "\\\\" in name:
            continue
        if kind not in ("file", "directory"):
            continue
        size = item.get("size")
        modified = item.get("modified")
        entries.append({
            "name": name[:255], "type": kind,
            "size": size if type(size) is int and 0 <= size <= 10**9 else None,
            "modified": modified if isinstance(modified, (int, float)) else None,
            "readable": item.get("readable") is True,
        })
    path = value.get("path", ".")
    if not isinstance(path, str) or len(path) > 1024:
        path = "."
    return {"path": path, "entries": entries}


def safe_workspace_file(value):
    if not isinstance(value, dict):
        raise RuntimeError("Archivo del espacio de trabajo no válido")
    path = value.get("path")
    content = value.get("content")
    digest = value.get("sha256")
    if not isinstance(path, str) or len(path) > 1024:
        raise RuntimeError("Ruta del archivo no válida")
    if not isinstance(content, str) or len(content.encode("utf-8")) > 262144:
        raise RuntimeError("Contenido del archivo supera el límite")
    if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise RuntimeError("Huella del archivo no válida")
    return {"path": path, "content": content, "size": len(content.encode("utf-8")), "sha256": digest}


def make_handler(dist: Path, bridge: BridgeClient, terminal: TerminalManager | None = None, projects: ProjectRegistry | None = None, diagnostics: DiagnosticStore | None = None, agents: AgentRegistry | None = None, local_token: str | None = None):
    root = dist.resolve()
    terminal = terminal or TerminalManager(Path(__file__).resolve().parent)
    diagnostics = diagnostics or DiagnosticStore(Path.home() / ".uma")
    agents = agents or AgentRegistry(Path.home() / ".uma")

    class Handler(SimpleHTTPRequestHandler):
        server_version = "UMA-Console/1"
        sys_version = ""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def log_message(self, fmt, *args):
            # Evitar registrar tokens, cabeceras o parámetros de consulta.
            sys.stderr.write("UMA console: " + (fmt % args).split("?", 1)[0] + "\n")

        def handle_error(self, request, client_address):
            error_type, error, trace = sys.exc_info()
            try:
                if error is not None:
                    diagnostics.report({
                        "source": "backend",
                        "kind": getattr(error_type, "__name__", "BackendError"),
                        "message": str(error),
                        "stack": "".join(traceback.format_exception(error_type, error, trace)),
                        "route": getattr(self, "path", ""),
                    })
            except Exception:
                pass
            super().handle_error(request, client_address)


        def _json(self, status, payload):
            if status >= 500 and isinstance(payload, dict) and "diagnostic_id" not in payload:
                try:
                    item = diagnostics.report({
                        "source": "backend", "kind": "HTTP" + str(status),
                        "message": str(payload.get("error", "Fallo interno de la consola local")),
                        "route": urllib.parse.urlsplit(getattr(self, "path", "/")).path,
                    })
                    payload["diagnostic_id"] = item["id"]
                except Exception:
                    pass
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(raw)

        def _local_request(self):
            host = self.headers.get("Host", "")
            try:
                host_parts = urllib.parse.urlsplit("//" + host)
                hostname = host_parts.hostname or ""
                host_port = host_parts.port
            except ValueError:
                self._json(403, {"error": "host no permitido"})
                return False
            if (not is_loopback_host(hostname) or host_parts.username or host_parts.password
                    or host_parts.path not in ("", "/") or host_parts.query or host_parts.fragment
                    or (host_port is not None and host_port != self.server.server_port)):
                self._json(403, {"error": "host no permitido"})
                return False
            origin = self.headers.get("Origin")
            if origin and not is_allowed_local_origin(
                    origin, hostname, host_port, self.server.server_port):
                self._json(403, {"error": "origen local no permitido"})
                return False
            if local_token is not None and urllib.parse.urlsplit(self.path).path.startswith("/api/"):
                supplied = self.headers.get("X-UMA-Local-Token", "")
                if not hmac.compare_digest(supplied, local_token):
                    self._json(403, {"error": "token local de la aplicación no válido"})
                    return False
            return True

        def translate_path(self, path):
            raw_path = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
            raw_parts = [part for part in raw_path.split("/") if part]
            if any(part in (".", "..") or part.startswith(".") or "\\" in part or "\0" in part
                   for part in raw_parts):
                return str(root / "__not_found__")
            candidate = root
            for part in raw_parts:
                candidate = candidate / part
                if candidate.is_symlink():
                    return str(root / "__not_found__")
            candidate = candidate.resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                return str(root / "__not_found__")
            if candidate.exists() and not (candidate.is_file() or candidate.is_dir()):
                return str(root / "__not_found__")
            return str(candidate)

        def list_directory(self, path):
            self.send_error(404, "Directory listing disabled")
            return None

        def do_GET(self):
            if not self._local_request():
                return
            parsed = urllib.parse.urlsplit(self.path)
            if parsed.path == "/api/packages/metadata":
                query = urllib.parse.parse_qs(parsed.query)
                manager_id = query.get("manager", [""])[0]
                package = query.get("package", [""])[0]
                detail_raw = query.get("detail", ["0"])[0]
                if (not isinstance(manager_id, str) or len(manager_id) > 32
                        or not isinstance(package, str) or len(package) > 160
                        or detail_raw not in ("0", "1")):
                    return self._json(400, {"error": "Parámetros de consulta de paquetes no válidos"})
                manager = next((item for item in detect_managers() if item.id == manager_id), None)
                if manager is None:
                    return self._json(400, {"error": "El gestor solicitado no está detectado en este host"})
                try:
                    result = query_package_metadata(manager_id, package, detail=detail_raw == "1")
                except PackageMetadataError as exc:
                    return self._json(400, {"error": str(exc)})
                return self._json(200, result)
            if parsed.path == "/api/telemetry":
                return self._json(200, collect_telemetry())
            if parsed.path == "/api/tools":
                inventory = collect_tool_inventory()
                inventory["manager_compatibility"] = assess_detected_managers(
                    detect_managers(), system=platform.system(), architecture=platform.machine(),
                    platform_id=inventory.get("platform", {}).get("platform_id"),
                )
                return self._json(200, inventory)
            if parsed.path == "/api/status":
                try:
                    value = bridge.get("/health")
                    return self._json(200, {
                        "connected": value.get("status") == "ready",
                        "name": "UMA Agent Bridge",
                        "version": str(value.get("version", ""))[:16],
                    })
                except RuntimeError as exc:
                    return self._json(503, {"connected": False, "error": str(exc)})
            if parsed.path == "/api/jobs":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    limit = max(1, min(int(query.get("limit", ["20"])[0]), 50))
                    value = bridge.get("/v1/jobs?limit=" + str(limit))
                    return self._json(200, {"jobs": safe_jobs(value)})
                except RuntimeError as exc:
                    return self._json(503, {"error": "Agent Bridge no disponible al consultar trabajos: " + str(exc)[:160]})
                except ValueError:
                    return self._json(400, {"error": "Límite de trabajos no válido"})
            if parsed.path == "/api/queue":
                try:
                    return self._json(200, safe_queue(bridge.get("/v1/queue")))
                except RuntimeError as exc:
                    return self._json(503, {"error": "No se pudo consultar la cola local: " + str(exc)[:160]})
            if parsed.path == "/api/diagnostics":
                query = urllib.parse.parse_qs(parsed.query)
                try:
                    limit = max(1, min(int(query.get("limit", ["30"])[0]), 100))
                except ValueError:
                    return self._json(400, {"error": "Límite de diagnósticos no válido"})
                try:
                    return self._json(200, diagnostics.list_reports(limit))
                except RuntimeError:
                    return self._json(503, {"error": "El registro local de diagnósticos requiere revisión; no se sobrescribió"})
            if parsed.path == "/api/agents":
                try:
                    connected = bridge.get("/health").get("status") == "ready"
                except RuntimeError:
                    connected = False
                return self._json(200, agents.list_agents(connected))
            if parsed.path == "/api/projects":
                if projects is None:
                    return self._json(503, {"error": "Registro de proyectos no disponible"})
                try:
                    return self._json(200, projects.refresh())
                except ProjectError:
                    return self._json(503, {"error": "El registro local de proyectos requiere revisión; no se modificó"})
            if parsed.path == "/api/workspace/list":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    relative = query.get("path", ["."])[0]
                    project_id = query.get("project_id", [None])[0]
                    if projects is None:
                        return self._json(503, {"error": "Registro de proyectos no disponible"})
                    projects.refresh()
                    return self._json(200, projects.workspace_list(project_id, relative))
                except ProjectError:
                    return self._json(400, {"error": "No se pudo listar esa carpeta"})
            if parsed.path == "/api/workspace/search":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    relative = query.get("path", ["."])[0]
                    project_id = query.get("project_id", [None])[0]
                    term = query.get("q", [""])[0]
                    if projects is None:
                        return self._json(503, {"error": "Registro de proyectos no disponible"})
                    projects.refresh()
                    return self._json(200, projects.workspace_search(project_id, term, relative))
                except ProjectError:
                    return self._json(400, {"error": "No se pudo completar la búsqueda; revisa el texto y los límites"})
            if parsed.path == "/api/workspace/read":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    relative = query.get("path", [""])[0]
                    project_id = query.get("project_id", [None])[0]
                    if projects is None:
                        return self._json(503, {"error": "Registro de proyectos no disponible"})
                    projects.refresh()
                    return self._json(200, projects.workspace_read(project_id, relative))
                except ProjectError:
                    return self._json(400, {"error": "No se pudo leer el archivo; revisa ruta y tamaño"})
            if parsed.path == "/api/workspace/history":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    relative = query.get("path", [""])[0]
                    project_id = query.get("project_id", [None])[0]
                    limit = int(query.get("limit", ["20"])[0])
                    if not relative or not 1 <= limit <= 50:
                        return self._json(400, {"error": "Ruta o límite de historial no válido"})
                    if projects is None:
                        return self._json(503, {"error": "Registro de proyectos no disponible"})
                    projects.refresh()
                    project = projects.get(project_id)
                    health = bridge.get("/health")
                    project_fingerprint = __import__("hashlib").sha256(
                        str(Path(project["path"]).expanduser().resolve()).encode("utf-8")
                    ).hexdigest()
                    if health.get("project_fingerprint") != project_fingerprint:
                        return self._json(409, {"error": "Agent Bridge está vinculado a otro proyecto"})
                    value = bridge.get("/v1/workspace/history?" + urllib.parse.urlencode(
                        {"path": relative, "limit": limit}))
                    return self._json(200, value)
                except (ProjectError, RuntimeError, ValueError):
                    return self._json(400, {"error": "No se pudo consultar el historial de este archivo"})
            if parsed.path == "/api/workspace/retention/preview":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    project_id = query.get("project_id", [None])[0]
                    keep_latest = int(query.get("keep_latest_per_path", ["5"])[0])
                    older_than = int(query.get("older_than_days", ["30"])[0])
                    if not 1 <= keep_latest <= 100 or not 1 <= older_than <= 3650:
                        return self._json(400, {"error": "Política de retención no válida"})
                    if projects is None:
                        return self._json(503, {"error": "Registro de proyectos no disponible"})
                    projects.refresh()
                    project = projects.get(project_id)
                    health = bridge.get("/health")
                    project_fingerprint = __import__("hashlib").sha256(
                        str(Path(project["path"]).expanduser().resolve()).encode("utf-8")
                    ).hexdigest()
                    if health.get("project_fingerprint") != project_fingerprint:
                        return self._json(409, {"error": "Agent Bridge está vinculado a otro proyecto"})
                    value = bridge.get("/v1/workspace/retention/preview?" + urllib.parse.urlencode(
                        {"keep_latest_per_path": keep_latest, "older_than_days": older_than}))
                    return self._json(200, value)
                except (ProjectError, RuntimeError, ValueError):
                    return self._json(400, {"error": "No se pudo calcular la vista previa de retención"})
            if parsed.path == "/api/workspace/recovery":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    project_id = query.get("project_id", [None])[0]
                    limit = int(query.get("limit", ["50"])[0])
                    offset = int(query.get("offset", ["0"])[0])
                    if not 1 <= limit <= 100 or not 0 <= offset <= 10000:
                        return self._json(400, {"error": "Paginación de recuperación no válida"})
                    if projects is None:
                        return self._json(503, {"error": "Registro de proyectos no disponible"})
                    projects.refresh()
                    project = projects.get(project_id)
                    health = bridge.get("/health")
                    project_fingerprint = __import__("hashlib").sha256(
                        str(Path(project["path"]).expanduser().resolve()).encode("utf-8")
                    ).hexdigest()
                    if health.get("project_fingerprint") != project_fingerprint:
                        return self._json(409, {"error": "Agent Bridge está vinculado a otro proyecto"})
                    value = bridge.get("/v1/workspace/recovery?" + urllib.parse.urlencode(
                        {"limit": limit, "offset": offset}))
                    return self._json(200, value)
                except (ProjectError, RuntimeError, ValueError):
                    return self._json(400, {"error": "No se pudo consultar el catálogo de recuperación"})
            if parsed.path.startswith("/api/git/"):
                if projects is None:
                    return self._json(503, {"error": "Registro de proyectos no disponible"})
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    project_id = query.get("project_id", [None])[0]
                    projects.refresh()
                    project = projects.get(project_id)
                    git = GitWorkspace(project["path"])
                    if parsed.path == "/api/git/status":
                        return self._json(200, git.status())
                    if parsed.path == "/api/git/branches":
                        return self._json(200, git.branches())
                    if parsed.path == "/api/git/history":
                        return self._json(200, {"commits": git.history()})
                    if parsed.path == "/api/git/diff":
                        relative = query.get("path", [""])[0]
                        return self._json(200, git.diff(relative))
                    return self._json(404, {"error": "ruta Git no encontrada"})
                except (GitError, ProjectError):
                    return self._json(400, {"error": "No se pudo consultar Git para este proyecto"})
            if parsed.path == "/api/terminal/sessions":
                return self._json(200, terminal.list_sessions())
            if parsed.path == "/api/terminal/read":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    sid = query.get("id", [""])[0]
                    after = int(query.get("after", ["0"])[0])
                    return self._json(200, terminal.read(sid, after))
                except (TerminalError, ValueError):
                    return self._json(400, {"error": "No se pudo leer la sesión"})
            if parsed.path == "/api/events":
                try:
                    query = urllib.parse.parse_qs(parsed.query)
                    after = max(0, int(query.get("after", ["0"])[0]))
                    limit = max(1, min(int(query.get("limit", ["30"])[0]), 100))
                    value = bridge.get("/v1/events?after=%d&limit=%d" % (after, limit))
                    return self._json(200, safe_events(value))
                except RuntimeError as exc:
                    return self._json(503, {"error": "Agent Bridge no disponible al consultar actividad: " + str(exc)[:160]})
                except ValueError:
                    return self._json(400, {"error": "Parámetros de actividad no válidos"})
            if parsed.path.startswith("/api/"):
                return self._json(404, {"error": "ruta API no encontrada"})
            if parsed.path.startswith("/.") or "/../" in parsed.path or parsed.path.endswith("/.."):
                return self._json(404, {"error": "recurso no encontrado"})
            return super().do_GET()

        def do_HEAD(self):
            if not self._local_request():
                return
            if self.path.startswith("/api/"):
                self._json(405, {"error": "consola de solo lectura; método no permitido"})
                return
            return super().do_HEAD()

        def do_POST(self):
            if not self._local_request():
                return
            if self.command != "POST":
                return self._json(405, {"error": "consola de solo lectura; método no permitido"})
            parsed = urllib.parse.urlsplit(self.path)
            cancel_match = re.fullmatch(r"/api/jobs/([a-f0-9]{24})/cancel", parsed.path)
            if (parsed.path.startswith("/api/terminal/") or parsed.path == "/api/projects/active"
                    or parsed.path in ("/api/diagnostics/report", "/api/packages/plan", "/api/packages/resolve", "/api/packages/audit") or parsed.path in ("/api/workspace/write", "/api/workspace/create", "/api/workspace/restore")
                    or cancel_match):
                origin = self.headers.get("Origin", "")
                host = self.headers.get("Host", "")
                try:
                    h = urllib.parse.urlsplit("//" + host)
                    same = is_allowed_local_origin(
                        origin, h.hostname or "", h.port, self.server.server_port)
                except ValueError:
                    same = False
                if not same:
                    return self._json(403, {"error": "origen local requerido"})
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    max_body = 300000 if parsed.path == "/api/workspace/create" else (1600000 if parsed.path == "/api/workspace/write" else 20000)
                    if size <= 0 or size > max_body:
                        raise ValueError("cuerpo no válido")
                    data = json.loads(self.rfile.read(size).decode("utf-8"))
                    if not isinstance(data, dict):
                        raise ValueError("cuerpo no válido")
                    if parsed.path == "/api/packages/plan":
                        manager_id = data.get("manager")
                        action = data.get("action")
                        package = data.get("package")
                        if (not isinstance(manager_id, str) or len(manager_id) > 32
                                or not isinstance(action, str) or len(action) > 16
                                or not isinstance(package, str) or len(package) > 160):
                            return self._json(400, {"error": "Datos del plan de paquetes no válidos"})
                        managers = detect_managers()
                        manager = next((item for item in managers if item.id == manager_id), None)
                        if manager is None:
                            return self._json(400, {"error": "El gestor solicitado no está detectado en este host"})
                        platform_id = ("android-termux" if "com.termux" in os.environ.get("PREFIX", "")
                                       or os.environ.get("TERMUX_VERSION") else "native")
                        try:
                            plan = plan_package_operation(
                                manager, action, package, system=platform.system(),
                                architecture=platform.machine(), platform_id=platform_id,
                            )
                        except PackageError as exc:
                            return self._json(400, {"error": str(exc)})
                        return self._json(200, plan)
                    if parsed.path == "/api/packages/resolve":
                        manager_id = data.get("manager")
                        package = data.get("package")
                        if (not isinstance(manager_id, str) or len(manager_id) > 32
                                or not isinstance(package, str) or len(package) > 160):
                            return self._json(400, {"error": "Datos del resolvedor de paquetes no válidos"})
                        manager = next((item for item in detect_managers() if item.id == manager_id), None)
                        if manager is None:
                            return self._json(400, {"error": "El gestor solicitado no está detectado en este host"})
                        try:
                            result = resolve_package_dependencies(manager_id, package)
                        except PackageResolutionError as exc:
                            return self._json(400, {"error": str(exc)})
                        return self._json(200, result)
                    if parsed.path == "/api/packages/audit":
                        manager_id = data.get("manager")
                        package = data.get("package")
                        if (not isinstance(manager_id, str) or len(manager_id) > 32
                                or not isinstance(package, str) or len(package) > 160):
                            return self._json(400, {"error": "Datos de auditoría de paquetes no válidos"})
                        manager = next((item for item in detect_managers() if item.id == manager_id), None)
                        if manager is None:
                            return self._json(400, {"error": "El gestor solicitado no está detectado en este host"})
                        try:
                            result = audit_package_dependencies(manager_id, package)
                        except PackageAuditError as exc:
                            return self._json(400, {"error": str(exc)})
                        return self._json(200, result)
                    if parsed.path == "/api/projects/active":
                        if projects is None:
                            return self._json(503, {"error": "Registro de proyectos no disponible"})
                        projects.refresh()
                        return self._json(200, projects.activate(data.get("project_id")))
                    if parsed.path == "/api/workspace/write":
                        if projects is None:
                            return self._json(503, {"error": "Registro de proyectos no disponible"})
                        project_id = data.get("project_id")
                        relative = data.get("path")
                        content = data.get("text")
                        expected = data.get("expected_sha256")
                        if (not isinstance(project_id, str) or not isinstance(relative, str)
                                or not isinstance(content, str) or not isinstance(expected, str)
                                or len(expected) != 64
                                or any(ch not in "0123456789abcdef" for ch in expected)):
                            return self._json(400, {"error": "Datos de edición no válidos"})
                        if len(content.encode("utf-8")) > 262144:
                            return self._json(413, {"error": "El archivo supera el límite de 256 KiB"})
                        try:
                            projects.refresh()
                            project = projects.get(project_id)
                            current = projects.workspace_read(project_id, relative)
                        except ProjectError:
                            return self._json(400, {"error": "No se pudo verificar el archivo del proyecto"})
                        if current.get("sha256") != expected:
                            return self._json(409, {"error": "El archivo cambió desde que lo abriste. Vuelve a cargarlo antes de editar."})
                        try:
                            health = bridge.get("/health")
                        except RuntimeError:
                            return self._json(503, {"error": "Agent Bridge no disponible; no se creó ninguna escritura"})
                        project_fingerprint = __import__("hashlib").sha256(
                            str(Path(project["path"]).expanduser().resolve()).encode("utf-8")
                        ).hexdigest()
                        if health.get("project_fingerprint") != project_fingerprint:
                            return self._json(409, {"error": "Agent Bridge está vinculado a otro proyecto. Inícialo con la raíz correcta."})
                        try:
                            submitted = bridge.post("/v1/jobs", {
                                "title": "Guardar archivo " + relative[:120],
                                "steps": [{
                                    "op": "write", "path": relative, "text": content,
                                    "expected_sha256": expected
                                }]
                            })
                        except RuntimeError:
                            return self._json(503, {"error": "No se pudo crear la solicitud de guardado"})
                        job = submitted.get("job", {})
                        job_id = job.get("id")
                        if (not isinstance(job_id, str) or len(job_id) != 24
                                or job.get("status") not in ("queued", "approval_required")):
                            return self._json(502, {"error": "El motor no confirmó la solicitud de escritura; revisa la cola local"})
                        return self._json(202, {
                            "job_id": job_id, "status": str(job.get("status")),
                            "approval_required": True,
                            "message": "Solicitud creada. Debes aprobar la escritura desde Termux."
                        })
                    if parsed.path == "/api/workspace/restore":
                        if projects is None:
                            return self._json(503, {"error": "Registro de proyectos no disponible"})
                        project_id = data.get("project_id")
                        relative = data.get("path")
                        backup_id = data.get("backup_id")
                        expected = data.get("expected_sha256", "")
                        if (not isinstance(project_id, str) or not isinstance(relative, str)
                                or not relative or len(relative) > 1024 or "\x00" in relative
                                or "\\" in relative or Path(relative).is_absolute()
                                or any(part in ("", ".", "..") for part in relative.split("/"))
                                or not isinstance(backup_id, str) or len(backup_id) > 300
                                or not re.fullmatch(r"[0-9]+-[0-9a-f]{16}-.{1,255}", backup_id)
                                or not isinstance(expected, str)
                                or (expected and not re.fullmatch(r"[0-9a-f]{64}", expected))):
                            return self._json(400, {"error": "Datos de restauración no válidos"})
                        try:
                            projects.refresh()
                            project = projects.get(project_id)
                            root = Path(project["path"]).expanduser().resolve()
                            target = root.joinpath(*relative.split("/"))
                            cursor = root
                            for part in relative.split("/"):
                                cursor = cursor / part
                                if cursor.is_symlink():
                                    return self._json(400, {"error": "No se permiten enlaces simbólicos"})
                            if not target.parent.is_dir():
                                return self._json(400, {"error": "La carpeta de destino ya no existe"})
                            if target.exists():
                                if target.is_symlink() or not target.is_file():
                                    return self._json(400, {"error": "El destino no es un archivo regular"})
                                current = projects.workspace_read(project_id, relative)
                                if not expected or current.get("sha256") != expected:
                                    return self._json(409, {"error": "El archivo cambió. Vuelve a cargarlo antes de restaurar."})
                            elif expected:
                                return self._json(409, {"error": "El archivo ya no existe. Actualiza el editor antes de restaurar."})
                        except ProjectError:
                            return self._json(400, {"error": "No se pudo verificar el proyecto o la ruta"})
                        try:
                            health = bridge.get("/health")
                        except RuntimeError:
                            return self._json(503, {"error": "Agent Bridge no disponible; no se creó ninguna solicitud"})
                        project_fingerprint = __import__("hashlib").sha256(
                            str(root).encode("utf-8")
                        ).hexdigest()
                        if health.get("project_fingerprint") != project_fingerprint:
                            return self._json(409, {"error": "Agent Bridge está vinculado a otro proyecto"})
                        try:
                            submitted = bridge.post("/v1/jobs", {
                                "title": "Restaurar versión de " + relative[:120],
                                "steps": [{
                                    "op": "restore", "path": relative, "backup_id": backup_id,
                                    "expected_sha256": expected
                                }]
                            })
                        except RuntimeError:
                            return self._json(503, {"error": "No se pudo crear la solicitud de restauración"})
                        job = submitted.get("job", {})
                        job_id = job.get("id")
                        if (not isinstance(job_id, str) or len(job_id) != 24
                                or job.get("status") not in ("queued", "approval_required")):
                            return self._json(502, {"error": "El motor no confirmó la solicitud; revisa la cola local"})
                        return self._json(202, {
                            "job_id": job_id, "status": str(job.get("status")),
                            "approval_required": True, "path": relative,
                            "message": "Restauración solicitada. Debes aprobar el trabajo desde Termux."
                        })
                    if parsed.path == "/api/workspace/create":
                        if projects is None:
                            return self._json(503, {"error": "Registro de proyectos no disponible"})
                        project_id = data.get("project_id")
                        parent = data.get("parent", ".")
                        name = data.get("name")
                        kind = data.get("kind")
                        content = data.get("text", "")
                        if (not isinstance(project_id, str) or not isinstance(parent, str)
                                or not isinstance(name, str) or not isinstance(kind, str)
                                or kind not in ("file", "directory") or not name
                                or name != name.strip() or len(name) > 255
                                or name in (".", "..") or name.startswith(".")
                                or "/" in name or "\\" in name or "\0" in name
                                or any(ord(ch) < 32 for ch in name)):
                            return self._json(400, {"error": "Nombre o tipo de elemento no válido"})
                        lowered = name.lower()
                        if lowered.endswith((".pem", ".key", ".p12", ".pfx")) or lowered in ("credentials", "id_rsa", "id_ed25519"):
                            return self._json(400, {"error": "No se permite crear nombres de archivos protegidos"})
                        if kind == "file":
                            if not isinstance(content, str) or len(content.encode("utf-8")) > 262144:
                                return self._json(413, {"error": "El archivo supera el límite de 256 KiB"})
                        elif content not in ("", None):
                            return self._json(400, {"error": "Una carpeta no admite contenido"})
                        try:
                            projects.refresh()
                            project = projects.get(project_id)
                            listing = projects.workspace_list(project_id, parent)
                        except ProjectError:
                            return self._json(400, {"error": "La carpeta de destino no es válida"})
                        if any(item.get("name") == name for item in listing.get("entries", [])):
                            return self._json(409, {"error": "Ya existe un elemento con ese nombre"})
                        relative = str(Path(parent) / name) if parent not in ("", ".") else name
                        try:
                            health = bridge.get("/health")
                        except RuntimeError:
                            return self._json(503, {"error": "Agent Bridge no disponible; no se creó ninguna solicitud"})
                        project_fingerprint = __import__("hashlib").sha256(
                            str(Path(project["path"]).expanduser().resolve()).encode("utf-8")
                        ).hexdigest()
                        if health.get("project_fingerprint") != project_fingerprint:
                            return self._json(409, {"error": "Agent Bridge está vinculado a otro proyecto. Inícialo con la raíz correcta."})
                        step = ({"op": "write", "path": relative, "text": content, "expected_sha256": ""}
                                if kind == "file" else {"op": "mkdir", "path": relative})
                        try:
                            submitted = bridge.post("/v1/jobs", {
                                "title": ("Crear archivo " if kind == "file" else "Crear carpeta ") + relative[:120],
                                "steps": [step]
                            })
                        except RuntimeError:
                            return self._json(503, {"error": "No se pudo crear la solicitud de creación"})
                        job = submitted.get("job", {})
                        job_id = job.get("id")
                        if (not isinstance(job_id, str) or len(job_id) != 24
                                or job.get("status") not in ("queued", "approval_required")):
                            return self._json(502, {"error": "El motor no confirmó la solicitud; revisa la cola local"})
                        return self._json(202, {
                            "job_id": job_id, "status": str(job.get("status")),
                            "approval_required": True, "kind": kind, "path": relative,
                            "message": "Solicitud creada. Debes aprobar la operación desde Termux."
                        })
                    if parsed.path == "/api/diagnostics/report":
                        try:
                            item = diagnostics.report(data)
                        except RuntimeError:
                            return self._json(503, {"error": "El registro local de diagnósticos requiere revisión; no se sobrescribió"})
                        return self._json(201, {"id": item["id"], "time": item["time"], "source": item["source"],
                                                "kind": item["kind"], "message": item["message"], "route": item["route"]})
                    if cancel_match:
                        try:
                            result = bridge.post("/v1/jobs/" + cancel_match.group(1) + "/cancel", {})
                        except RuntimeError:
                            return self._json(503, {"error": "No se pudo cancelar el trabajo en el Agent Bridge"})
                        job = result.get("job", {})
                        return self._json(200, {"job_id": cancel_match.group(1), "status": str(job.get("status", "unknown"))[:32]})
                    if parsed.path == "/api/terminal/sessions":
                        if projects is not None:
                            projects.refresh()
                        return self._json(201, terminal.create(data.get("rows", 28), data.get("cols", 100), data.get("title"), data.get("project_id")))
                    if parsed.path == "/api/terminal/input":
                        return self._json(200, terminal.write(data.get("id"), data.get("data")))
                    if parsed.path == "/api/terminal/resize":
                        return self._json(200, terminal.resize(data.get("id"), data.get("rows", 28), data.get("cols", 100)))
                    if parsed.path == "/api/terminal/stop":
                        return self._json(200, terminal.stop(data.get("id")))
                    if parsed.path == "/api/terminal/rename":
                        return self._json(200, terminal.rename(data.get("id"), data.get("title")))
                    if parsed.path == "/api/terminal/close":
                        return self._json(200, terminal.close(data.get("id")))
                    if parsed.path == "/api/terminal/delete":
                        return self._json(200, terminal.delete(data.get("id")))
                    return self._json(404, {"error": "ruta terminal no encontrada"})
                except (TerminalError, ProjectError, ValueError, TypeError, UnicodeError):
                    return self._json(400, {"error": "Operación de terminal no válida"})
            self._json(405, {"error": "consola de solo lectura; usa el CLI local para aprobar"})

        def do_PUT(self):
            return self.do_POST()

        def do_DELETE(self):
            return self.do_POST()

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
            super().end_headers()

    return Handler


def main():
    parser = argparse.ArgumentParser(description="UMA local operator console")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4174)
    parser.add_argument("--dist", default=str(Path(__file__).parent / "web" / "console"))
    parser.add_argument("--state", default=os.environ.get("UMA_STATE", str(Path.home() / ".uma")))
    parser.add_argument("--agent-url", default=os.environ.get("UMA_AGENT_URL", "http://127.0.0.1:8766"))
    args = parser.parse_args()
    if not is_loopback_host(args.host):
        parser.error("Por seguridad, la consola solo puede escuchar en loopback (127.0.0.1 o ::1)")
    if not 1 <= args.port <= 65535:
        parser.error("Puerto no válido")
    dist = Path(args.dist).expanduser()
    if not (dist / "index.html").is_file():
        parser.error("No existe web/console/index.html; sincroniza los recursos de la consola UMA")
    try:
        bridge = BridgeClient(args.agent_url, Path(args.state).expanduser() / "agent.token")
    except ValueError as exc:
        parser.error(str(exc))
    projects = ProjectRegistry(Path(args.state).expanduser())
    diagnostics = DiagnosticStore(Path(args.state).expanduser())
    agents = AgentRegistry(Path(args.state).expanduser())
    terminal = TerminalManager(Path(__file__).resolve().parent, state_dir=Path(args.state).expanduser() / "terminal", project_registry=projects)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(dist, bridge, terminal, projects, diagnostics, agents))
    server.daemon_threads = True
    print("UMA Console local: http://%s:%d" % (args.host, args.port), flush=True)
    print("Modo: solo lectura; aprobaciones únicamente con agentctl.py en Termux.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        terminal.close_all()


if __name__ == "__main__":
    main()
