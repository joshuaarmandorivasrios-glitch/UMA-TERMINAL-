"""Hash-chained, bounded local audit log for UMA.

This provides tamper evidence, not protection against an attacker who can rewrite
both the file and the running user's files. The state directory must stay private.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
from pathlib import Path

MAX_AUDIT_BYTES = 5_000_000


class AuditError(RuntimeError):
    """Audit log cannot safely accept or verify records."""


class HashChainAuditLog:
    def __init__(self, path, max_bytes=MAX_AUDIT_BYTES):
        self.path = Path(path).expanduser()
        self.max_bytes = max(1024, int(max_bytes))
        self.lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.path.parent, 0o700)
            if self.path.exists():
                os.chmod(self.path, 0o600)
        except OSError:
            pass
        self.verify()

    @staticmethod
    def _digest(record):
        body = {key: value for key, value in record.items() if key != "hash"}
        raw = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def verify(self):
        with self.lock:
            if not self.path.exists():
                return {"valid": True, "records": 0, "head": "0" * 64}
            try:
                raw = self.path.read_bytes()
            except OSError as exc:
                raise AuditError("No se pudo leer la auditoría local") from exc
            if len(raw) > self.max_bytes:
                raise AuditError("La auditoría supera el límite; requiere archivado verificado")
            previous = "0" * 64
            count = 0
            for number, line in enumerate(raw.splitlines(), 1):
                if not line:
                    continue
                try:
                    record = json.loads(line.decode("utf-8"))
                except (ValueError, UnicodeError):
                    raise AuditError("Registro de auditoría ilegible en la línea %d" % number) from None
                if not isinstance(record, dict) or record.get("seq") != count + 1:
                    raise AuditError("Secuencia de auditoría alterada en la línea %d" % number)
                if not hmac.compare_digest(str(record.get("prev", "")), previous):
                    raise AuditError("Cadena de auditoría rota en la línea %d" % number)
                expected = self._digest(record)
                if not hmac.compare_digest(str(record.get("hash", "")), expected):
                    raise AuditError("Huella de auditoría inválida en la línea %d" % number)
                previous = expected
                count += 1
            return {"valid": True, "records": count, "head": previous}

    def append(self, event):
        if not isinstance(event, dict):
            raise AuditError("El evento de auditoría debe ser un objeto")
        with self.lock:
            state = self.verify()
            record = {
                "seq": state["records"] + 1,
                "time": time.time(),
                "prev": state["head"],
                "event": event,
            }
            record["hash"] = self._digest(record)
            encoded = (json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            current_size = self.path.stat().st_size if self.path.exists() else 0
            if current_size + len(encoded) > self.max_bytes:
                raise AuditError("Auditoría llena; archiva y verifica antes de continuar")
            flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
            fd = os.open(str(self.path), flags, 0o600)
            try:
                view = memoryview(encoded)
                while view:
                    written = os.write(fd, view)
                    if written <= 0:
                        raise AuditError("No se pudo completar la escritura de auditoría")
                    view = view[written:]
                os.fsync(fd)
            finally:
                os.close(fd)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
            return {"seq": record["seq"], "hash": record["hash"]}
