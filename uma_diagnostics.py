"""Registro local de errores de UMA con identificadores compartibles y redacción."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

MAX_REPORTS = 200
MAX_MESSAGE = 4000
MAX_STACK = 9000
MAX_STORE_BYTES = 4 * 1024 * 1024
_SECRET_PATTERNS = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)((?:x-api-key|api[_-]?key|access[_-]?token|refresh[_-]?token|id[_-]?token|token|password|passwd|secret|client[_-]?secret|cookie|set-cookie)\s*[:=]\s*)[^\s,;]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(https?://)[^/@\s]+:[^/@\s]+@"), r"\1[REDACTED]@"),
    (re.compile(r"(?i)([?&](?:key|token|password|secret|code|auth)=)[^&\s]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "[REDACTED_JWT]"),
]


def sanitize(value, limit):
    text = str(value or "")[:limit]
    text = text.replace("\x00", "")
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    home = str(Path.home())
    if home and home != "/":
        text = text.replace(home, "~")
    return text


class DiagnosticStore:
    def __init__(self, state_dir):
        state_path = Path(state_dir).expanduser()
        if state_path.is_symlink():
            raise RuntimeError("La carpeta de estado de diagnósticos no puede ser un enlace simbólico")
        state_path.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not state_path.is_dir() or state_path.is_symlink():
            raise RuntimeError("La carpeta de estado de diagnósticos no es segura")
        os.chmod(state_path, 0o700)
        self.state = state_path.resolve()
        self.path = self.state / "diagnostics.json"
        self.lock = threading.RLock()
        self._last_report = {}

    def _load(self):
        if not hasattr(os, "O_NOFOLLOW"):
            raise RuntimeError("El sistema no permite leer diagnósticos sin seguir enlaces")
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            fd = os.open(str(self.path), flags)
        except FileNotFoundError:
            return []
        except OSError:
            raise RuntimeError("El registro de diagnósticos no se puede abrir de forma segura") from None
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_STORE_BYTES:
                raise RuntimeError("El registro de diagnósticos no es regular o supera el límite")
            os.fchmod(fd, 0o600)
            chunks, total = [], 0
            while total <= MAX_STORE_BYTES:
                chunk = os.read(fd, min(65536, MAX_STORE_BYTES + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > MAX_STORE_BYTES:
                raise RuntimeError("El registro de diagnósticos supera el límite")
            try:
                rows = json.loads(b"".join(chunks).decode("utf-8"))
            except (ValueError, UnicodeError, RecursionError):
                raise RuntimeError("El registro de diagnósticos está dañado; no se sobrescribe") from None
            if not isinstance(rows, list) or len(rows) > MAX_REPORTS or any(not isinstance(row, dict) for row in rows):
                raise RuntimeError("El registro de diagnósticos tiene una estructura inválida")
            for row in rows:
                if (not isinstance(row.get("id"), str) or len(row["id"]) > 48
                        or not isinstance(row.get("source"), str) or len(row["source"]) > 32
                        or not isinstance(row.get("kind"), str) or len(row["kind"]) > 80
                        or not isinstance(row.get("message"), str) or len(row["message"]) > MAX_MESSAGE
                        or not isinstance(row.get("stack"), str) or len(row["stack"]) > MAX_STACK
                        or not isinstance(row.get("route"), str) or len(row["route"]) > 300
                        or type(row.get("time")) not in (int, float)
                        or type(row.get("updated")) not in (int, float)
                        or type(row.get("count")) is not int or not 1 <= row["count"] <= 999):
                    raise RuntimeError("El registro de diagnósticos contiene un reporte inválido")
            return rows
        finally:
            os.close(fd)

    def _save(self, rows):
        if not isinstance(rows, list) or len(rows) > MAX_REPORTS:
            raise RuntimeError("El registro de diagnósticos supera el límite de reportes")
        raw = json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")
        if len(raw) > MAX_STORE_BYTES:
            raise RuntimeError("El registro de diagnósticos supera el límite de almacenamiento")
        if not hasattr(os, "O_NOFOLLOW") or self.state.is_symlink():
            raise RuntimeError("La carpeta de diagnósticos no es segura")
        temp = self.state / (".diagnostics-" + secrets.token_hex(12) + ".tmp")
        fd = os.open(str(temp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        try:
            view = memoryview(raw)
            while view:
                count = os.write(fd, view)
                if count <= 0:
                    raise RuntimeError("No se pudo guardar el diagnóstico completo")
                view = view[count:]
            os.fsync(fd)
            os.close(fd)
            fd = -1
            os.replace(str(temp), str(self.path))
            directory_fd = os.open(str(self.state), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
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

    def report(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("Reporte inválido")
        source = sanitize(payload.get("source", "browser"), 32)
        if source not in ("browser", "react", "backend", "manual", "api", "resource", "console"):
            source = "browser"
        message = sanitize(payload.get("message", "Error sin mensaje"), MAX_MESSAGE)
        stack = sanitize(payload.get("stack", ""), MAX_STACK)
        route = sanitize(payload.get("route", ""), 300).split("?", 1)[0]
        kind = sanitize(payload.get("kind", "Error"), 80)
        if not message.strip():
            message = "Error sin mensaje"
        fingerprint = hashlib.sha256((source + "|" + kind + "|" + message + "|" + stack[:1000]).encode("utf-8")).hexdigest()[:16]
        now = time.time()
        with self.lock:
            previous = self._last_report.get(fingerprint, 0)
            if now - previous < 2:
                rows = self._load()
                for row in reversed(rows):
                    if row.get("fingerprint") == fingerprint:
                        row["count"] = min(999, int(row.get("count", 1)) + 1)
                        row["updated"] = now
                        self._save(rows)
                        return row
            self._last_report[fingerprint] = now
            rows = self._load()
            item = {
                "id": "UMA-" + datetime.now(timezone.utc).strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper(),
                "time": now, "updated": now, "source": source, "kind": kind,
                "message": message, "stack": stack, "route": route,
                "fingerprint": fingerprint, "count": 1, "status": "new",
            }
            rows.append(item)
            rows = rows[-MAX_REPORTS:]
            self._save(rows)
            return item

    def list_reports(self, limit=50):
        maximum = max(1, min(int(limit), 100))
        with self.lock:
            rows = self._load()
        rows.sort(key=lambda item: item.get("updated", 0), reverse=True)
        return {"reports": rows[:maximum], "total": len(rows)}

    def clear(self):
        with self.lock:
            self._save([])
            self._last_report.clear()
        return {"cleared": True}
