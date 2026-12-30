"""PTY local para la terminal interactiva de UMA.

Solo se expone a través de la consola loopback. Los agentes no reciben acceso
a esta API: la terminal pertenece al operador local.
"""
from __future__ import annotations

import base64
import errno
import fcntl
import os
import pty
import select
import shutil
import signal
import struct
import subprocess
import threading
import time
import uuid
from pathlib import Path

MAX_SESSIONS = 3
MAX_BUFFER = 256 * 1024
MAX_READ = 32 * 1024
MAX_INPUT = 16 * 1024


class TerminalError(Exception):
    pass


class TerminalManager:
    def __init__(self, workspace, max_sessions=MAX_SESSIONS):
        self.workspace = Path(workspace).expanduser().resolve()
        if not self.workspace.is_dir():
            raise ValueError("El espacio de trabajo de la terminal no existe")
        self.max_sessions = max(1, min(int(max_sessions), MAX_SESSIONS))
        self.sessions = {}
        self.lock = threading.RLock()
        self.closed = False

    def _shell(self):
        candidate = os.environ.get("SHELL") or shutil.which("bash") or shutil.which("sh")
        if not candidate or not Path(candidate).is_file():
            raise TerminalError("No se encontró una shell local compatible")
        return candidate

    def create(self, rows=24, cols=80):
        with self.lock:
            if self.closed:
                raise TerminalError("La terminal está cerrada")
            active = [s for s in self.sessions.values() if s["process"].poll() is None]
            if len(active) >= self.max_sessions:
                raise TerminalError("Se alcanzó el límite de terminales activas")
            for sid in list(self.sessions):
                if self.sessions[sid]["process"].poll() is not None and len(self.sessions) >= 10:
                    self.sessions.pop(sid, None)
            master, slave = pty.openpty()
            self.resize_fd(slave, rows, cols)
            shell = self._shell()
            env = os.environ.copy()
            env.update({"TERM": "xterm-256color", "COLORTERM": "truecolor"})
            try:
                proc = subprocess.Popen(
                    [shell, "-i"], cwd=str(self.workspace), env=env,
                    stdin=slave, stdout=slave, stderr=slave,
                    close_fds=True, start_new_session=True,
                )
            finally:
                os.close(slave)
            os.set_blocking(master, False)
            sid = uuid.uuid4().hex
            session = {
                "id": sid, "process": proc, "fd": master, "buffer": bytearray(),
                "base": 0, "created": time.time(), "updated": time.time(),
                "status": "running", "reader": None,
            }
            self.sessions[sid] = session
            reader = threading.Thread(target=self._read_loop, args=(sid,), daemon=True)
            session["reader"] = reader
            reader.start()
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
                fd = session["fd"]
                proc = session["process"]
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

    @staticmethod
    def describe(session):
        proc = session["process"]
        return {"id": session["id"], "status": "running" if proc.poll() is None else "exited",
                "created": session["created"], "updated": session["updated"]}

    def list_sessions(self):
        with self.lock:
            return {"sessions": [self.describe(s) for s in sorted(
                self.sessions.values(), key=lambda x: x["created"], reverse=True
            )[:10]]}

    def _get(self, sid):
        if not isinstance(sid, str) or len(sid) != 32:
            raise TerminalError("Sesión no válida")
        session = self.sessions.get(sid)
        if not session:
            raise TerminalError("Sesión no encontrada")
        return session

    def read(self, sid, after=0):
        with self.lock:
            session = self._get(sid)
            try:
                cursor = max(0, int(after))
            except (TypeError, ValueError):
                raise TerminalError("Cursor no válido") from None
            base = session["base"]
            truncated = cursor < base
            cursor = max(cursor, base)
            start = cursor - base
            data = bytes(session["buffer"][start:start + MAX_READ])
            return {"id": sid, "status": self.describe(session)["status"],
                    "data": base64.b64encode(data).decode("ascii"),
                    "offset": cursor + len(data), "truncated": truncated}

    def write(self, sid, data):
        if not isinstance(data, str) or not data or len(data.encode("utf-8")) > MAX_INPUT:
            raise TerminalError("Entrada vacía o demasiado grande")
        with self.lock:
            session = self._get(sid)
            if session["process"].poll() is not None or session["fd"] < 0:
                raise TerminalError("La sesión ya terminó")
            try:
                os.write(session["fd"], data.encode("utf-8"))
            except OSError:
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
            return self.describe(session)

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
