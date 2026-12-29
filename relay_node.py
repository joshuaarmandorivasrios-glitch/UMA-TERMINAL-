"""UMA Relay Node: recibe trabajos y los entrega al Agent Bridge local.

No ejecuta shell. El AgentRuntime local vuelve a validar cada paso y exige
aprobación local para write/mkdir/delete/exec.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse


def http_json(url, method="GET", data=None, headers=None, timeout=20):
    h = dict(headers or {})
    raw = None
    if data is not None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=raw, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read())
        except ValueError:
            detail = {"error": str(exc)}
        raise RuntimeError("HTTP %s: %s" % (exc.code, detail.get("error", detail))) from None
    except OSError as exc:
        raise RuntimeError("No se pudo conectar: " + str(exc)) from None


def require_secure_url(url):
    parsed = urlparse(url)
    if parsed.scheme == "https":
        return
    if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}:
        return
    raise RuntimeError("El relay remoto debe usar HTTPS. HTTP solo se permite en loopback.")


class RelayNode:
    def __init__(self, relay, agent_url, state, name):
        self.relay = relay.rstrip("/")
        self.agent_url = agent_url.rstrip("/")
        self.state = Path(state).expanduser()
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.state, 0o700)
        except OSError:
            pass
        self.device_file = self.state / "relay-device.json"
        self.mapping_file = self.state / "relay-jobs.json"
        self.name = name
        self.device = self._load_device()
        self.mapping = self._load_mapping()

    def _load_device(self):
        if self.device_file.exists():
            data = json.loads(self.device_file.read_text(encoding="utf-8"))
            if data.get("relay") != self.relay or not data.get("device_token"):
                raise RuntimeError("El archivo de dispositivo no coincide con este relay")
            return data
        enroll = os.environ.get("UMA_RELAY_ENROLL_TOKEN", "")
        if len(enroll) < 32:
            raise RuntimeError("Falta UMA_RELAY_ENROLL_TOKEN para emparejar este dispositivo")
        result = http_json(self.relay + "/v1/enroll", "POST", {"name": self.name},
                           {"X-UMA-Enroll": enroll})
        data = {"relay": self.relay, **result}
        self._save_json(self.device_file, data)
        print("Dispositivo emparejado. ID:", data["device_id"])
        print("La credencial se guardó de forma privada en:", self.device_file)
        return data

    def _load_mapping(self):
        if not self.mapping_file.exists():
            return {}
        try:
            value = json.loads(self.mapping_file.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except ValueError:
            raise RuntimeError("El archivo de trabajos locales está dañado; no lo sobrescribo")

    @staticmethod
    def _save_json(path, value):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    @property
    def device_auth(self):
        return {"Authorization": "Bearer " + self.device["device_token"]}

    def poll(self):
        result = http_json(self.relay + "/v1/device/poll", headers=self.device_auth)
        return result.get("commands", [])

    def submit_local(self, command):
        token_path = self.state / "agent.token"
        if not token_path.is_file():
            raise RuntimeError("No existe agent.token. Primero inicia UMA con: bash uma.sh agent-start RUTA")
        token = token_path.read_text(encoding="utf-8").strip()
        result = http_json(self.agent_url + "/v1/jobs", "POST", command,
                           {"Authorization": "Bearer " + token})
        job = result.get("job")
        if not isinstance(job, dict) or not job.get("id"):
            raise RuntimeError("Agent Bridge devolvió un trabajo inválido")
        return job["id"], token

    def get_local_job(self, job_id, token):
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
        body = {"status": status, "summary": summary[:6000] if isinstance(summary, str) else summary}
        if job_id:
            body["local_job_id"] = job_id
        http_json(self.relay + "/v1/device/commands/" + command_id + "/result",
                  "POST", body, self.device_auth)

    def handle(self, item):
        command_id = item["id"]
        if command_id in self.mapping:
            local_id = self.mapping[command_id]
            print("Retomando trabajo", command_id, "→", local_id)
        else:
            local_id, _ = self.submit_local(item["payload"])
            self.mapping[command_id] = local_id
            self._save_json(self.mapping_file, self.mapping)
            print("Trabajo recibido:", item["payload"].get("title"), "| local:", local_id)

        token = (self.state / "agent.token").read_text(encoding="utf-8").strip()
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
        require_secure_url(args.agent_url)
        node = RelayNode(args.relay, args.agent_url, args.state, args.name)
        node.run(args.interval, args.once)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print("UMA Relay Node ERROR:", exc, file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
