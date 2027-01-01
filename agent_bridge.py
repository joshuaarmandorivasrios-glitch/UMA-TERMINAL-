"""Puente HTTP local del agente UMA v4. Solo biblioteca estándar.

Por defecto escucha en loopback. No expongas este puerto a Internet directamente.
Para acceso remoto usa un proxy HTTPS autenticado y restringe su origen/IP.
"""
import argparse
import json
import os
import secrets
import stat
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from agent_runtime import AgentRuntime, AgentError
from uma_scheduler import LocalScheduler, SchedulerError
from uma_audit import AuditError
from uma_platform import capabilities_dict


def _credential_parent(path, create=False):
    path = Path(os.path.abspath(os.fspath(Path(path).expanduser())))
    if path.name in ("", ".", "..") or "/" in path.name or "\0" in path.name:
        raise ValueError("Nombre de credencial no válido")
    if not create and not path.parent.exists():
        raise FileNotFoundError(str(path.parent))
    try:
        fd = AgentRuntime._open_absolute_directory(path.parent, create=create)
    except (AgentError, OSError):
        raise ValueError("La carpeta de credenciales no es segura") from None
    return path, fd


def read_private_token(path):
    """Lee una credencial regular mediante descriptor de carpeta y O_NOFOLLOW."""
    if not hasattr(os, "O_NOFOLLOW"):
        raise ValueError("El sistema no permite abrir credenciales sin seguir enlaces")
    path, parent_fd = _credential_parent(path)
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        try:
            fd = os.open(path.name, flags, dir_fd=parent_fd)
        except FileNotFoundError:
            raise
        except OSError:
            raise ValueError("No se pudo abrir la credencial de forma segura") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
                raise ValueError("La credencial no es un archivo regular o supera el límite")
            if os.name == "posix" and info.st_mode & 0o077:
                raise ValueError("La credencial debe tener permisos privados 0600")
            raw = os.read(fd, 4097)
            if len(raw) > 4096:
                raise ValueError("La credencial supera el límite permitido")
            try:
                value = raw.decode("utf-8").strip()
            except UnicodeError:
                raise ValueError("La credencial no contiene UTF-8 válido") from None
            if len(value) < 24:
                raise ValueError("La credencial local no es válida")
            return value
        finally:
            os.close(fd)
    finally:
        os.close(parent_fd)


def write_private_token(path, value):
    """Escribe una credencial atómicamente dentro de un directorio abierto sin symlinks."""
    if not hasattr(os, "O_NOFOLLOW") or os.rename not in getattr(os, "supports_dir_fd", set()):
        raise ValueError("El sistema no permite guardar credenciales de forma segura")
    raw = (value.strip() + "\n").encode("utf-8")
    if len(value.strip()) < 24 or len(raw) > 4096:
        raise ValueError("La credencial no cumple el tamaño permitido")
    path, parent_fd = _credential_parent(path, create=True)
    temp_name = "." + path.name + "-" + secrets.token_hex(12) + ".tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = None
    try:
        try:
            existing = os.stat(path.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and not stat.S_ISREG(existing.st_mode):
            raise ValueError("La ruta de credencial existente no es un archivo regular")
        fd = os.open(temp_name, flags, 0o600, dir_fd=parent_fd)
        view = memoryview(raw)
        while view:
            count = os.write(fd, view)
            if count <= 0:
                raise OSError("No se pudo escribir la credencial completa")
            view = view[count:]
        os.fsync(fd)
        os.close(fd)
        fd = None
        os.replace(temp_name, path.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
        os.fsync(parent_fd)
    except (AgentError, ValueError):
        raise
    except OSError:
        raise ValueError("No se pudo guardar la credencial de forma segura") from None
    finally:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(temp_name, dir_fd=parent_fd)
        except OSError:
            pass
        os.close(parent_fd)


def validate_credential_paths(project, agent_token_file, approval_token_file):
    root = Path(project).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("La raíz del proyecto no es un directorio")
    agent_path = Path(os.path.abspath(os.fspath(Path(agent_token_file).expanduser())))
    approval_path = Path(os.path.abspath(os.fspath(Path(approval_token_file).expanduser())))
    if agent_path == approval_path:
        raise ValueError("El token del agente y el de aprobación humana deben ser archivos distintos")
    for candidate in (agent_path, approval_path):
        try:
            candidate.relative_to(root)
        except ValueError:
            continue
        raise ValueError("Las credenciales deben permanecer fuera de la carpeta del proyecto")
    return root, agent_path, approval_path


def validate_bind_host(host):
    if host != "127.0.0.1":
        raise ValueError("Por seguridad, Agent Bridge solo puede escuchar en 127.0.0.1")
    return host


def make_handler(runtime, approval_hash, scheduler=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "UMA-Agent/4"

        def log_message(self, fmt, *args):
            # No registrar cabeceras de autenticación ni cuerpos.
            sys.stderr.write("UMA bridge: " + (fmt % args) + "\n")

        def reply(self, status, data):
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(raw)

        def authorized(self):
            value = self.headers.get("Authorization", "")
            scheme, _, token = value.partition(" ")
            return scheme.lower() == "bearer" and runtime.authenticate(token)

        def human_approved(self):
            supplied = self.headers.get("X-UMA-Approval", "")
            import hashlib
            candidate = hashlib.sha256(supplied.encode()).digest()
            return bool(supplied) and secrets.compare_digest(candidate, approval_hash)

        def body(self):
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise AgentError("Content-Length inválido")
            if size <= 0 or size > 2_000_000:
                raise AgentError("Cuerpo vacío o supera 2 MB")
            try:
                value = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError):
                raise AgentError("JSON inválido")
            if not isinstance(value, dict):
                raise AgentError("Se esperaba un objeto JSON")
            return value

        def do_GET(self):
            if not self.authorized():
                return self.reply(401, {"error": "no autorizado"})
            path = urlparse(self.path)
            try:
                if path.path == "/v1/capabilities":
                    return self.reply(200, capabilities_dict())
                if path.path == "/health":
                    project_fingerprint = __import__("hashlib").sha256(
                        str(runtime.root).encode("utf-8")
                    ).hexdigest()
                    return self.reply(200, {"name": "UMA Agent Bridge", "version": "4",
                                            "status": "ready",
                                            "project_fingerprint": project_fingerprint})
                if path.path == "/v1/workspace/list":
                    q = parse_qs(path.query)
                    relative = q.get("path", ["."])[0]
                    return self.reply(200, runtime.workspace_list(relative))
                if path.path == "/v1/workspace/read":
                    q = parse_qs(path.query)
                    relative = q.get("path", [""])[0]
                    if not relative:
                        raise AgentError("Falta la ruta del archivo")
                    return self.reply(200, runtime.workspace_read(relative))
                if path.path == "/v1/workspace/history":
                    q = parse_qs(path.query)
                    relative = q.get("path", [""])[0]
                    if not relative:
                        raise AgentError("Falta la ruta del archivo")
                    limit = int(q.get("limit", ["20"])[0])
                    return self.reply(200, runtime.workspace_backup_history(relative, limit))
                if path.path == "/v1/workspace/recovery":
                    q = parse_qs(path.query)
                    limit = int(q.get("limit", ["50"])[0])
                    offset = int(q.get("offset", ["0"])[0])
                    return self.reply(200, runtime.workspace_recovery_catalog(limit, offset))
                if path.path == "/v1/workspace/retention/preview":
                    q = parse_qs(path.query)
                    keep_latest = int(q.get("keep_latest_per_path", ["5"])[0])
                    older_than = int(q.get("older_than_days", ["30"])[0])
                    return self.reply(200, runtime.workspace_retention_preview(
                        keep_latest, older_than))
                if path.path == "/v1/schedules":
                    if scheduler is None:
                        return self.reply(503, {"error": "scheduler no disponible"})
                    return self.reply(200, {"schedules": scheduler.list()})
                if path.path == "/v1/jobs":
                    q = parse_qs(path.query)
                    limit = int(q.get("limit", ["50"])[0])
                    return self.reply(200, {"jobs": runtime.list_jobs(limit)})
                if path.path == "/v1/queue":
                    return self.reply(200, runtime.queue_stats())
                if path.path == "/v1/safety":
                    return self.reply(200, {"kill_switch": runtime.kill_switch_active()})
                if path.path == "/v1/audit/verify":
                    try:
                        return self.reply(200, runtime.audit.verify())
                    except AuditError:
                        return self.reply(503, {"error": "auditoría no íntegra o no disponible"})
                if path.path == "/v1/events":
                    q = parse_qs(path.query)
                    after = int(q.get("after", ["0"])[0])
                    limit = int(q.get("limit", ["100"])[0])
                    return self.reply(200, runtime.events(after, limit))
                if path.path.startswith("/v1/jobs/"):
                    job_id = path.path.rsplit("/", 1)[-1]
                    job = runtime.get(job_id)
                    pending = runtime.pending_approval(job_id)
                    return self.reply(200, {"job": job, "pending_approval": pending})
                return self.reply(404, {"error": "ruta no encontrada"})
            except OSError:
                return self.reply(503, {"error": "almacenamiento local no disponible"})
            except (AgentError, ValueError) as exc:
                return self.reply(400, {"error": str(exc)})

        def do_POST(self):
            if not self.authorized():
                return self.reply(401, {"error": "no autorizado"})
            try:
                data = self.body()
                if self.path == "/v1/safety/kill":
                    if not self.human_approved():
                        return self.reply(403, {"error": "activar kill switch requiere aprobación humana local"})
                    return self.reply(200, runtime.engage_kill_switch())
                if self.path == "/v1/safety/release":
                    if not self.human_approved():
                        return self.reply(403, {"error": "liberar kill switch requiere aprobación humana local"})
                    return self.reply(200, runtime.release_kill_switch())
                if self.path == "/v1/schedules":
                    if scheduler is None:
                        return self.reply(503, {"error": "scheduler no disponible"})
                    if not self.human_approved():
                        return self.reply(403, {"error": "crear automatizaciones requiere aprobación humana local"})
                    item = scheduler.add(data.get("title"), data.get("interval_seconds"), data.get("steps"))
                    return self.reply(201, {"schedule": item})
                if self.path.startswith("/v1/schedules/"):
                    if scheduler is None:
                        return self.reply(503, {"error": "scheduler no disponible"})
                    if not self.human_approved():
                        return self.reply(403, {"error": "administrar automatizaciones requiere aprobación humana local"})
                    parts = self.path.strip("/").split("/")
                    if len(parts) != 4:
                        return self.reply(404, {"error": "ruta no encontrada"})
                    schedule_id, action = parts[2], parts[3]
                    if action == "enable":
                        return self.reply(200, {"schedule": scheduler.set_enabled(schedule_id, True)})
                    if action == "disable":
                        return self.reply(200, {"schedule": scheduler.set_enabled(schedule_id, False)})
                    if action == "remove":
                        return self.reply(200, scheduler.remove(schedule_id))
                    return self.reply(404, {"error": "ruta no encontrada"})
                if self.path == "/v1/jobs":
                    job = runtime.submit(data.get("title"), data.get("steps"))
                    pending = runtime.pending_approval(job["id"])
                    return self.reply(202 if pending else 200, {"job": job, "pending_approval": pending})
                if self.path.startswith("/v1/jobs/") and self.path.endswith("/cancel"):
                    parts = self.path.strip("/").split("/")
                    if len(parts) != 4:
                        return self.reply(404, {"error": "ruta no encontrada"})
                    job = runtime.cancel(parts[2])
                    return self.reply(200, {"job": job})
                if self.path.startswith("/v1/jobs/") and self.path.endswith("/resume"):
                    if not self.human_approved():
                        return self.reply(403, {"error": "reanudar un trabajo requiere aprobación humana local"})
                    parts = self.path.strip("/").split("/")
                    if len(parts) != 4:
                        return self.reply(404, {"error": "ruta no encontrada"})
                    job = runtime.resume(parts[2])
                    return self.reply(202, {"job": job})
                if self.path.startswith("/v1/jobs/") and self.path.endswith("/approve"):
                    if not self.human_approved():
                        return self.reply(403, {"error": "se requiere aprobación humana local"})
                    parts = self.path.strip("/").split("/")
                    if len(parts) != 4:
                        return self.reply(404, {"error": "ruta no encontrada"})
                    job = runtime.approve(parts[2], data.get("step_index"), data.get("fingerprint"))
                    pending = runtime.pending_approval(parts[2])
                    return self.reply(200, {"job": job, "pending_approval": pending})
                return self.reply(404, {"error": "ruta no encontrada"})
            except OSError:
                return self.reply(503, {"error": "almacenamiento local no disponible"})
            except (AgentError, SchedulerError, AuditError, ValueError, TypeError) as exc:
                return self.reply(400, {"error": str(exc)})

        def do_OPTIONS(self):
            # Sin CORS: el puente está pensado para clientes nativos o proxy controlado.
            return self.reply(405, {"error": "CORS no habilitado"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="UMA Agent Bridge v4")
    parser.add_argument("project", help="carpeta raíz del proyecto")
    parser.add_argument("--state", default=os.environ.get("UMA_STATE", str(Path.home() / ".uma")))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--token-file", default=os.environ.get("UMA_AGENT_TOKEN_FILE", ""))
    parser.add_argument("--approval-token-file", default=os.environ.get("UMA_APPROVAL_TOKEN_FILE", ""))
    args = parser.parse_args()
    try:
        args.host = validate_bind_host(args.host)
    except ValueError as exc:
        parser.error(str(exc))

    if not 1 <= args.port <= 65535:
        parser.error("Puerto Agent Bridge no válido")

    state_dir = Path(os.path.abspath(os.fspath(Path(args.state).expanduser())))
    configured_agent_token = os.environ.get("UMA_AGENT_TOKEN", "").strip()
    token_file = Path(args.token_file).expanduser() if args.token_file else state_dir / "agent.token"
    approval_file = Path(args.approval_token_file).expanduser() if args.approval_token_file else state_dir / "agent-approval.token"
    try:
        project_root, token_file, approval_file = validate_credential_paths(args.project, token_file, approval_file)
        state_resolved = state_dir
        if (state_resolved == project_root or project_root in state_resolved.parents
                or state_resolved in project_root.parents):
            raise ValueError("El estado de UMA debe ser una carpeta privada separada del proyecto")
        state_fd = AgentRuntime._open_absolute_directory(state_resolved, create=True)
        try:
            state_info = os.fstat(state_fd)
            if not stat.S_ISDIR(state_info.st_mode):
                raise ValueError("El estado de UMA no es un directorio")
            os.fchmod(state_fd, 0o700)
            os.fsync(state_fd)
        finally:
            os.close(state_fd)
        if configured_agent_token:
            if len(configured_agent_token) < 24:
                raise ValueError("UMA_AGENT_TOKEN debe tener al menos 24 caracteres")
            token = configured_agent_token
            write_private_token(token_file, token)
        else:
            try:
                token = read_private_token(token_file)
            except FileNotFoundError:
                token = secrets.token_urlsafe(36)
                print("Token de agente creado en archivo privado:", token_file, file=sys.stderr)
                write_private_token(token_file, token)
        try:
            approval_token = read_private_token(approval_file)
        except FileNotFoundError:
            approval_token = secrets.token_urlsafe(36)
            write_private_token(approval_file, approval_token)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    import hashlib
    approval_hash = hashlib.sha256(approval_token.encode()).digest()
    runtime = AgentRuntime(args.project, args.state, token)
    scheduler = LocalScheduler(runtime, args.state)
    scheduler_thread = threading.Thread(target=scheduler.run_forever, daemon=True)
    scheduler_thread.start()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(runtime, approval_hash, scheduler))
    print("UMA Agent Bridge escuchando en http://%s:%d" % (args.host, args.port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        scheduler.stop()
        server.server_close()


if __name__ == "__main__":
    main()
