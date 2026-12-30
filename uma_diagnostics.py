"""Registro local de errores de UMA con identificadores compartibles y redacción."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

MAX_REPORTS = 200
MAX_MESSAGE = 4000
MAX_STACK = 9000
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
        self.state = Path(state_dir).expanduser().resolve()
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.state, 0o700)
        except OSError:
            pass
        self.path = self.state / "diagnostics.json"
        self.lock = threading.RLock()
        self._last_report = {}

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save(self, rows):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows[-MAX_REPORTS:], ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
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
        return {"cleared": True}
