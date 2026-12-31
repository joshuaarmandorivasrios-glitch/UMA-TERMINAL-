"""UMA Relay Node: recibe trabajos y los entrega al Agent Bridge local.

No ejecuta shell. El AgentRuntime local vuelve a validar cada paso y exige
aprobación local para write/mkdir/delete/exec.
"""
import argparse
import json
import os
import re
import secrets
import stat
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse


MAX_HTTP_BYTES = 1_000_000
_ID_RE = re.compile(r"^[a-f0-9]{24}$")


def http_json(url, method="GET", data=None, headers=None, timeout=20):
    h = dict(headers or {})
    raw = None
    if data is not None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=raw, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read(MAX_HTTP_BYTES + 1)
        if len(body) > MAX_HTTP_BYTES:
            raise RuntimeError("La respuesta supera el límite permitido")
        value = json.loads(body.decode("utf-8"))
        if not isinstance(value, dict):
            raise RuntimeError("La respuesta JSON no es un objeto")
        return value
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(65536).decode("utf-8"))
        except (ValueError, UnicodeError):
            detail = {"error": "respuesta HTTP no válida"}
        raise RuntimeError("HTTP %s: %s" % (exc.code, str(detail.get("error", "error"))[:240])) from None
    except (OSError, UnicodeError, ValueError) as exc:
        raise RuntimeError("No se pudo completar la solicitud local/remota (%s)" % type(exc).__name__) from None


def _validated_url(url, schemes, hosts=None):
    try:
        parsed = urlparse(url)
        port_ok = parsed.port is None or 1 <= parsed.port <= 65535
    except ValueError:
        return None
    if (parsed.scheme not in schemes or not parsed.hostname or not port_ok
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in ("", "/")):
        return None
    if hosts is not None and parsed.hostname.lower() not in hosts:
        return None
    return parsed


def require_secure_url(url):
    parsed = _validated_url(url, {"https"})
    if parsed:
        return
    parsed = _validated_url(url, {"http"}, {"127.0.0.1", "localhost", "::1"})
    if parsed:
        return
    raise RuntimeError("El relay remoto debe usar HTTPS sin credenciales ni rutas; HTTP solo se permite en loopback.")


def require_local_bridge_url(url):
    if not _validated_url(url, {"http"}, {"127.0.0.1", "localhost"}):
        raise RuntimeError("Agent Bridge solo puede usar HTTP loopback; no se enviará el token a un host remoto.")


def read_private_text(path, max_bytes=4096):
    if not hasattr(os, "O_NOFOLLOW"):
        raise RuntimeError("El sistema no permite abrir credenciales sin seguir enlaces")
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(str(path), flags)
    except OSError:
        raise RuntimeError("No se pudo abrir el archivo privado de forma segura") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > max_bytes:
            raise RuntimeError("El archivo privado no es regular, seguro o supera el límite")
        raw = os.read(fd, max_bytes + 1)
        if len(raw) > max_bytes:
            raise RuntimeError("El archivo privado supera el límite")
        try:
            return raw.decode("utf-8").strip()
        except UnicodeError:
            raise RuntimeError("El archivo privado no contiene UTF-8 válido") from None
    finally:
        os.close(fd)


def read_private_json(path, max_bytes=1_000_000):
    if not hasattr(os, "O_NOFOLLOW"):
        raise RuntimeError("El sistema no permite abrir estado sin seguir enlaces")
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(str(path), flags)
    except FileNotFoundError:
        return None
    except OSError:
        raise RuntimeError("No se pudo abrir el estado local de forma segura") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_size > max_bytes:
            raise RuntimeError("El estado local no es regular, privado o supera el límite")
        chunks, total = [], 0
        while total <= max_bytes:
            chunk = os.read(fd, min(65536, max_bytes + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total > max_bytes:
            raise RuntimeError("El estado local supera el límite")
        try:
            value = json.loads(b"".join(chunks).decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError):
            raise RuntimeError("El estado local está dañado; no se sobrescribe") from None
        if not isinstance(value, dict):
            raise RuntimeError("El estado local tiene una estructura inválida")
        return value
    finally:
        os.close(fd)


class RelayNode:
    def __init__(self, relay, agent_url, state, name):
        require_secure_url(relay)
        require_local_bridge_url(agent_url)
        self.relay = relay.rstrip("/")
        self.agent_url = agent_url.rstrip("/")
        self.state = Path(state).expanduser()
        if self.state.is_symlink():
            raise RuntimeError("La carpeta de estado del relay no puede ser un enlace simbólico")
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.state.is_dir() or self.state.is_symlink():
            raise RuntimeError("La carpeta de estado del relay no es segura")
        os.chmod(self.state, 0o700)
        self.device_file = self.state / "relay-device.json"
        self.mapping_file = self.state / "relay-jobs.json"
        self.name = name
        self.device = self._load_device()
        self.mapping = self._load_mapping()

    def _load_device(self):
        data = read_private_json(self.device_file)
        if data is not None:
            token = data.get("device_token")
            device_id = data.get("device_id")
            if (data.get("relay") != self.relay or not isinstance(token, str) or len(token) < 32
                    or not isinstance(device_id, str) or not _ID_RE.fullmatch(device_id)):
                raise RuntimeError("El archivo de dispositivo no coincide o no es válido")
            return data
        enroll = os.environ.get("UMA_RELAY_ENROLL_TOKEN", "")
        if len(enroll) < 32:
            raise RuntimeError("Falta UMA_RELAY_ENROLL_TOKEN para emparejar este dispositivo")
        result = http_json(self.relay + "/v1/enroll", "POST", {"name": self.name},
                           {"X-UMA-Enroll": enroll})
        data = {"relay": self.relay, **result}
        if (not isinstance(data.get("device_id"), str) or not _ID_RE.fullmatch(data["device_id"])
                or not isinstance(data.get("device_token"), str) or len(data["device_token"]) < 32):
            raise RuntimeError("El relay devolvió credenciales de dispositivo no válidas")
        self._save_json(self.device_file, data)
        print("Dispositivo emparejado. ID:", data["device_id"])
        print("La credencial se guardó de forma privada en:", self.device_file)
        return data

    def _load_mapping(self):
        value = read_private_json(self.mapping_file)
        if value is None:
            return {}
        if len(value) > 10000 or any(not isinstance(key, str) or not _ID_RE.fullmatch(key)
                                     or not isinstance(job, str) or not _ID_RE.fullmatch(job)
                                     for key, job in value.items()):
            raise RuntimeError("El archivo de trabajos locales tiene una estructura inválida")
        return value

    @staticmethod
    def _save_json(path, value):
        if not hasattr(os, "O_NOFOLLOW"):
            raise RuntimeError("El sistema no permite crear estado sin seguir enlaces")
        raw = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
        if len(raw) > 1_000_000:
            raise RuntimeError("El estado local supera el límite")
        if path.parent.is_symlink() or not path.parent.is_dir():
            raise RuntimeError("La carpeta de estado local no es segura")
        temp = path.parent / ("." + path.name + "-" + secrets.token_hex(12) + ".tmp")
        fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            view = memoryview(raw)
            while view:
                count = os.write(fd, view)
                if count <= 0:
                    raise RuntimeError("No se pudo guardar el estado completo")
                view = view[count:]
            os.fsync(fd)
            os.close(fd)
            fd = -1
            os.replace(str(temp), str(path))
            directory_fd = os.open(str(path.parent), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if fd >= 0:
                os.close(fd)
            try:
                temp.unlink()
            except OSError:
                pass

    @property
    def device_auth(self):
        return {"Authorization": "Bearer " + self.device["device_token"]}

    def poll(self):
        result = http_json(self.relay + "/v1/device/poll", headers=self.device_auth)
        commands = result.get("commands", [])
        if not isinstance(commands, list) or len(commands) > 100:
            raise RuntimeError("La cola remota devolvió una lista de comandos no válida")
        return commands

    def submit_local(self, command):
        token_path = self.state / "agent.token"
        token = read_private_text(token_path)
        if len(token) < 24:
            raise RuntimeError("Token local ausente o inválido. Primero inicia UMA con: bash uma.sh agent-start RUTA")
        result = http_json(self.agent_url + "/v1/jobs", "POST", command,
                           {"Authorization": "Bearer " + token})
        job = result.get("job")
        if not isinstance(job, dict) or not isinstance(job.get("id"), str) or not _ID_RE.fullmatch(job["id"]):
            raise RuntimeError("Agent Bridge devolvió un identificador de trabajo inválido")
        return job["id"], token

    def get_local_job(self, job_id, token):
        if not isinstance(job_id, str) or not _ID_RE.fullmatch(job_id):
            raise RuntimeError("Identificador de trabajo local no válido")
        result = http_json(self.agent_url + "/v1/jobs/" + job_id,
                           headers={"Authorization": "Bearer " + token})
        return result.get("job", {})

    @staticmethod
    def public_summary(job):
        # Nunca enviar contenido de archivos ni stdout completo al relay.
        items = []
        for entry in job.get("results", [])[:32]:
            op = entry.get("op")
            value = entry.get("result")
            item = {"index": entry.get("index"), "op": op}
            if op == "read" and isinstance(value, dict):
                item["sha256"] = value.get("sha256")
                item["characters"] = len(value.get("text", ""))
            elif op == "list" and isinstance(value, list):
                item["items_count"] = len(value)
            elif op == "search" and isinstance(value, list):
                item["matches_count"] = len(value)
            elif op == "exec" and isinstance(value, dict):
                item["exit_code"] = value.get("exit_code")
            elif op == "write" and isinstance(value, dict):
                item["sha256"] = value.get("sha256")
                item["backup_created"] = bool(value.get("backup"))
            elif op == "delete" and isinstance(value, dict):
                item["backup_created"] = bool(value.get("backup"))
            items.append(item)
        return {"job_status": job.get("status"), "steps": items}

    def send_result(self, command_id, status, summary, job_id=None):
        if not isinstance(command_id, str) or not _ID_RE.fullmatch(command_id):
            raise RuntimeError("Identificador de comando remoto no válido")
        if job_id is not None and (not isinstance(job_id, str) or not _ID_RE.fullmatch(job_id)):
            raise RuntimeError("Identificador de trabajo local no válido")
        body = {"status": status, "summary": summary[:6000] if isinstance(summary, str) else summary}
        if job_id:
            body["local_job_id"] = job_id
        http_json(self.relay + "/v1/device/commands/" + command_id + "/result",
                  "POST", body, self.device_auth)

    def handle(self, item):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not _ID_RE.fullmatch(item["id"]):
            raise RuntimeError("Comando remoto con identificador no válido")
        if not isinstance(item.get("payload"), dict):
            raise RuntimeError("Comando remoto sin carga válida")
        command_id = item["id"]
        if command_id in self.mapping:
            local_id = self.mapping[command_id]
            print("Retomando trabajo", command_id, "→", local_id)
        else:
            local_id, _ = self.submit_local(item["payload"])
            self.mapping[command_id] = local_id
            self._save_json(self.mapping_file, self.mapping)
            print("Trabajo recibido:", item["payload"].get("title"), "| local:", local_id)

        token = read_private_text(self.state / "agent.token")
        last_status = None
        while True:
            job = self.get_local_job(local_id, token)
            status = job.get("status", "unknown")
            changed = status != last_status
            if changed:
                print("UMA:", local_id, "→", status)
                last_status = status
            if status == "approval_required" and changed:
                self.send_result(command_id, "approval_required",
                                 "Esperando tu aprobación local con agentctl.", local_id)
            elif status == "completed":
                self.send_result(command_id, "completed",
                                 self.public_summary(job), local_id)
                self.mapping.pop(command_id, None)
                self._save_json(self.mapping_file, self.mapping)
                print("Trabajo completado:", command_id)
                return
            elif status in {"failed", "cancelled"}:
                self.send_result(command_id, "failed", {"job_status": status}, local_id)
                self.mapping.pop(command_id, None)
                self._save_json(self.mapping_file, self.mapping)
                print("Trabajo finalizado con error:", command_id)
                return
            time.sleep(2)

    def run(self, interval=3, once=False):
        print("UMA Relay Node conectado al relay:", self.relay)
        while True:
            commands = self.poll()
            if commands:
                for item in commands:
                    self.handle(item)
            elif once:
                return
            if once:
                return
            time.sleep(max(1, interval))


def main():
    parser = argparse.ArgumentParser(description="UMA Relay Node")
    parser.add_argument("--relay", required=True, help="URL HTTPS del relay (HTTP solo loopback)")
    parser.add_argument("--agent-url", default="http://127.0.0.1:8766")
    parser.add_argument("--state", default=str(Path.home()/".uma"))
    parser.add_argument("--name", default="UMA Android")
    parser.add_argument("--interval", type=int, default=3)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    try:
        require_secure_url(args.relay)
        require_local_bridge_url(args.agent_url)
        node = RelayNode(args.relay, args.agent_url, args.state, args.name)
        node.run(args.interval, args.once)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print("UMA Relay Node ERROR:", exc, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
