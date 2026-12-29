"""UMA Relay v1: cola autenticada entre consola y nodos locales.

El relay SOLO enruta trabajos JSON; nunca ejecuta comandos.
Por defecto escucha en loopback. Para red, colócalo detrás de HTTPS.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs


MAX_BODY = 256_000
MAX_STEPS = 32
ALLOWED_OPS = {"list", "read", "search", "write", "mkdir", "delete", "exec"}


class RelayError(Exception):
    pass


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def safe_json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


class RelayStore:
    def __init__(self, path: str):
        self.path = str(Path(path).expanduser().resolve())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        previous_umask = os.umask(0o077)
        try:
            self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        finally:
            os.umask(previous_umask)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS devices(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL,
          created REAL NOT NULL, last_seen REAL, revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS commands(
          id TEXT PRIMARY KEY, device_id TEXT NOT NULL REFERENCES devices(id),
          payload TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL,
          delivered REAL, finished REAL, result TEXT
        );
        CREATE INDEX IF NOT EXISTS commands_device_status ON commands(device_id,status,created);
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT, command_id TEXT,
          kind TEXT NOT NULL, detail TEXT NOT NULL, created REAL NOT NULL
        );
        """)
    
    def enroll(self, name: str):
        if not isinstance(name, str) or not name.strip() or len(name) > 80:
            raise RelayError("Nombre de dispositivo inválido")
        device_id = secrets.token_hex(12)
        token = secrets.token_urlsafe(36)
        now = time.time()
        self.db.execute(
            "INSERT INTO devices(id,name,token_hash,created) VALUES(?,?,?,?)",
            (device_id, name.strip(), digest(token), now))
        self.event(device_id, None, "device.enrolled", {"name": name.strip()})
        return {"device_id": device_id, "device_token": token, "created": now}

    def device(self, token: str):
        if not token:
            return None
        row = self.db.execute(
            "SELECT id,name FROM devices WHERE token_hash=? AND revoked=0",
            (digest(token),)).fetchone()
        return dict(row) if row else None

    def touch(self, device_id: str):
        self.db.execute("UPDATE devices SET last_seen=? WHERE id=?", (time.time(), device_id))

    def list_devices(self):
        rows = self.db.execute(
            "SELECT id,name,created,last_seen,revoked FROM devices ORDER BY created DESC").fetchall()
        return [dict(x) for x in rows]

    def revoke_device(self, device_id: str):
        cur = self.db.execute("UPDATE devices SET revoked=1 WHERE id=? AND revoked=0", (device_id,))
        if cur.rowcount != 1:
            raise RelayError("Dispositivo no encontrado o ya revocado")
        self.event(device_id, None, "device.revoked", {})
        return {"device_id": device_id, "revoked": True}

    def events(self, after=0, limit=100):
        offset = max(0, int(after))
        maximum = max(1, min(int(limit), 500))
        rows = self.db.execute(
            "SELECT id,device_id,command_id,kind,detail,created FROM events WHERE id>? ORDER BY id LIMIT ?",
            (offset, maximum)).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["detail"] = json.loads(item["detail"])
            items.append(item)
        return {"events": items, "next": items[-1]["id"] if items else offset}

    def queue(self, device_id: str, payload: dict):
        if not isinstance(payload, dict) or not isinstance(payload.get("title"), str):
            raise RelayError("Se requiere un título")
        steps = payload.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
            raise RelayError("El trabajo requiere entre 1 y 32 pasos")
        for step in steps:
            if not isinstance(step, dict) or step.get("op") not in ALLOWED_OPS:
                raise RelayError("Operación no permitida")
            if step["op"] == "exec":
                argv = step.get("argv")
                if not isinstance(argv, list) or not argv or any(not isinstance(x, str) for x in argv):
                    raise RelayError("exec requiere una lista argv; no se admite shell")
        command_id = secrets.token_hex(12)
        now = time.time()
        self.db.execute(
            "INSERT INTO commands(id,device_id,payload,status,created) VALUES(?,?,?,?,?)",
            (command_id, device_id, safe_json(payload).decode(), "queued", now))
        self.event(device_id, command_id, "command.queued", {"title": payload["title"], "steps": len(steps)})
        return {"id": command_id, "status": "queued", "created": now}

    def poll(self, device_id: str, limit: int = 5):
        maximum = max(1, min(int(limit), 20))
        self.db.execute("BEGIN IMMEDIATE")
        try:
            rows = self.db.execute(
                "SELECT id,payload,created FROM commands WHERE device_id=? AND (status='queued' OR (status='delivered' AND delivered<?)) ORDER BY created LIMIT ?",
                (device_id, time.time() - 60, maximum)).fetchall()
            ids = [x["id"] for x in rows]
            now = time.time()
            for command_id in ids:
                self.db.execute("UPDATE commands SET status='delivered',delivered=? WHERE id=? AND status IN ('queued','delivered')",
                                (now, command_id))
            self.touch(device_id)
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        for row in rows:
            self.event(device_id, row["id"], "command.delivered", {})
        return [{"id": x["id"], "payload": json.loads(x["payload"]), "created": x["created"]} for x in rows]

    def result(self, device_id: str, command_id: str, data: dict):
        status = data.get("status")
        if status not in {"completed", "failed", "approval_required", "running"}:
            raise RelayError("Estado de resultado inválido")
        encoded = safe_json(data)
        if len(encoded) > MAX_BODY:
            raise RelayError("Resultado demasiado grande")
        cur = self.db.execute(
            "UPDATE commands SET status=?,finished=?,result=? WHERE id=? AND device_id=? AND status IN ('delivered','running','approval_required')",
            (status, time.time() if status in {"completed","failed"} else None,
             encoded.decode(), command_id, device_id))
        if cur.rowcount != 1:
            raise RelayError("Comando inexistente o no disponible para este dispositivo")
        self.event(device_id, command_id, "command." + status, {"status": status})
        return {"id": command_id, "status": status}

    def command(self, command_id: str):
        row = self.db.execute(
            "SELECT id,device_id,status,created,delivered,finished,result FROM commands WHERE id=?",
            (command_id,)).fetchone()
        if not row:
            raise RelayError("Comando no encontrado")
        out = dict(row)
        out["result"] = json.loads(out["result"]) if out["result"] else None
        return out

    def event(self, device_id, command_id, kind, detail):
        self.db.execute(
            "INSERT INTO events(device_id,command_id,kind,detail,created) VALUES(?,?,?,?,?)",
            (device_id, command_id, kind, safe_json(detail).decode(), time.time()))

    def close(self):
        self.db.close()


def make_handler(store: RelayStore, enroll_hash: bytes, control_hash: bytes):
    class Handler(BaseHTTPRequestHandler):
        server_version = "UMA-Relay/1"

        def log_message(self, fmt, *args):
            # Nunca registrar tokens ni cuerpos.
            print("UMA relay: " + (fmt % args))

        def send_json(self, code, value):
            raw = safe_json(value)
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(raw)

        def read_json(self):
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                raise RelayError("Content-Length inválido")
            if size <= 0 or size > MAX_BODY:
                raise RelayError("Cuerpo vacío o demasiado grande")
            try:
                data = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError):
                raise RelayError("JSON inválido")
            if not isinstance(data, dict):
                raise RelayError("Se esperaba un objeto JSON")
            return data

        def bearer(self):
            scheme, _, token = self.headers.get("Authorization", "").partition(" ")
            return token if scheme.lower() == "bearer" else ""

        def require_control(self):
            token = self.bearer()
            if not token or not hmac.compare_digest(hashlib.sha256(token.encode()).digest(), control_hash):
                self.send_json(401, {"error": "no autorizado"})
                return False
            return True

        def require_device(self):
            device = store.device(self.bearer())
            if not device:
                self.send_json(401, {"error": "dispositivo no autorizado"})
                return None
            return device

        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path == "/health":
                    return self.send_json(200, {"name": "UMA Relay", "version": 1, "status": "ready"})
                if path == "/v1/control/devices":
                    if not self.require_control(): return
                    return self.send_json(200, {"devices": store.list_devices()})
                if path == "/v1/control/events":
                    if not self.require_control(): return
                    query = parse_qs(urlparse(self.path).query)
                    return self.send_json(200, store.events(
                        query.get("after", ["0"])[0], query.get("limit", ["100"])[0]))
                if path.startswith("/v1/control/commands/"):
                    if not self.require_control(): return
                    return self.send_json(200, {"command": store.command(path.rsplit("/",1)[-1])})
                if path == "/v1/device/poll":
                    device = self.require_device()
                    if not device: return
                    return self.send_json(200, {"commands": store.poll(device["id"])})
                return self.send_json(404, {"error": "ruta no encontrada"})
            except RelayError as exc:
                return self.send_json(400, {"error": str(exc)})

        def do_POST(self):
            path = urlparse(self.path).path
            try:
                if path == "/v1/enroll":
                    token = self.headers.get("X-UMA-Enroll", "")
                    candidate = hashlib.sha256(token.encode()).digest()
                    if not token or not hmac.compare_digest(candidate, enroll_hash):
                        return self.send_json(401, {"error": "código de emparejamiento inválido"})
                    data = self.read_json()
                    return self.send_json(201, store.enroll(data.get("name")))
                if path.startswith("/v1/control/devices/") and path.endswith("/revoke"):
                    if not self.require_control(): return
                    device_id = path.split("/")[-2]
                    return self.send_json(200, store.revoke_device(device_id))
                if path == "/v1/control/commands":
                    if not self.require_control(): return
                    data = self.read_json()
                    device_id = data.get("device_id")
                    if not any(x["id"] == device_id and not x["revoked"] for x in store.list_devices()):
                        return self.send_json(404, {"error": "dispositivo no encontrado"})
                    return self.send_json(202, store.queue(device_id, data.get("command")))
                if path.startswith("/v1/device/commands/") and path.endswith("/result"):
                    device = self.require_device()
                    if not device: return
                    command_id = path.split("/")[-2]
                    data = self.read_json()
                    return self.send_json(200, store.result(device["id"], command_id, data))
                return self.send_json(404, {"error": "ruta no encontrada"})
            except RelayError as exc:
                return self.send_json(400, {"error": str(exc)})

        def do_OPTIONS(self):
            return self.send_json(405, {"error": "CORS deshabilitado; usar cliente nativo o API autenticada"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description="UMA Relay v1")
    parser.add_argument("--db", default=os.environ.get("UMA_RELAY_DB", str(Path.home()/".uma"/"relay.sqlite3")))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8788)
    args = parser.parse_args()
    enroll = os.environ.get("UMA_RELAY_ENROLL_TOKEN", "")
    control = os.environ.get("UMA_RELAY_CONTROL_TOKEN", "")
    if len(enroll) < 32 or len(control) < 32 or hmac.compare_digest(enroll, control):
        raise SystemExit("Configura dos secretos distintos de al menos 32 caracteres: UMA_RELAY_ENROLL_TOKEN y UMA_RELAY_CONTROL_TOKEN")
    if args.host not in {"127.0.0.1", "::1", "localhost"}:
        raise SystemExit("Por seguridad, el relay solo escucha en loopback. La publicación requiere un proxy HTTPS auditado.")
    store = RelayStore(args.db)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(
        store, hashlib.sha256(enroll.encode()).digest(), hashlib.sha256(control.encode()).digest()))
    print(f"UMA Relay v1 en http://{args.host}:{args.port} (solo local)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()


if __name__ == "__main__":
    main()
