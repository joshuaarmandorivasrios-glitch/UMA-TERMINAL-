"""Persistent local interval scheduler built on the UMA AgentRuntime.

Schedules are disabled on creation. Due runs are claimed before dispatch (at-most-once
across crashes); sensitive steps still pause for the normal human approval flow.
"""
from __future__ import annotations

import json
import math
import os
import secrets
import stat
import threading
import time
import uuid
from pathlib import Path

from agent_runtime import AgentRuntime, AgentError


def _finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError):
        return False


class SchedulerError(ValueError):
    pass


class LocalScheduler:
    MAX_SCHEDULES = 50
    MIN_INTERVAL = 60
    MAX_INTERVAL = 30 * 24 * 60 * 60
    MAX_SCHEDULE_BYTES = 512_000
    MAX_FILE_BYTES = 16 * 1024 * 1024

    def __init__(self, runtime, state_dir, poll_seconds=5):
        self.runtime = runtime
        self.state = Path(os.path.abspath(os.fspath(Path(state_dir).expanduser())))
        try:
            state_fd = AgentRuntime._open_absolute_directory(self.state, create=True)
        except (AgentError, OSError):
            raise SchedulerError("La carpeta de automatizaciones no es segura") from None
        try:
            os.fchmod(state_fd, 0o700)
        finally:
            os.close(state_fd)
        self.path = self.state / "schedules.json"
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

    def _open_state_dir(self):
        try:
            return AgentRuntime._open_absolute_directory(self.state, create=True)
        except (AgentError, OSError):
            raise SchedulerError("La carpeta de automatizaciones dejó de ser segura") from None

    def _load(self):
        directory_fd = self._open_state_dir()
        try:
            flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path.name, flags, dir_fd=directory_fd)
            except FileNotFoundError:
                return {}
            except OSError:
                raise SchedulerError("El registro de automatizaciones no se puede abrir de forma segura") from None
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > self.MAX_FILE_BYTES:
                    raise SchedulerError("El registro de automatizaciones no es regular o supera el límite")
                os.fchmod(fd, 0o600)
                chunks = []
                total = 0
                while total <= self.MAX_FILE_BYTES:
                    chunk = os.read(fd, min(65536, self.MAX_FILE_BYTES + 1 - total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                if total > self.MAX_FILE_BYTES:
                    raise SchedulerError("El registro de automatizaciones supera el límite de tamaño")
                try:
                    data = json.loads(b"".join(chunks).decode("utf-8"))
                except (ValueError, UnicodeError, RecursionError):
                    raise SchedulerError("El registro de automatizaciones está dañado; se conserva sin sobrescribir") from None
            finally:
                os.close(fd)
        finally:
            os.close(directory_fd)
        if not isinstance(data, dict) or len(data) > self.MAX_SCHEDULES:
            raise SchedulerError("El registro de automatizaciones no es válido; se conserva sin sobrescribir")
        allowed_states = {"disabled", "scheduled", "dispatching", "dispatch_interrupted",
                          "dispatch_failed", "queued", "running", "approval_required",
                          "completed", "failed", "cancelled", "submitted"}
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
            created = item.get("created")
            last_run = item.get("last_run")
            last_state = item.get("last_state")
            last_error = item.get("last_error")
            last_job_id = item.get("last_job_id")
            if (not isinstance(title, str) or not title.strip() or len(title) > 200
                    or type(interval) is not int or not self.MIN_INTERVAL <= interval <= self.MAX_INTERVAL
                    or not isinstance(steps, list) or not 1 <= len(steps) <= 32
                    or type(enabled) is not bool
                    or (next_run is not None and not _finite_number(next_run))
                    or (enabled and next_run is None)
                    or not _finite_number(created)
                    or (last_run is not None and not _finite_number(last_run))
                    or not isinstance(last_state, str) or last_state not in allowed_states
                    or (last_error is not None and (not isinstance(last_error, str) or len(last_error) > 500))
                    or (last_job_id is not None and (not isinstance(last_job_id, str) or len(last_job_id) > 64))):
                raise SchedulerError("Configuración de automatización no válida")
            if len(json.dumps(steps, ensure_ascii=False).encode("utf-8")) > self.MAX_SCHEDULE_BYTES:
                raise SchedulerError("Los pasos guardados superan el límite por automatización")
            for step in steps:
                try:
                    self.runtime._validate_step(step)
                except Exception:
                    raise SchedulerError("Un paso guardado ya no supera la validación del runtime") from None
        return data

    def _save(self):
        raw = json.dumps(self.items, ensure_ascii=False, indent=2).encode("utf-8")
        if len(raw) > self.MAX_FILE_BYTES:
            raise SchedulerError("El registro de automatizaciones alcanzó el límite de 16 MB")
        directory_fd = self._open_state_dir()
        temp_name = ".schedules-%d-%s.tmp" % (os.getpid(), uuid.uuid4().hex)
        fd = None
        try:
            os.fchmod(directory_fd, 0o700)
            fd = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                         getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0),
                         0o600, dir_fd=directory_fd)
            view = memoryview(raw)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise SchedulerError("No se pudo completar el registro de automatizaciones")
                view = view[written:]
            os.fsync(fd)
            os.close(fd)
            fd = None
            os.replace(temp_name, self.path.name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            os.fsync(directory_fd)
        except SchedulerError:
            raise
        except OSError:
            raise SchedulerError("No se pudo guardar el registro de automatizaciones de forma segura") from None
        finally:
            if fd is not None:
                os.close(fd)
            try:
                os.unlink(temp_name, dir_fd=directory_fd)
            except OSError:
                pass
            os.close(directory_fd)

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
        if len(json.dumps(clean, ensure_ascii=False).encode("utf-8")) > self.MAX_SCHEDULE_BYTES:
            raise SchedulerError("Los pasos superan el límite de 512 KiB por automatización")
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
            try:
                self._save()
            except Exception:
                self.items.pop(schedule_id, None)
                raise
            return self._public(item)

    @staticmethod
    def _public(item):
        return {key: value for key, value in item.items() if key != "steps"}

    def list(self):
        with self.lock:
            return [self._public(item) for item in sorted(self.items.values(), key=lambda x: x["created"])]

    def set_enabled(self, schedule_id, enabled):
        if type(enabled) is not bool:
            raise SchedulerError("enabled debe ser booleano")
        with self.lock:
            item = self.items.get(schedule_id)
            if not item:
                raise SchedulerError("Automatización no encontrada")
            previous = dict(item)
            self.runtime.audit.append({"type": "schedule.enabled" if enabled else "schedule.disabled", "id": schedule_id})
            item["enabled"] = bool(enabled)
            item["next_run"] = time.time() + item["interval_seconds"] if enabled else None
            item["last_state"] = "scheduled" if enabled else "disabled"
            item["last_error"] = None
            try:
                self._save()
            except Exception:
                item.clear()
                item.update(previous)
                raise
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
            try:
                self._save()
            except Exception:
                self.items[schedule_id] = item
                raise
            return {"removed": schedule_id}

    def tick(self, now=None):
        now = time.time() if now is None else float(now)
        if not _finite_number(now):
            raise SchedulerError("La fecha de ejecución no es válida")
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
