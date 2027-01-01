"""UMA Agent Runtime v4: ejecución local de trabajos auditables y aprobables.

Solo biblioteca estándar. No ejecuta shell=True ni acepta comandos como cadenas.
El transporte HTTP se implementa en agent_bridge.py.
"""
from __future__ import annotations

import hashlib
import heapq
import hmac
import json
import math
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from uma_audit import AuditError, HashChainAuditLog
from uma_backup_history import BackupHistory, BackupHistoryError

MAX_TEXT = 1_000_000
MAX_WORKSPACE_READ_BYTES = 262144
MAX_MUTABLE_FILE_BYTES = 16 * 1024 * 1024
MAX_STEPS = 32
MAX_OUTPUT = 64_000
MAX_PROCESS_OUTPUT = 2_000_000
MAX_EVENT_BYTES = 5_000_000
MAX_JOB_HISTORY = 500
MAX_JOBS_FILE_BYTES = 64 * 1024 * 1024
MAX_JOB_INPUT_BYTES = 2_000_000
MAX_JOB_LOGS = 50
MAX_AUDIT_DETAIL = 1024
MAX_STORED_RESULT_BYTES = 2048
MAX_TIMEOUT = 300
APPROVAL_TTL_SECONDS = 300
SECRET_PARTS = (".git", ".env", ".ssh", ".aws", ".config")
SECRET_NAMES = ("credentials", "id_rsa", "id_ed25519", ".pem", ".key", ".p12", ".pfx")


class AgentError(Exception):
    """Error seguro que puede mostrarse al agente."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def redact(value: str) -> str:
    value = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"(?i)((?:api[_-]?key|token|password|secret)\s*[:=]\s*)[^\s,;]+", r"\1[REDACTED]", value)
    return value[:MAX_OUTPUT]


def _finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(float(value))
    except (OverflowError, TypeError, ValueError):
        return False


def _compact_result(value):
    def compact(item, depth=0):
        if depth > 5:
            return "[nested value omitted]"
        if isinstance(item, str):
            return item if len(item) <= 1024 else item[:1024] + "…[truncated]"
        if isinstance(item, dict):
            return {str(key)[:80]: compact(val, depth + 1) for key, val in list(item.items())[:40]}
        if isinstance(item, (list, tuple)):
            return [compact(val, depth + 1) for val in item[:100]]
        if item is None or isinstance(item, (bool, int, float)):
            return item
        return str(item)[:1024]
    result = compact(value)
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) <= MAX_STORED_RESULT_BYTES:
        return result
    return {"truncated": True, "preview": encoded[:MAX_STORED_RESULT_BYTES - 128].decode("utf-8", "ignore")}


def _stop_process_group(pgid):
    """Clean up ordinary background children left by a completed exec step."""
    if os.name != "posix":
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except OSError:
        return
    time.sleep(0.05)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except OSError:
        pass


def _terminate_process(process, force=False):
    """Terminate the process group created for an approved exec step."""
    if process is None or process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL if force else signal.SIGTERM)
        elif force:
            process.kill()
        else:
            process.terminate()
    except ProcessLookupError:
        pass
    except OSError:
        try:
            process.kill() if force else process.terminate()
        except OSError:
            pass


class AgentRuntime:
    """Motor de trabajos con aprobación ligada a la huella exacta de cada paso."""

    def __init__(self, root, state, token, max_workers=2):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError("La carpeta del proyecto no existe")
        state_path = Path(state).expanduser()
        if state_path.name in ("", ".", "..") or state_path.is_symlink():
            raise AgentError("La carpeta de estado no puede ser raíz ni enlace simbólico")
        state_resolved = Path(os.path.abspath(os.fspath(state_path)))
        if (state_resolved == self.root or self.root in state_resolved.parents
                or state_resolved in self.root.parents):
            raise ValueError("El estado de UMA debe ser una carpeta privada separada del proyecto")
        state_fd = self._open_absolute_directory(state_resolved, create=True)
        try:
            state_info = os.fstat(state_fd)
            if not stat.S_ISDIR(state_info.st_mode):
                raise AgentError("La carpeta de estado no es un directorio")
            os.fchmod(state_fd, 0o700)
            os.fsync(state_fd)
        finally:
            os.close(state_fd)
        self.state = state_resolved
        if not token or len(token) < 24:
            raise ValueError("Configura un token aleatorio de al menos 24 caracteres")
        self.token_hash = hashlib.sha256(token.encode()).digest()
        self.backups = self.state / "agent-backups"
        self.backup_history_store = BackupHistory(self.root, self.state)
        self.jobs_file = self.state / "agent-jobs.json"
        self.events_file = self.state / "agent-events.jsonl"
        self.audit = HashChainAuditLog(self.state / "agent-audit.jsonl")
        self.kill_switch_file = self.state / "KILL_SWITCH"
        self.kill_switch_engaged = self.kill_switch_file.exists()
        self.lock = threading.RLock()
        self.max_workers = max(1, min(int(max_workers), 4))
        self.pool = threading.BoundedSemaphore(self.max_workers)
        self.cancel_requested = set()
        self.processes = {}
        self._recovery_count = 0
        self.jobs = self._load()
        if self._recovery_count:
            self._save()
            self.audit.append({"type": "runtime.jobs_recovered", "count": self._recovery_count})

    def authenticate(self, token):
        candidate = hashlib.sha256(str(token).encode()).digest()
        return hmac.compare_digest(candidate, self.token_hash)

    def _load(self):
        if not self.jobs_file.exists():
            return {}
        if self.jobs_file.is_symlink() or not self.jobs_file.is_file():
            raise AgentError("El registro local de trabajos no es un archivo regular")
        try:
            if self.jobs_file.stat().st_size > MAX_JOBS_FILE_BYTES:
                raise AgentError("El registro local de trabajos supera el límite de tamaño")
            data = json.loads(self.jobs_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError, RecursionError):
            raise AgentError("El registro local de trabajos está dañado o no se puede leer") from None
        if not isinstance(data, dict) or len(data) > MAX_JOB_HISTORY:
            raise AgentError("El registro local de trabajos no tiene una estructura válida")
        allowed_status = {"queued", "running", "approval_required", "completed", "failed", "cancelled"}
        loaded = {}
        for job_id, job in data.items():
            if (not isinstance(job_id, str) or len(job_id) != 24
                    or any(ch not in "0123456789abcdef" for ch in job_id)
                    or not isinstance(job, dict) or job.get("id") != job_id):
                raise AgentError("El registro local contiene un identificador de trabajo inválido")
            title = job.get("title")
            status = job.get("status")
            steps = job.get("steps")
            cursor = job.get("cursor")
            if (not isinstance(title, str) or not title.strip() or len(title) > 200
                    or not isinstance(status, str) or status not in allowed_status
                    or not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS
                    or type(cursor) is not int or not 0 <= cursor <= len(steps)
                    or not _finite_number(job.get("created")) or not _finite_number(job.get("updated"))
                    or not isinstance(job.get("results"), list) or len(job["results"]) > MAX_STEPS
                    or not isinstance(job.get("logs"), list)):
                raise AgentError("El registro local contiene un trabajo mal formado")
            old_results = job["results"]
            old_logs = job["logs"]
            job["results"] = [_compact_result(item) for item in old_results]
            clean_logs = []
            for item in old_logs[-MAX_JOB_LOGS:]:
                if isinstance(item, dict):
                    event_time = item.get("time")
                    clean_logs.append({
                        "time": event_time if _finite_number(event_time) else None,
                        "job_id": job_id,
                        "type": str(item.get("type", "event"))[:48],
                        "detail": redact(str(item.get("detail", "")))[:MAX_AUDIT_DETAIL],
                    })
            job["logs"] = clean_logs
            if job["results"] != old_results or job["logs"] != old_logs:
                self._recovery_count += 1
            if job.get("error") is not None:
                cleaned_error = redact(str(job["error"]))[:2048]
                if cleaned_error != job["error"]:
                    job["error"] = cleaned_error
                    self._recovery_count += 1
            if type(job.get("cancel_requested")) is not bool:
                job["cancel_requested"] = False
            invalid_step = False
            for step in steps:
                try:
                    self._validate_step(step)
                except (AgentError, TypeError, ValueError):
                    invalid_step = True
                    break
            if invalid_step:
                job["status"] = "failed"
                job["error"] = "Un paso guardado ya no supera la validación de seguridad"
                job.pop("approved", None)
                job["updated"] = time.time()
                self._recovery_count += 1
            elif status in {"queued", "running"}:
                # A worker is never resumed automatically after a service restart.
                job["status"] = "failed"
                job["error"] = "Trabajo interrumpido por reinicio; requiere revisión y reanudación humana"
                job["cancel_requested"] = False
                job.pop("approved", None)
                job["updated"] = time.time()
                self._recovery_count += 1
            else:
                job.pop("approved", None)
            loaded[job_id] = job
        return loaded

    def _save(self):
        # Serialize snapshots and use a unique temporary file per write. Workers
        # and cancellation can save concurrently, so a shared ".tmp" path is unsafe.
        with self.lock:
            raw = json.dumps(self.jobs, ensure_ascii=False, indent=2).encode("utf-8")
            if len(raw) > MAX_JOBS_FILE_BYTES:
                raise AgentError("El registro de trabajos alcanzó el límite de almacenamiento")
            descriptor, tmp_name = tempfile.mkstemp(
                prefix=".agent-jobs-", suffix=".tmp", dir=str(self.state)
            )
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.chmod(tmp_name, 0o600)
                os.replace(tmp_name, self.jobs_file)
                try:
                    directory_fd = os.open(str(self.state), os.O_RDONLY)
                    try:
                        os.fsync(directory_fd)
                    finally:
                        os.close(directory_fd)
                except OSError:
                    pass
            finally:
                try:
                    if os.path.exists(tmp_name):
                        os.unlink(tmp_name)
                except OSError:
                    pass

    def _event(self, job_id, kind, detail):
        item = {"time": time.time(), "job_id": job_id, "type": kind,
                "detail": redact(json.dumps(detail, ensure_ascii=False) if not isinstance(detail, str) else detail)[:MAX_AUDIT_DETAIL]}
        try:
            self.audit.append(item)
        except AuditError as exc:
            raise AgentError("Auditoría local no disponible; operación detenida: " + str(exc)) from None
        job = self.jobs.get(job_id)
        if job is not None:
            logs = job.setdefault("logs", [])
            logs.append(item)
            del logs[:-MAX_JOB_LOGS]
            self._save()
        try:
            with self.events_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
        except OSError:
            # The hash-chain audit is authoritative; this secondary feed is best-effort.
            pass
        try:
            if self.events_file.stat().st_size > MAX_EVENT_BYTES:
                rows = self.events_file.read_text(encoding="utf-8").splitlines()[-20000:]
                tmp = self.events_file.with_name(".agent-events-%d.tmp" % os.getpid())
                tmp.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
                os.chmod(tmp, 0o600)
                os.replace(tmp, self.events_file)
        except OSError:
            pass
        return item

    def events(self, after=0, limit=100):
        rows = []
        offset = max(0, int(after))
        maximum = max(1, min(int(limit), 500))
        if self.events_file.exists():
            with self.events_file.open(encoding="utf-8") as f:
                for i, line in enumerate(f):
                    if i < offset:
                        continue
                    if len(rows) >= maximum:
                        break
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        continue
        return {"events": rows, "next": offset + len(rows)}

    def _protected_name(self, name):
        low = name.lower()
        return low in SECRET_PARTS or low.startswith(".env") or any(low.endswith(x) for x in SECRET_NAMES)

    def path(self, relative):
        if not isinstance(relative, str) or not relative or len(relative) > 1024 or "\0" in relative or "\\" in relative:
            raise AgentError("Ruta no válida o demasiado larga")
        supplied = Path(relative)
        if supplied.is_absolute() or ".." in supplied.parts:
            raise AgentError("Ruta fuera del proyecto")
        # Reject symlinks in every existing path component, not only a final symlink.
        cursor = self.root
        for part in supplied.parts:
            if part in ("", "."):
                continue
            cursor = cursor / part
            try:
                if cursor.is_symlink():
                    raise AgentError("No se permiten enlaces simbólicos en rutas del agente")
            except OSError:
                raise AgentError("No se pudo verificar la ruta") from None
        p = (self.root / supplied).resolve()
        try:
            rel = p.relative_to(self.root)
        except ValueError:
            raise AgentError("Ruta fuera del proyecto") from None
        if any(self._protected_name(part) for part in rel.parts):
            raise AgentError("Ruta protegida")
        return p

    def _read_project_bytes(self, relative, max_bytes):
        """Lee un archivo regular con límite previo y lectura efectiva acotada."""
        self.path(relative)
        parts = [part for part in Path(relative).parts if part not in ("", ".")]
        if not parts:
            raise AgentError("La ruta no es un archivo")
        if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
                or os.open not in getattr(os, "supports_dir_fd", set())):
            raise AgentError("Este sistema no permite leer rutas de forma segura")
        base_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        nofollow = os.O_NOFOLLOW
        directory = os.O_DIRECTORY
        nonblock = getattr(os, "O_NONBLOCK", 0)
        fd = None
        try:
            dir_fd = self._open_absolute_directory(self.root)
            try:
                for part in parts[:-1]:
                    next_fd = os.open(part, base_flags | directory | nofollow, dir_fd=dir_fd)
                    os.close(dir_fd)
                    dir_fd = next_fd
                fd = os.open(parts[-1], base_flags | nofollow | nonblock, dir_fd=dir_fd)
            finally:
                os.close(dir_fd)
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise AgentError("La ruta no es un archivo regular")
            if info.st_size > max_bytes:
                raise AgentError("El archivo supera el límite permitido")
            chunks = []
            total = 0
            while total <= max_bytes:
                chunk = os.read(fd, min(65536, max_bytes + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
            if total > max_bytes:
                raise AgentError("El archivo supera el límite permitido")
            return b"".join(chunks)
        except AgentError:
            raise
        except (OSError, ValueError):
            raise AgentError("No se pudo abrir el archivo de forma segura") from None
        finally:
            if fd is not None:
                os.close(fd)

    def _secure_state_dir_fd(self, relative, create=False):
        """Abre un directorio dentro del estado mediante dirfd y sin symlinks."""
        if not isinstance(relative, str) or not relative or "\0" in relative or "\\" in relative:
            raise AgentError("Ruta de estado no válida")
        supplied = Path(relative)
        if supplied.is_absolute() or ".." in supplied.parts:
            raise AgentError("Ruta de estado fuera del directorio")
        if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
                or os.open not in getattr(os, "supports_dir_fd", set())
                or (create and os.mkdir not in getattr(os, "supports_dir_fd", set()))):
            raise AgentError("Este sistema no ofrece operaciones seguras en el estado")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        current = None
        try:
            current = self._open_absolute_directory(self.state)
            for part in supplied.parts:
                if part in ("", "."):
                    continue
                try:
                    nxt = os.open(part, flags, dir_fd=current)
                except FileNotFoundError:
                    if not create:
                        raise
                    try:
                        os.mkdir(part, 0o700, dir_fd=current)
                    except FileExistsError:
                        pass
                    nxt = os.open(part, flags, dir_fd=current)
                os.close(current)
                current = nxt
            result, current = current, None
            return result
        except AgentError:
            raise
        except OSError:
            raise AgentError("No se pudo abrir el directorio de estado de forma segura") from None
        finally:
            if current is not None:
                os.close(current)

    def _store_backup(self, name, data, relative_path=None, operation="legacy"):
        backup_fd = self._secure_state_dir_fd("agent-backups", create=True)
        backup_name = str(time.time_ns()) + "-" + secrets.token_hex(8) + "-blob.blob"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        fd = None
        created = False
        try:
            os.fchmod(backup_fd, 0o700)
            fd = os.open(backup_name, flags, 0o600, dir_fd=backup_fd)
            created = True
            view = memoryview(data)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise AgentError("No se pudo completar el respaldo del archivo")
                view = view[written:]
            os.fsync(fd)
            os.close(fd)
            fd = None
            os.fsync(backup_fd)
            try:
                self.backup_history_store.record(backup_name, relative_path, operation, bytes(data))
            except BackupHistoryError as exc:
                raise AgentError("No se pudieron registrar los metadatos del respaldo: " + str(exc)) from None
            created = False
            return self.backups / backup_name
        except AgentError:
            raise
        except OSError:
            raise AgentError("No se pudo guardar el respaldo de forma segura") from None
        finally:
            if fd is not None:
                os.close(fd)
            if created:
                try:
                    os.unlink(backup_name, dir_fd=backup_fd)
                except OSError:
                    pass
            os.close(backup_fd)

    def workspace_backup_history(self, relative_path, limit=20):
        try:
            target = self.path(relative_path)
            normalized = target.relative_to(self.root).as_posix()
            return self.backup_history_store.history(normalized, limit)
        except (AgentError, BackupHistoryError, ValueError):
            raise AgentError("No se pudo consultar el historial seguro de ese archivo") from None

    def workspace_recovery_catalog(self, limit=50, offset=0):
        try:
            return self.backup_history_store.catalog(limit, offset)
        except BackupHistoryError:
            raise AgentError("No se pudo consultar el catálogo seguro de recuperación") from None

    def workspace_retention_preview(self, keep_latest_per_path=5, older_than_days=30):
        try:
            return self.backup_history_store.retention_preview(
                keep_latest_per_path, older_than_days)
        except BackupHistoryError:
            raise AgentError("No se pudo calcular la vista previa segura de retención") from None

    def _validate_step(self, step):
        if not isinstance(step, dict):
            raise AgentError("Cada paso debe ser un objeto")
        op = step.get("op")
        allowed = {"list", "read", "search", "write", "mkdir", "delete", "restore", "exec"}
        if not isinstance(op, str) or op not in allowed:
            raise AgentError("Operación no permitida")
        path = step.get("path", ".")
        if op in {"list", "read", "search", "write", "mkdir", "delete", "restore"}:
            self.path(path)
        if op == "write":
            if not isinstance(step.get("text"), str) or len(step["text"]) > MAX_TEXT:
                raise AgentError("Contenido inválido o demasiado grande")
            expected = step.get("expected_sha256", "")
            if (not isinstance(expected, str)
                    or (expected and not re.fullmatch(r"[0-9a-f]{64}", expected))):
                raise AgentError("expected_sha256 debe ser una huella SHA-256 hexadecimal válida")
        if op == "restore":
            backup_id = step.get("backup_id")
            expected = step.get("expected_sha256", "")
            if not isinstance(backup_id, str) or not re.fullmatch(r"[0-9]+-[0-9a-f]{16}-.{1,255}", backup_id):
                raise AgentError("backup_id no es un identificador de versión válido")
            if (not isinstance(expected, str)
                    or (expected and not re.fullmatch(r"[0-9a-f]{64}", expected))):
                raise AgentError("expected_sha256 debe ser vacío o una huella SHA-256 válida")
        if op == "exec":
            argv = step.get("argv")
            if not isinstance(argv, list) or not argv or len(argv) > 64 or any(not isinstance(x, str) or len(x) > 4096 for x in argv):
                raise AgentError("exec requiere argv: lista de argumentos; no se admite shell")
            timeout = step.get("timeout", 60)
            if type(timeout) is not int or not 1 <= timeout <= MAX_TIMEOUT:
                raise AgentError("timeout debe estar entre 1 y 300 segundos")
        return op

    def submit(self, title, steps):
        if self.kill_switch_active():
            raise AgentError("Kill switch activo: el operador ha pausado la ejecución")
        if not isinstance(title, str) or not title.strip() or len(title) > 200:
            raise AgentError("Título inválido")
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
            raise AgentError("Un trabajo requiere entre 1 y 32 pasos")
        clean = []
        for step in steps:
            self._validate_step(step)
            clean.append(dict(step))
        if len(json.dumps(clean, ensure_ascii=False).encode("utf-8")) > MAX_JOB_INPUT_BYTES:
            raise AgentError("El contenido total del trabajo supera el límite de 2 MB")
        job_id = secrets.token_hex(12)
        with self.lock:
            active = sum(1 for item in self.jobs.values()
                         if item.get("status") in {"queued", "running", "approval_required"})
            if active >= 100:
                raise AgentError("La cola alcanzó su límite de 100 trabajos activos")
            self.jobs[job_id] = {"id": job_id, "title": title.strip(), "status": "queued",
                                 "created": time.time(), "updated": time.time(), "steps": clean,
                                 "cursor": 0, "results": [], "error": None,
                                 "logs": [], "cancel_requested": False}
            if len(self.jobs) > MAX_JOB_HISTORY:
                terminal = sorted((item for key, item in self.jobs.items()
                                   if key != job_id and item.get("status") in {"completed", "failed", "cancelled"}),
                                  key=lambda item: item.get("updated", 0))
                while len(self.jobs) > MAX_JOB_HISTORY and terminal:
                    expired = terminal.pop(0)
                    self.jobs.pop(expired.get("id"), None)
            try:
                self._event(job_id, "job.created", {"title": title, "steps": len(clean)})
            except (AgentError, OSError):
                self.jobs.pop(job_id, None)
                self._save()
                raise
        self._launch(job_id)
        return self.get(job_id)

    def _launch(self, job_id):
        thread = threading.Thread(target=self._worker, args=(job_id,), daemon=True)
        thread.start()

    def _worker(self, job_id):
        with self.pool:
            self._advance(job_id)

    def queue_stats(self):
        with self.lock:
            counts = {key: 0 for key in ("queued", "running", "approval_required", "completed", "failed", "cancelled")}
            for job in self.jobs.values():
                status = job.get("status")
                if status in counts:
                    counts[status] += 1
            return {"counts": counts, "active": counts["queued"] + counts["running"] + counts["approval_required"],
                    "max_active": 100, "max_workers": self.max_workers}

    def kill_switch_active(self):
        return bool(self.kill_switch_engaged or self.kill_switch_file.exists())

    def engage_kill_switch(self):
        """Block new jobs and terminate active processes even if disk/audit fails."""
        self.kill_switch_engaged = True
        persisted = False
        try:
            required = (os.open, os.rename, os.unlink)
            if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
                    or any(fn not in getattr(os, "supports_dir_fd", set()) for fn in required)):
                raise OSError("descriptor-relative file operations are unavailable")
            state_fd = os.open(
                str(self.state),
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
            )
            temp_name = ".kill-switch-" + secrets.token_hex(16) + ".tmp"
            temp_fd = None
            temp_created = False
            try:
                temp_fd = os.open(
                    temp_name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                    0o600,
                    dir_fd=state_fd,
                )
                temp_created = True
                payload = (json.dumps({"engaged": True, "time": time.time()}) + "\n").encode("utf-8")
                view = memoryview(payload)
                while view:
                    written = os.write(temp_fd, view)
                    if written <= 0:
                        raise OSError("short write")
                    view = view[written:]
                os.fsync(temp_fd)
                os.close(temp_fd)
                temp_fd = None
                os.rename(temp_name, self.kill_switch_file.name,
                          src_dir_fd=state_fd, dst_dir_fd=state_fd)
                os.fsync(state_fd)
                persisted = True
            finally:
                if temp_fd is not None:
                    os.close(temp_fd)
                if temp_created:
                    try:
                        os.unlink(temp_name, dir_fd=state_fd)
                    except FileNotFoundError:
                        pass
                os.close(state_fd)
        except OSError:
            # The in-memory switch remains engaged for this process lifetime.
            pass
        with self.lock:
            active = [(key, item) for key, item in self.jobs.items()
                      if item.get("status") in {"queued", "running", "approval_required"}]
            processes = [self.processes.get(key) for key, _ in active]
            queued_ids = []
            for job_id, job in active:
                if job.get("status") in {"queued", "approval_required"}:
                    job["status"] = "cancelled"
                    job["cancel_requested"] = False
                    job["updated"] = time.time()
                    self.cancel_requested.discard(job_id)
                    queued_ids.append(job_id)
                else:
                    self.cancel_requested.add(job_id)
                    job["cancel_requested"] = True
                    job["updated"] = time.time()
            try:
                self._save()
                state_saved = True
            except OSError:
                state_saved = False
        # Emergency termination is independent of state/audit writes.
        for process in processes:
            if process is not None:
                _terminate_process(process)
        for job_id in queued_ids:
            try:
                self._event(job_id, "job.cancelled", {"reason": "kill_switch"})
            except AgentError:
                pass
        try:
            self.audit.append({"type": "safety.kill_switch.engaged", "active_jobs": len(active)})
            audit_ok = True
        except AuditError:
            audit_ok = False
        return {"active": True, "cancellation_requests": len(active),
                "persisted": persisted, "state_saved": state_saved, "audit_recorded": audit_ok}

    def release_kill_switch(self):
        """Only the local operator API may call this after human confirmation."""
        if not self.kill_switch_active():
            return {"active": False, "changed": False}
        self.audit.verify()
        self.audit.append({"type": "safety.kill_switch.release_authorized"})
        try:
            self.kill_switch_file.unlink()
        except FileNotFoundError:
            pass
        self.kill_switch_engaged = False
        return {"active": False, "changed": True}

    def cancel(self, job_id):
        process = None
        immediate = False
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise AgentError("Trabajo no encontrado")
            if job.get("status") in {"completed", "failed", "cancelled"}:
                raise AgentError("El trabajo ya terminó")
            self.cancel_requested.add(job_id)
            job["cancel_requested"] = True
            job["updated"] = time.time()
            process = self.processes.get(job_id)
            if job.get("status") in {"queued", "approval_required"}:
                job["status"] = "cancelled"
                self.cancel_requested.discard(job_id)
                job["cancel_requested"] = False
                immediate = True
            # Terminate before persistence/audit so storage failure cannot prevent stop.
            if process is not None:
                _terminate_process(process)
            self._save()
            event_type = "job.cancelled" if immediate else "job.cancel_requested"
            detail = {"cursor": job.get("cursor", 0)}
        self._event(job_id, event_type, detail)
        return self.get(job_id)

    def resume(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise AgentError("Trabajo no encontrado")
            if job.get("status") not in {"failed", "cancelled"}:
                raise AgentError("Solo se pueden reanudar trabajos fallidos o cancelados")
            if job.get("cursor", 0) >= len(job.get("steps", [])):
                raise AgentError("No quedan pasos pendientes")
            previous_status = job["status"]
            previous_error = job.get("error")
            previous_cancel = job.get("cancel_requested", False)
            previous_approved = job.get("approved")
            self.cancel_requested.discard(job_id)
            job["cancel_requested"] = False
            job["error"] = None
            job.pop("approved", None)
            job["status"] = "queued"
            job["updated"] = time.time()
            try:
                self._event(job_id, "job.resumed", {"cursor": job["cursor"], "approval_reset": True})
            except (AgentError, OSError):
                job["status"] = previous_status
                job["cancel_requested"] = previous_cancel
                job["error"] = previous_error
                if previous_approved is not None:
                    job["approved"] = previous_approved
                self._save()
                raise
        self._launch(job_id)
        return self.get(job_id)

    def get(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise AgentError("Trabajo no encontrado")
            return json.loads(json.dumps(job))

    def list_jobs(self, limit=50):
        with self.lock:
            items = sorted(self.jobs.values(), key=lambda x: x.get("updated", 0), reverse=True)
            return [json.loads(json.dumps(item)) for item in items[:max(1, min(int(limit), 200))]]

    def _needs_approval(self, step):
        return step["op"] in {"write", "mkdir", "delete", "restore", "exec"}

    def _approval_fingerprint(self, job_id, step_index, step):
        payload = {
            "job_id": job_id,
            "project": str(self.root),
            "step_index": step_index,
            "step": step,
        }
        return sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode())

    def approve(self, job_id, step_index, fingerprint):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job["status"] != "approval_required":
                raise AgentError("No hay una aprobación pendiente")
            if type(step_index) is not int or step_index != job["cursor"]:
                raise AgentError("El paso pendiente ya cambió")
            step = job["steps"][step_index]
            expected = self._approval_fingerprint(job_id, step_index, step)
            if not hmac.compare_digest(expected, str(fingerprint)):
                raise AgentError("La aprobación no coincide con la operación exacta")
            approved_at = time.time()
            job["approved"] = {
                "index": step_index,
                "fingerprint": expected,
                "project_fingerprint": sha256(str(self.root).encode("utf-8")),
                "time": approved_at,
                "expires_at": approved_at + APPROVAL_TTL_SECONDS,
            }
            job["status"] = "queued"
            job["updated"] = time.time()
            try:
                self._event(job_id, "step.approved", {"index": step_index, "op": step["op"]})
            except (AgentError, OSError):
                job.pop("approved", None)
                job["status"] = "approval_required"
                self._save()
                raise
        self._launch(job_id)
        return self.get(job_id)

    def pending_approval(self, job_id):
        job = self.get(job_id)
        if job["status"] != "approval_required":
            return None
        step = job["steps"][job["cursor"]]
        return {"index": job["cursor"], "step": step,
                "fingerprint": self._approval_fingerprint(job_id, job["cursor"], step),
                "expires_in_seconds": APPROVAL_TTL_SECONDS}

    def _advance(self, job_id):
        while True:
            with self.lock:
                job = self.jobs[job_id]
                if job["status"] in {"completed", "failed", "cancelled", "approval_required", "running"}:
                    return
                if self.kill_switch_active():
                    job["status"] = "cancelled"
                    job["error"] = "Kill switch activado por el operador"
                    job["updated"] = time.time()
                    self._save()
                    self._event(job_id, "job.cancelled", {"reason": "kill_switch"})
                    return
                if job_id in self.cancel_requested or job.get("cancel_requested"):
                    job["status"] = "cancelled"
                    job["cancel_requested"] = False
                    self.cancel_requested.discard(job_id)
                    job["updated"] = time.time()
                    self._save()
                    self._event(job_id, "job.cancelled", {"cursor": job.get("cursor", 0)})
                    return
                if job["cursor"] >= len(job["steps"]):
                    job["status"] = "completed"
                    job["updated"] = time.time()
                    self._save()
                    self._event(job_id, "job.completed", {"steps": len(job["steps"])})
                    return
                index = job["cursor"]
                step = job["steps"][index]
                if self._needs_approval(step):
                    approved = job.get("approved")
                    fp = self._approval_fingerprint(job_id, index, step)
                    approval_valid = bool(
                        isinstance(approved, dict)
                        and approved.get("index") == index
                        and isinstance(approved.get("fingerprint"), str)
                        and hmac.compare_digest(approved["fingerprint"], fp)
                        and isinstance(approved.get("project_fingerprint"), str)
                        and hmac.compare_digest(approved["project_fingerprint"],
                                                sha256(str(self.root).encode("utf-8")))
                        and type(approved.get("expires_at")) in (int, float)
                        and approved["expires_at"] > time.time()
                    )
                    if not approval_valid:
                        job.pop("approved", None)
                        job["status"] = "approval_required"
                        job["updated"] = time.time()
                        self._save()
                        self._event(job_id, "approval.required", {"index": index, "op": step["op"], "fingerprint": fp})
                        return
                    job.pop("approved", None)
                try:
                    self._event(job_id, "step.started", {"index": index, "op": step["op"]})
                except (AgentError, OSError):
                    # Do not execute a step if its start cannot be audited or persisted.
                    job["status"] = "failed"
                    job["error"] = "Auditoría local no disponible; paso no ejecutado"
                    job["updated"] = time.time()
                    self._save()
                    return
                job["status"] = "running"
                job["updated"] = time.time()
                self._save()
            try:
                result = self._execute(step, job_id=job_id)
                with self.lock:
                    job = self.jobs[job_id]
                    job["results"].append({"index": index, "op": step["op"], "result": _compact_result(result)})
                    job["cursor"] += 1
                    job["updated"] = time.time()
                    self._save()
                    self._event(job_id, "step.completed", {"index": index, "op": step["op"], "result": result})
                    if job_id in self.cancel_requested or job.get("cancel_requested"):
                        job["status"] = "cancelled"
                        job["cancel_requested"] = False
                        self.cancel_requested.discard(job_id)
                        self._save()
                        self._event(job_id, "job.cancelled", {"cursor": job["cursor"], "completed_step": index})
                        return
                    job["status"] = "queued"
                    self._save()
            except Exception as exc:
                with self.lock:
                    job = self.jobs[job_id]
                    cancelled = job_id in self.cancel_requested or job.get("cancel_requested")
                    job["status"] = "cancelled" if cancelled else "failed"
                    job["cancel_requested"] = False
                    self.cancel_requested.discard(job_id)
                    job["error"] = None if cancelled else redact(str(exc))
                    job["updated"] = time.time()
                    self._save()
                    try:
                        self._event(job_id, "job.cancelled" if cancelled else "step.failed",
                                    {"index": index, "error": job["error"] or "cancelled"})
                    except AgentError:
                        # The audit chain may already be damaged (for example, during
                        # emergency cancellation). Keep the job stopped without leaking
                        # an unhandled exception from the worker thread.
                        pass
                return

    def workspace_list(self, relative="."):
        """Lista hasta 300 metadatos sin acumular un directorio completo en memoria."""
        base = self.path(relative)
        if not base.is_dir():
            raise AgentError("La ruta no es un directorio")

        def candidate_entries():
            for item in base.iterdir():
                if self._protected_name(item.name) or item.is_symlink():
                    continue
                rel = str(item.relative_to(self.root))
                try:
                    safe = self.path(rel)
                    info = safe.stat()
                except (OSError, AgentError):
                    continue
                is_dir = safe.is_dir()
                is_file = safe.is_file()
                if not (is_dir or is_file):
                    continue
                yield {
                    "name": item.name,
                    "type": "directory" if is_dir else "file",
                    "size": info.st_size if is_file else None,
                    "modified": info.st_mtime,
                    "readable": bool(is_file and info.st_size <= MAX_WORKSPACE_READ_BYTES),
                }

        entries = heapq.nsmallest(
            300, candidate_entries(),
            key=lambda row: (row["type"] != "directory", row["name"].lower())
        )
        return {"path": "." if str(base) == str(self.root) else str(base.relative_to(self.root)),
                "entries": entries}

    def workspace_read(self, relative):
        """Lee únicamente archivos de texto pequeños dentro del proyecto."""
        target = self.path(relative)
        data = self._read_project_bytes(relative, MAX_WORKSPACE_READ_BYTES)
        if b"\0" in data:
            raise AgentError("No se permite leer archivos binarios")
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            raise AgentError("El archivo no contiene texto UTF-8 válido") from None
        return {"path": str(target.relative_to(self.root)), "content": content,
                "size": len(data), "sha256": sha256(data)}

    @staticmethod
    def _open_absolute_directory(path, create=False):
        """Open absolute directories without following symlinks.

        POSIX hosts traverse from '/'. Android/Termux may deny opening '/',
        in which case only the exact Termux app-private files directory is
        accepted as an anchor. All descendants use descriptor-relative
        O_NOFOLLOW traversal.
        """
        absolute = Path(os.path.abspath(os.fspath(path)))
        if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
                or os.open not in getattr(os, "supports_dir_fd", set())
                or (create and os.mkdir not in getattr(os, "supports_dir_fd", set()))):
            raise AgentError("Este sistema no ofrece apertura segura de directorios")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        parts = absolute.parts
        try:
            current = os.open(os.path.sep, flags)
            remaining = parts[1:]
        except PermissionError:
            # Android applications cannot open '/' under their app sandbox.
            # The embedding host may provide its own private files directory;
            # only descendants of that exact anchor are accepted.
            android_anchor = os.environ.get("UMA_ANDROID_PRIVATE_ROOT", "")
            if android_anchor:
                anchor = Path(os.path.abspath(android_anchor))
                try:
                    relative = absolute.relative_to(anchor)
                except ValueError:
                    raise AgentError("La ruta no está dentro del directorio privado autorizado") from None
                if not anchor.is_absolute() or ".." in relative.parts:
                    raise AgentError("Ancla privada Android no válida")
                try:
                    current = os.open(str(anchor), flags)
                except OSError:
                    raise AgentError("No se pudo abrir el directorio privado Android") from None
                remaining = relative.parts
            elif (len(parts) >= 5 and parts[1:5] == ("data", "data", "com.termux", "files")):
                current = os.open("/data/data/com.termux/files", flags)
                remaining = parts[5:]
            else:
                raise AgentError("La ruta no está dentro de un directorio privado autorizado")
        try:
            for part in remaining:
                if part in ("", ".", ".."):
                    raise AgentError("Ruta de directorio no válida")
                try:
                    nxt = os.open(part, flags, dir_fd=current)
                except FileNotFoundError:
                    if not create:
                        raise
                    try:
                        os.mkdir(part, 0o700, dir_fd=current)
                    except FileExistsError:
                        pass
                    nxt = os.open(part, flags, dir_fd=current)
                os.close(current)
                current = nxt
            result, current = current, None
            return result
        except AgentError:
            raise
        except OSError:
            raise AgentError("No se pudo abrir el directorio de forma segura") from None
        finally:
            if current is not None:
                os.close(current)

    def _secure_dir_fd(self, relative, create=False):
        """Abre el directorio bajo root mediante descriptores y sin seguir symlinks."""
        if (not isinstance(relative, str) or not relative or len(relative) > 1024
                or "\\0" in relative or "\\" in relative):
            raise AgentError("Ruta no válida")
        supplied = Path(relative)
        if supplied.is_absolute() or ".." in supplied.parts:
            raise AgentError("Ruta fuera del proyecto")
        parts = [part for part in supplied.parts if part not in ("", ".")]
        required = (os.open, os.mkdir) if create else (os.open,)
        if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
                or any(fn not in getattr(os, "supports_dir_fd", set()) for fn in required)):
            raise AgentError("Este sistema no ofrece operaciones de ruta seguras")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        current = None
        try:
            current = self._open_absolute_directory(self.root)
            for part in parts:
                try:
                    nxt = os.open(part, flags, dir_fd=current)
                except FileNotFoundError:
                    if not create:
                        raise
                    try:
                        os.mkdir(part, 0o700, dir_fd=current)
                    except FileExistsError:
                        pass
                    nxt = os.open(part, flags, dir_fd=current)
                os.close(current)
                current = nxt
            result, current = current, None
            return result
        except AgentError:
            raise
        except OSError:
            raise AgentError("No se pudo abrir el directorio de forma segura") from None
        finally:
            if current is not None:
                os.close(current)

    @staticmethod
    def _read_fd_limited(fd, limit):
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise AgentError("La ruta no es un archivo regular")
        if info.st_size > limit:
            raise AgentError("El archivo supera el límite permitido")
        chunks, total = [], 0
        while total <= limit:
            chunk = os.read(fd, min(65536, limit + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total > limit:
            raise AgentError("El archivo supera el límite permitido")
        return b"".join(chunks)

    def _write_project_file(self, relative, content, expected):
        parts = [part for part in Path(relative).parts if part not in ("", ".")]
        if not parts:
            raise AgentError("La ruta no es un archivo")
        if (os.rename not in getattr(os, "supports_dir_fd", set())
                or os.unlink not in getattr(os, "supports_dir_fd", set())):
            raise AgentError("Este sistema no ofrece reemplazo atómico seguro")
        parent_fd = self._secure_dir_fd(str(Path(*parts[:-1])) if len(parts) > 1 else ".", create=True)
        name = parts[-1]
        temp_name = ".uma-" + secrets.token_hex(16)
        temp_fd = None
        exists = False
        try:
            try:
                old_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
            except FileNotFoundError:
                previous = None
            else:
                try:
                    previous = self._read_fd_limited(old_fd, MAX_MUTABLE_FILE_BYTES)
                finally:
                    os.close(old_fd)
            exists = previous is not None
            if exists:
                digest = sha256(previous)
                if not expected or not hmac.compare_digest(digest, expected):
                    raise AgentError("El archivo cambió; vuelve a leerlo antes de sobrescribir")
                self._store_backup(name, previous, str(Path(relative).as_posix()), "overwrite")
            elif expected:
                raise AgentError("El archivo no existe; retira expected_sha256")
            temp_fd = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent_fd)
            view = memoryview(content)
            while view:
                written = os.write(temp_fd, view)
                if written <= 0:
                    raise AgentError("No se pudo escribir el archivo completo")
                view = view[written:]
            os.fsync(temp_fd)
            os.close(temp_fd)
            temp_fd = None
            if os.rename not in getattr(os, "supports_dir_fd", set()):
                raise AgentError("Este sistema no ofrece reemplazo atómico seguro")
            os.rename(temp_name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            os.fsync(parent_fd)
            return exists
        except AgentError:
            raise
        except OSError:
            raise AgentError("No se pudo guardar el archivo de forma segura") from None
        finally:
            if temp_fd is not None:
                os.close(temp_fd)
            try:
                os.unlink(temp_name, dir_fd=parent_fd)
            except OSError:
                pass
            os.close(parent_fd)

    def _delete_project_file(self, relative):
        parts = [part for part in Path(relative).parts if part not in ("", ".")]
        if not parts:
            raise AgentError("La ruta no es un archivo")
        if os.rename not in getattr(os, "supports_dir_fd", set()) or os.unlink not in getattr(os, "supports_dir_fd", set()):
            raise AgentError("Este sistema no ofrece eliminación segura por descriptor")
        parent_fd = self._secure_dir_fd(str(Path(*parts[:-1])) if len(parts) > 1 else ".")
        name = parts[-1]
        tombstone = ".uma-delete-" + secrets.token_hex(16)
        moved = False
        try:
            os.rename(name, tombstone, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            moved = True
            fd = os.open(tombstone, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
            try:
                previous = self._read_fd_limited(fd, MAX_MUTABLE_FILE_BYTES)
            finally:
                os.close(fd)
            backup = self._store_backup(name, previous, str(Path(relative).as_posix()), "delete")
            os.unlink(tombstone, dir_fd=parent_fd)
            moved = False
            os.fsync(parent_fd)
            return backup.name
        except AgentError:
            raise
        except OSError:
            raise AgentError("No se pudo eliminar el archivo de forma segura") from None
        finally:
            if moved:
                try:
                    os.rename(tombstone, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
                except OSError:
                    pass
            os.close(parent_fd)

    def _execute(self, step, job_id=None):
        op = step["op"]
        if op == "list":
            p = self.path(step.get("path", "."))
            return heapq.nsmallest(500,
                                   (x.name + ("/" if x.is_dir() else "") for x in p.iterdir()
                                    if not self._protected_name(x.name) and not x.is_symlink()))
        if op == "read":
            data = self._read_project_bytes(step["path"], MAX_TEXT)
            if b"\0" in data:
                raise AgentError("Archivo binario")
            return {"text": data.decode("utf-8", "replace"), "sha256": sha256(data)}
        if op == "search":
            needle = step.get("query")
            if not isinstance(needle, str) or not needle:
                raise AgentError("Falta query")
            found = []
            base = self.path(step.get("path", "."))
            scanned = 0
            total_bytes = 0
            for p in base.rglob("*"):
                if len(found) >= 100 or scanned >= 5000 or total_bytes >= 16 * 1024 * 1024:
                    break
                scanned += 1
                if not p.is_file() or p.is_symlink():
                    continue
                try:
                    relative = str(p.relative_to(self.root))
                    remaining = 16 * 1024 * 1024 - total_bytes
                    data = self._read_project_bytes(relative, min(256_000, remaining))
                    total_bytes += len(data)
                    if b"\0" not in data and needle.lower() in data.decode("utf-8").lower():
                        found.append(relative)
                except (OSError, UnicodeError, AgentError):
                    continue
            return found
        if op == "restore":
            relative = step["path"]
            target = self.path(relative)
            parent = target.parent
            if not parent.is_dir() or parent.is_symlink():
                raise AgentError("La carpeta de destino debe existir y ser segura")
            try:
                restored, metadata = self.backup_history_store.restore_data(
                    step["backup_id"], str(target.relative_to(self.root).as_posix()))
            except BackupHistoryError as exc:
                raise AgentError("No se pudo verificar la versión solicitada: " + str(exc)) from None
            expected = step.get("expected_sha256", "")
            existed = self._write_project_file(relative, restored, expected)
            return {"path": str(target.relative_to(self.root)), "sha256": sha256(restored),
                    "restored_backup_id": step["backup_id"], "restored_created": metadata["created"],
                    "previous_file_backed_up": existed}
        if op == "write":
            self.path(step["path"])
            written = step["text"].encode("utf-8")
            exists = self._write_project_file(step["path"], written, step.get("expected_sha256", ""))
            return {"path": str(self.path(step["path"]).relative_to(self.root)),
                    "sha256": sha256(written), "backup": exists}
        if op == "mkdir":
            self.path(step["path"])
            fd = self._secure_dir_fd(step["path"], create=True)
            os.close(fd)
            return "directorio creado"
        if op == "delete":
            p = self.path(step["path"])
            backup_name = self._delete_project_file(step["path"])
            return {"deleted": str(p.relative_to(self.root)), "backup": backup_name}
        if op == "exec":
            cwd = self.path(step.get("cwd", "."))
            if not cwd.is_dir():
                raise AgentError("cwd no es un directorio")
            env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""),
                   "LANG": os.environ.get("LANG", "C.UTF-8"), "TMPDIR": os.environ.get("TMPDIR", "/tmp")}
            process = subprocess.Popen(step["argv"], cwd=cwd, env=env, shell=False,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
                                       start_new_session=(os.name == "posix"))
            if job_id:
                with self.lock:
                    self.processes[job_id] = process
            output_lock = threading.Lock()
            output_size = [0]
            captured = {"stdout": bytearray(), "stderr": bytearray()}
            overflow = threading.Event()

            def drain(label, stream):
                while True:
                    chunk = stream.read(8192)
                    if not chunk:
                        break
                    with output_lock:
                        remaining = MAX_PROCESS_OUTPUT - output_size[0]
                        if remaining > 0:
                            kept = chunk[:remaining]
                            captured[label].extend(kept)
                            output_size[0] += len(kept)
                        if len(chunk) > remaining:
                            overflow.set()
                    if overflow.is_set():
                        try:
                            _terminate_process(process, force=True)
                        except OSError:
                            pass
                        break

            readers = [
                threading.Thread(target=drain, args=("stdout", process.stdout), daemon=True),
                threading.Thread(target=drain, args=("stderr", process.stderr), daemon=True),
            ]
            for reader in readers:
                reader.start()
            deadline = time.monotonic() + step.get("timeout", 60)
            cancelled = False
            timed_out = False
            try:
                while process.poll() is None:
                    if job_id and job_id in self.cancel_requested:
                        cancelled = True
                        _terminate_process(process)
                        try:
                            process.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            _terminate_process(process, force=True)
                            process.wait()
                        break
                    if overflow.is_set():
                        _terminate_process(process, force=True)
                        process.wait()
                        break
                    if time.monotonic() >= deadline:
                        timed_out = True
                        _terminate_process(process, force=True)
                        process.wait()
                        break
                    time.sleep(0.03)
                if process.poll() is None:
                    process.wait()
                # Approved exec steps are one-shot; do not leave ordinary background
                # children running after the parent command has exited.
                _stop_process_group(process.pid)
                for reader in readers:
                    reader.join(timeout=2)
                if cancelled:
                    raise AgentError("Trabajo cancelado por el operador")
                if timed_out:
                    raise AgentError("El proceso superó el tiempo límite")
                if overflow.is_set():
                    raise AgentError("El proceso superó el límite combinado de salida")
                stdout = bytes(captured["stdout"][-MAX_OUTPUT:]).decode("utf-8", "replace")
                stderr = bytes(captured["stderr"][-MAX_OUTPUT:]).decode("utf-8", "replace")
            finally:
                for stream in (process.stdout, process.stderr):
                    if stream:
                        stream.close()
                if job_id:
                    with self.lock:
                        self.processes.pop(job_id, None)
            return {"exit_code": process.returncode, "stdout": redact(stdout), "stderr": redact(stderr)}
        raise AgentError("Operación no implementada")
