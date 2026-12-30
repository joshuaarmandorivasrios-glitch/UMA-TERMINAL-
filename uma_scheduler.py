"""Persistent local interval scheduler built on the UMA AgentRuntime.

Schedules are disabled on creation. Due runs are claimed before dispatch (at-most-once
across crashes); sensitive steps still pause for the normal human approval flow.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path


class SchedulerError(ValueError):
    pass


class LocalScheduler:
    MAX_SCHEDULES = 50
    MIN_INTERVAL = 60
    MAX_INTERVAL = 30 * 24 * 60 * 60

    def __init__(self, runtime, state_dir, poll_seconds=5):
        self.runtime = runtime
        self.state = Path(state_dir).expanduser()
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.state, 0o700)
        except OSError:
            pass
        self.path = self.state / "schedules.json"
        if self.path.exists():
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass
        self.poll_seconds = max(1, min(int(poll_seconds), 60))
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.items = self._load()
        recovered = False
        for item in self.items.values():
            if item.get("last_state") == "dispatching":
                item["last_state"] = "dispatch_interrupted"
                item["last_error"] = "El servicio se reinició durante el despacho; no se repitió la ejecución."
                recovered = True
        if recovered:
            self._save()

    def _load(self):
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise SchedulerError("El registro de automatizaciones está dañado") from None
        if not isinstance(data, dict) or len(data) > self.MAX_SCHEDULES:
            raise SchedulerError("El registro de automatizaciones no es válido")
        for key, item in data.items():
            if not isinstance(key, str) or len(key) != 16 or any(ch not in "0123456789abcdef" for ch in key):
                raise SchedulerError("Identificador de automatización no válido")
            if not isinstance(item, dict) or item.get("id") != key:
                raise SchedulerError("Entrada de automatización no válida")
            title = item.get("title")
            interval = item.get("interval_seconds")
            steps = item.get("steps")
            enabled = item.get("enabled")
            next_run = item.get("next_run")
            if (not isinstance(title, str) or not title.strip() or len(title) > 200
                    or type(interval) is not int or not self.MIN_INTERVAL <= interval <= self.MAX_INTERVAL
                    or not isinstance(steps, list) or not 1 <= len(steps) <= 32
                    or type(enabled) is not bool
                    or (next_run is not None and type(next_run) not in (int, float))
                    or (enabled and next_run is None)):
                raise SchedulerError("Configuración de automatización no válida")
            for step in steps:
                try:
                    self.runtime._validate_step(step)
                except Exception:
                    raise SchedulerError("Un paso guardado ya no supera la validación del runtime") from None
        return data

    def _save(self):
        tmp = self.path.with_name(".schedules-%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(self.items, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def add(self, title, interval_seconds, steps):
        if not isinstance(title, str) or not title.strip() or len(title) > 200:
            raise SchedulerError("Título inválido")
        if type(interval_seconds) is not int or not self.MIN_INTERVAL <= interval_seconds <= self.MAX_INTERVAL:
            raise SchedulerError("El intervalo debe estar entre 60 segundos y 30 días")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 32:
            raise SchedulerError("Se requieren entre 1 y 32 pasos")
        clean = []
        for step in steps:
            self.runtime._validate_step(step)
            clean.append(dict(step))
        with self.lock:
            if len(self.items) >= self.MAX_SCHEDULES:
                raise SchedulerError("Se alcanzó el límite de 50 automatizaciones")
            schedule_id = secrets.token_hex(8)
            item = {
                "id": schedule_id, "title": title.strip(), "interval_seconds": interval_seconds,
                "steps": clean, "enabled": False, "created": time.time(), "next_run": None,
                "last_run": None, "last_job_id": None, "last_state": "disabled", "last_error": None,
            }
            self.runtime.audit.append({"type": "schedule.created", "id": schedule_id,
                                        "title": title.strip(), "interval_seconds": interval_seconds})
            self.items[schedule_id] = item
            self._save()
            return self._public(item)

    @staticmethod
    def _public(item):
        return {key: value for key, value in item.items() if key != "steps"}

    def list(self):
        with self.lock:
            return [self._public(item) for item in sorted(self.items.values(), key=lambda x: x["created"])]

    def set_enabled(self, schedule_id, enabled):
        with self.lock:
            item = self.items.get(schedule_id)
            if not item:
                raise SchedulerError("Automatización no encontrada")
            self.runtime.audit.append({"type": "schedule.enabled" if enabled else "schedule.disabled", "id": schedule_id})
            item["enabled"] = bool(enabled)
            item["next_run"] = time.time() + item["interval_seconds"] if enabled else None
            item["last_state"] = "scheduled" if enabled else "disabled"
            item["last_error"] = None
            self._save()
            return self._public(item)

    def remove(self, schedule_id):
        with self.lock:
            item = self.items.get(schedule_id)
            if not item:
                raise SchedulerError("Automatización no encontrada")
            if item.get("last_state") == "dispatching":
                raise SchedulerError("El despacho está en curso; espera a que termine antes de eliminar")
            job_id = item.get("last_job_id")
            if job_id:
                try:
                    status = self.runtime.get(job_id).get("status")
                except Exception:
                    raise SchedulerError("No se pudo verificar el último trabajo; no se elimina la automatización") from None
                if status in {"queued", "running", "approval_required"}:
                    raise SchedulerError("No se puede eliminar mientras su último trabajo siga activo")
            self.runtime.audit.append({"type": "schedule.removed", "id": schedule_id})
            del self.items[schedule_id]
            self._save()
            return {"removed": schedule_id}

    def tick(self, now=None):
        now = time.time() if now is None else float(now)
        due = []
        with self.lock:
            candidates = [
                (item["id"], item["title"], list(item["steps"]))
                for item in self.items.values()
                if item.get("enabled") and item.get("next_run") is not None
                and item["next_run"] <= now
            ]
            # Audit every due candidate before changing in-memory schedule state.
            # If audit fails midway, no schedule is claimed and no job is dispatched.
            for schedule_id, _, _ in candidates:
                self.runtime.audit.append({"type": "schedule.triggered", "id": schedule_id})
            snapshots = {}
            for schedule_id, title, steps in candidates:
                item = self.items[schedule_id]
                snapshots[schedule_id] = {
                    key: item.get(key) for key in ("next_run", "last_run", "last_state", "last_error")
                }
                item["next_run"] = now + item["interval_seconds"]
                item["last_run"] = now
                item["last_state"] = "dispatching"
                item["last_error"] = None
                due.append((schedule_id, title, steps))
            if due:
                try:
                    self._save()
                except OSError:
                    # Roll back the in-memory claims. No runtime job has been submitted.
                    for schedule_id, snapshot in snapshots.items():
                        self.items[schedule_id].update(snapshot)
                    raise
        dispatched = []
        for schedule_id, title, steps in due:
            try:
                job = self.runtime.submit("Automatización: " + title, steps)
                with self.lock:
                    item = self.items.get(schedule_id)
                    if item:
                        item["last_job_id"] = job.get("id")
                        item["last_state"] = job.get("status", "submitted")
                        self._save()
                dispatched.append({"schedule_id": schedule_id, "job_id": job.get("id")})
            except Exception as exc:
                with self.lock:
                    item = self.items.get(schedule_id)
                    if item:
                        item["last_state"] = "dispatch_failed"
                        item["last_error"] = str(exc)[:500]
                        self._save()
        return dispatched

    def run_forever(self):
        while not self.stop_event.is_set():
            try:
                self.tick()
            except Exception:
                # The service remains alive; the next tick retries only a newly due interval.
                pass
            self.stop_event.wait(self.poll_seconds)

    def stop(self):
        self.stop_event.set()
