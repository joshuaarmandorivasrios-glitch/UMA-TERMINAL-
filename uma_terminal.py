"""Gestor de pseudo-terminales locales para UMA.

Las sesiones PTY pertenecen al operador local. Se guardan metadatos mínimos
(etiqueta, fechas y estado), nunca comandos, salida, tokens ni variables de entorno.
"""
from __future__ import annotations

import base64
import errno
import fcntl
import json
import os
import pty
import select
import shutil
import signal
import stat
import struct
import subprocess
import threading
import time
import uuid
from pathlib import Path

from agent_runtime import AgentRuntime, AgentError

MAX_SESSIONS = 8
DEFAULT_SESSIONS = 6
MAX_BUFFER = 256 * 1024
MAX_READ = 32 * 1024
MAX_INPUT = 16 * 1024
MAX_TITLE = 48
MAX_HISTORY = 20
MAX_METADATA_BYTES = 1024 * 1024


class TerminalError(Exception):
    pass


class TerminalManager:
    def __init__(self, workspace, max_sessions=DEFAULT_SESSIONS, state_dir=None, project_registry=None):
        self.workspace = Path(workspace).expanduser().resolve()
        self.project_registry = project_registry
        if not self.workspace.is_dir():
            raise ValueError("El espacio de trabajo de la terminal no existe")
        self.max_sessions = max(1, min(int(max_sessions), MAX_SESSIONS))
        self.sessions = {}
        self.lock = threading.RLock()
        self.closed = False
        raw_state = Path(state_dir).expanduser() if state_dir else Path.home() / ".uma" / "terminal"
        self.state_dir = Path(os.path.abspath(os.fspath(raw_state)))
        self.metadata_file = self.state_dir / "sessions.json"
        self.history = self._load_metadata()

    def _load_metadata(self):
        try:
            directory_fd = AgentRuntime._open_absolute_directory(self.state_dir, create=True)
        except (AgentError, OSError):
            raise TerminalError("La carpeta de estado de terminal no es segura") from None
        try:
            info = os.fstat(directory_fd)
            if not stat.S_ISDIR(info.st_mode):
                raise TerminalError("La carpeta de estado de terminal no es un directorio")
            os.fchmod(directory_fd, 0o700)
            flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open("sessions.json", flags, dir_fd=directory_fd)
            except FileNotFoundError:
                rows = []
            except OSError:
                raise TerminalError("El historial de terminal no se puede abrir de forma segura") from None
            else:
                try:
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_METADATA_BYTES:
                        raise TerminalError("El historial de terminal no es regular o supera el límite")
                    os.fchmod(fd, 0o600)
                    chunks = []
                    total = 0
                    while total <= MAX_METADATA_BYTES:
                        chunk = os.read(fd, min(65536, MAX_METADATA_BYTES + 1 - total))
                        if not chunk:
                            break
                        chunks.append(chunk)
                        total += len(chunk)
                    if total > MAX_METADATA_BYTES:
                        raise TerminalError("El historial de terminal supera el límite")
                    try:
                        raw = json.loads(b"".join(chunks).decode("utf-8"))
                    except (ValueError, UnicodeError, RecursionError):
                        raise TerminalError("El historial de terminal está dañado; se conserva sin sobrescribir") from None
                    if not isinstance(raw, dict) or not isinstance(raw.get("sessions", []), list):
                        raise TerminalError("El historial de terminal tiene una estructura inválida; se conserva sin sobrescribir")
                    rows = raw.get("sessions", [])
                finally:
                    os.close(fd)
        finally:
            os.close(directory_fd)
        clean = []
        for item in rows:
            if not isinstance(item, dict):
                continue
            sid, title = item.get("id"), item.get("title")
            if not isinstance(sid, str) or len(sid) != 32 or not isinstance(title, str):
                continue
            clean.append({
                "id": sid, "title": title[:MAX_TITLE],
                "created": item.get("created") if isinstance(item.get("created"), (int, float)) else time.time(),
                "updated": item.get("updated") if isinstance(item.get("updated"), (int, float)) else time.time(),
                "status": "interrupted" if item.get("status") == "running" else str(item.get("status", "closed"))[:16],
                "project_id": item.get("project_id") if isinstance(item.get("project_id"), str) else None,
                "project_name": item.get("project_name")[:48] if isinstance(item.get("project_name"), str) else None,
            })
        return clean[-MAX_HISTORY:]

    def _save_metadata(self):
        payload = json.dumps({"version": 1, "sessions": self.history[-MAX_HISTORY:]},
                             ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            directory_fd = AgentRuntime._open_absolute_directory(self.state_dir, create=True)
        except (AgentError, OSError):
            raise TerminalError("La carpeta de estado de terminal dejó de ser segura") from None
        temp_name = ".sessions-%d-%s.tmp" % (os.getpid(), uuid.uuid4().hex)
        fd = None
        try:
            info = os.fstat(directory_fd)
            if not stat.S_ISDIR(info.st_mode):
                raise TerminalError("La carpeta de estado de terminal dejó de ser segura")
            os.fchmod(directory_fd, 0o700)
            fd = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                         0o600, dir_fd=directory_fd)
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise TerminalError("No se pudo guardar el historial de terminal")
                view = view[written:]
            os.fsync(fd)
            os.close(fd)
            fd = None
            os.replace(temp_name, "sessions.json", src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            os.fsync(directory_fd)
        except TerminalError:
            raise
        except OSError:
            raise TerminalError("No se pudo guardar el historial de terminal de forma segura") from None
        finally:
            if fd is not None:
                os.close(fd)
            try:
                os.unlink(temp_name, dir_fd=directory_fd)
            except OSError:
                pass
            os.close(directory_fd)

    @staticmethod
    def _clean_title(value, fallback="Terminal"):
        if not isinstance(value, str):
            raise TerminalError("Nombre de sesión no válido")
        title = " ".join(value.split()).strip()
        if not title or len(title) > MAX_TITLE or any(ord(ch) < 32 for ch in title):
            raise TerminalError("El nombre debe tener entre 1 y 48 caracteres")
        return title

    def _record(self, session):
        return {
            "id": session["id"], "title": session["title"],
            "created": session["created"], "updated": session["updated"],
            "status": self.describe(session)["status"],
            "project_id": session.get("project_id"),
            "project_name": session.get("project_name"),
        }

    def _upsert_record(self, record):
        self.history = [item for item in self.history if item["id"] != record["id"]]
        self.history.append(record)
        self.history = self.history[-MAX_HISTORY:]
        self._save_metadata()

    def _shell(self):
        candidate = os.environ.get("SHELL") or shutil.which("bash") or shutil.which("sh")
        if not candidate or not Path(candidate).is_file():
            raise TerminalError("No se encontró una shell local compatible")
        return candidate

    def create(self, rows=24, cols=80, title=None, project_id=None):
        project = None
        if project_id is not None:
            if self.project_registry is None:
                raise TerminalError("El registro de proyectos no está disponible")
            try:
                project = self.project_registry.get(project_id)
            except Exception as exc:
                raise TerminalError(str(exc)) from None
        cwd = Path(project["path"]) if project else self.workspace
        with self.lock:
            if self.closed:
                raise TerminalError("La terminal está cerrada")
            active = [s for s in self.sessions.values() if s["process"].poll() is None]
            if len(active) >= self.max_sessions:
                raise TerminalError("Límite alcanzado: máximo de %d terminales activas" % self.max_sessions)
            if title is None:
                used = {s["title"] for s in self.sessions.values()}
                used.update(item["title"] for item in self.history)
                number = 1
                while "Terminal %d" % number in used:
                    number += 1
                title = "Terminal %d" % number
            title = self._clean_title(title)
            master, slave = pty.openpty()
            proc = None
            try:
                self.resize_fd(slave, rows, cols)
                shell = self._shell()
                env = os.environ.copy()
                env.update({"TERM": "xterm-256color", "COLORTERM": "truecolor"})
                proc = subprocess.Popen(
                    [shell, "-i"], cwd=str(cwd), env=env,
                    stdin=slave, stdout=slave, stderr=slave,
                    close_fds=True, start_new_session=True,
                )
                os.set_blocking(master, False)
            except Exception:
                if proc is not None and proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        pass
                try:
                    os.close(master)
                except OSError:
                    pass
                raise
            finally:
                try:
                    os.close(slave)
                except OSError:
                    pass
            now = time.time()
            sid = uuid.uuid4().hex
            session = {
                "id": sid, "title": title, "process": proc, "fd": master,
                "buffer": bytearray(), "base": 0, "created": now,
                "updated": now, "status": "running", "reader": None,
                "project_id": project["id"] if project else None,
                "project_name": project["name"] if project else None,
            }
            self.sessions[sid] = session
            try:
                self._upsert_record(self._record(session))
                reader = threading.Thread(target=self._read_loop, args=(sid,), daemon=True)
                session["reader"] = reader
                reader.start()
            except Exception:
                self.sessions.pop(sid, None)
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        pass
                if session["fd"] >= 0:
                    try:
                        os.close(session["fd"])
                    except OSError:
                        pass
                    session["fd"] = -1
                raise TerminalError("No se pudo guardar el historial local; la sesión no se inició") from None
            return self.describe(session)

    @staticmethod
    def resize_fd(fd, rows, cols):
        import termios
        rows = max(5, min(int(rows), 100))
        cols = max(20, min(int(cols), 240))
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def _read_loop(self, sid):
        while True:
            with self.lock:
                session = self.sessions.get(sid)
                if not session:
                    return
                fd, proc = session["fd"], session["process"]
            try:
                ready, _, _ = select.select([fd], [], [], 0.2)
                if ready:
                    try:
                        chunk = os.read(fd, 16384)
                    except OSError as exc:
                        if exc.errno in (errno.EIO, errno.EBADF):
                            chunk = b""
                        else:
                            raise
                    if not chunk:
                        break
                    with self.lock:
                        current = self.sessions.get(sid)
                        if current:
                            current["buffer"].extend(chunk)
                            overflow = len(current["buffer"]) - MAX_BUFFER
                            if overflow > 0:
                                del current["buffer"][:overflow]
                                current["base"] += overflow
                            current["updated"] = time.time()
                if proc.poll() is not None and not ready:
                    break
            except (OSError, ValueError):
                break
        with self.lock:
            current = self.sessions.get(sid)
            if current:
                current["status"] = "exited"
                current["updated"] = time.time()
                if current["fd"] >= 0:
                    try:
                        os.close(current["fd"])
                    except OSError:
                        pass
                    current["fd"] = -1
                self._upsert_record(self._record(current))

    @staticmethod
    def describe(session):
        proc = session["process"]
        return {
            "id": session["id"], "title": session["title"],
            "status": "running" if proc.poll() is None else "exited",
            "created": session["created"], "updated": session["updated"],
            "project_id": session.get("project_id"),
            "project_name": session.get("project_name"),
        }

    def list_sessions(self):
        with self.lock:
            live = {sid: self._record(session) for sid, session in self.sessions.items()}
            rows = {item["id"]: item for item in self.history}
            rows.update(live)
            result = sorted(rows.values(), key=lambda item: item["created"], reverse=True)
            return {"sessions": result[:MAX_HISTORY], "active_limit": self.max_sessions}

    def _get(self, sid):
        if not isinstance(sid, str) or len(sid) != 32:
            raise TerminalError("Sesión no válida")
        session = self.sessions.get(sid)
        if not session:
            raise TerminalError("Sesión no encontrada o interrumpida")
        return session

    def read(self, sid, after=0):
        with self.lock:
            session = self._get(sid)
            try:
                cursor = max(0, int(after))
            except (TypeError, ValueError):
                raise TerminalError("Cursor no válido") from None
            base = session["base"]
            end = base + len(session["buffer"])
            truncated = cursor < base
            # A cursor supplied by a stale or malformed client must never
            # advance beyond the bytes currently available in this session.
            cursor = min(max(cursor, base), end)
            start = cursor - base
            data = bytes(session["buffer"][start:start + MAX_READ])
            return {
                "id": sid, "status": self.describe(session)["status"],
                "data": base64.b64encode(data).decode("ascii"),
                "offset": cursor + len(data), "truncated": truncated,
            }

    def write(self, sid, data):
        if not isinstance(data, str) or not data or len(data.encode("utf-8")) > MAX_INPUT:
            raise TerminalError("Entrada vacía, no válida o demasiado grande")
        with self.lock:
            session = self._get(sid)
            if session["process"].poll() is not None or session["fd"] < 0:
                raise TerminalError("La sesión ya terminó")
            try:
                pending = memoryview(data.encode("utf-8"))
                deadline = time.monotonic() + 2.0
                while pending:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TerminalError("La terminal no aceptó toda la entrada dentro del tiempo límite")
                    _, writable, _ = select.select([], [session["fd"]], [], min(remaining, 0.25))
                    if not writable:
                        continue
                    try:
                        written = os.write(session["fd"], pending)
                    except OSError as exc:
                        if exc.errno in (errno.EINTR, errno.EAGAIN, errno.EWOULDBLOCK):
                            continue
                        raise
                    if written <= 0:
                        raise TerminalError("La terminal dejó de aceptar entrada")
                    pending = pending[written:]
            except TerminalError:
                raise
            except (OSError, ValueError):
                raise TerminalError("No se pudo escribir en la terminal") from None
            session["updated"] = time.time()
            return self.describe(session)

    def resize(self, sid, rows, cols):
        with self.lock:
            session = self._get(sid)
            if session["process"].poll() is not None or session["fd"] < 0:
                raise TerminalError("La sesión ya terminó")
            self.resize_fd(session["fd"], rows, cols)
            return self.describe(session)

    def rename(self, sid, title):
        title = self._clean_title(title)
        with self.lock:
            session = self.sessions.get(sid) if isinstance(sid, str) and len(sid) == 32 else None
            if session is not None:
                session["title"] = title
                session["updated"] = time.time()
                record = self._record(session)
            else:
                historical = next((item for item in self.history if item["id"] == sid), None)
                if historical is None:
                    raise TerminalError("Sesión no encontrada o interrumpida")
                record = dict(historical)
                record["title"] = title
                record["updated"] = time.time()
            self._upsert_record(record)
            return record

    def stop(self, sid):
        with self.lock:
            session = self._get(sid)
            proc = session["process"]
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait(timeout=1)
            session["status"] = "exited"
            session["updated"] = time.time()
            if session["fd"] >= 0:
                try:
                    os.close(session["fd"])
                except OSError:
                    pass
                session["fd"] = -1
            reader = session.get("reader")
        if reader and reader is not threading.current_thread():
            reader.join(timeout=1.0)
        with self.lock:
            current = self.sessions.get(sid)
            if current:
                result = self._record(current)
                self._upsert_record(result)
                return result
            return self._record(session)

    def close(self, sid):
        """Close a live session or mark a persisted, already-ended session closed."""
        if not isinstance(sid, str) or len(sid) != 32:
            raise TerminalError("Sesión no válida")
        with self.lock:
            session = self.sessions.get(sid)
            historical = next((item for item in self.history if item["id"] == sid), None)
            if session is None:
                if historical is None:
                    raise TerminalError("Sesión no encontrada")
                result = dict(historical)
                result["status"] = "closed"
                result["updated"] = time.time()
                self._upsert_record(result)
                return result
        result = self.stop(sid)
        result["status"] = "closed"
        result["updated"] = time.time()
        with self.lock:
            self.sessions.pop(sid, None)
            self._upsert_record(result)
        return result

    def delete(self, sid):
        """Stop a session if needed and permanently remove its local history entry."""
        if not isinstance(sid, str) or len(sid) != 32:
            raise TerminalError("Sesión no válida")
        with self.lock:
            session = self.sessions.get(sid)
            known = session is not None or any(item["id"] == sid for item in self.history)
            if not known:
                raise TerminalError("Sesión no encontrada")
        if session is not None:
            self.stop(sid)
        with self.lock:
            self.sessions.pop(sid, None)
            previous = len(self.history)
            self.history = [item for item in self.history if item["id"] != sid]
            if len(self.history) == previous:
                raise TerminalError("No se encontró el registro de la sesión")
            self._save_metadata()
        return {"id": sid, "deleted": True}

    def close_all(self):
        with self.lock:
            self.closed = True
            ids = list(self.sessions)
        for sid in ids:
            try:
                self.stop(sid)
            except (TerminalError, OSError):
                pass
        with self.lock:
            for session in self.sessions.values():
                if session["fd"] >= 0:
                    try:
                        os.close(session["fd"])
                    except OSError:
                        pass
                    session["fd"] = -1
