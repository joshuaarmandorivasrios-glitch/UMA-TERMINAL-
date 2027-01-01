import base64
import json
import os
import subprocess
import pty
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from uma_terminal import MAX_BUFFER, MAX_READ, TerminalManager, TerminalError
from uma_projects import ProjectRegistry


class TerminalManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "state"
        self.manager = TerminalManager(Path(self.tmp.name), state_dir=self.state)

    def tearDown(self):
        self.manager.close_all()
        self.tmp.cleanup()

    def test_creates_real_pty_and_executes_local_command(self):
        session = self.manager.create()
        self.assertEqual(session["status"], "running")
        self.manager.write(session["id"], "printf 'UMA_PTY_INTEGRATION_OK\\n'\r")
        cursor = 0
        output = b""
        deadline = time.time() + 5
        while time.time() < deadline:
            result = self.manager.read(session["id"], cursor)
            output += base64.b64decode(result["data"])
            cursor = result["offset"]
            if b"UMA_PTY_INTEGRATION_OK" in output:
                break
            time.sleep(0.05)
        self.assertIn(b"UMA_PTY_INTEGRATION_OK", output)

    def test_create_closes_pty_descriptors_when_shell_resolution_fails(self):
        master, slave = pty.openpty()
        with patch("uma_terminal.pty.openpty", return_value=(master, slave)):
            with patch.object(self.manager, "_shell", side_effect=TerminalError("shell missing")):
                with self.assertRaises(TerminalError):
                    self.manager.create()
        for fd in (master, slave):
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_large_terminal_input_is_delivered_completely(self):
        session = self.manager.create(title="Entrada larga")
        payload = "Z" * 12000
        self.manager.write(session["id"], "printf '%s' '" + payload + "'\\r")
        output = b""
        cursor = 0
        deadline = time.time() + 8
        while time.time() < deadline:
            result = self.manager.read(session["id"], cursor)
            output += base64.b64decode(result["data"])
            cursor = result["offset"]
            if payload.encode("ascii") in output:
                break
            time.sleep(0.05)
        self.assertIn(payload.encode("ascii"), output)

    def test_write_rejects_non_string_input_without_internal_error(self):
        session = self.manager.create()
        with self.assertRaises(TerminalError):
            self.manager.write(session["id"], 123)

    def test_output_buffer_stays_bounded_and_old_cursor_is_marked_truncated(self):
        session = self.manager.create()
        self.manager.write(session["id"], "head -c 320000 /dev/zero | base64\r")
        deadline = time.time() + 10
        truncated = False
        while time.time() < deadline:
            with self.manager.lock:
                current = self.manager.sessions[session["id"]]
                self.assertLessEqual(len(current["buffer"]), MAX_BUFFER)
                base = current["base"]
            if base > 0:
                truncated = self.manager.read(session["id"], 0)["truncated"]
                if truncated:
                    break
            time.sleep(0.05)
        self.assertTrue(truncated, "el cursor antiguo debe informar que se recortó la salida")

    def test_rejects_invalid_session_and_oversized_input(self):
        with self.assertRaises(TerminalError):
            self.manager.read("../escape")
        session = self.manager.create()
        with self.assertRaises(TerminalError):
            self.manager.write(session["id"], "x" * 20000)

    def test_read_clamps_cursor_beyond_available_output(self):
        session = self.manager.create()
        result = self.manager.read(session["id"], 10**12)
        self.assertEqual(result["data"], "")
        self.assertLess(result["offset"], 10**12)

    def test_stop_terminates_session(self):
        session = self.manager.create()
        result = self.manager.stop(session["id"])
        self.assertEqual(result["status"], "exited")

    def test_multiple_sessions_are_independent_and_limited(self):
        first = self.manager.create(title="Proyecto")
        second = self.manager.create(title="Pruebas")
        third = self.manager.create(title="Servidor")
        created = [first, second, third]
        for number in range(4, self.manager.max_sessions + 1):
            created.append(self.manager.create(title="Terminal %d" % number))
        self.assertEqual(
            len([s for s in self.manager.list_sessions()["sessions"] if s["status"] == "running"]),
            self.manager.max_sessions,
        )
        self.assertEqual(self.manager.list_sessions()["active_limit"], self.manager.max_sessions)
        with self.assertRaises(TerminalError):
            self.manager.create()
        self.manager.stop(second["id"])
        replacement = self.manager.create(title="Otra")
        self.assertEqual(replacement["status"], "running")
        self.assertEqual(self.manager.read(first["id"])["id"], first["id"])
        self.assertEqual(self.manager.read(third["id"])["id"], third["id"])

    def test_terminal_session_limit_is_bounded_and_configurable(self):
        expanded = TerminalManager(Path(self.tmp.name), max_sessions=99,
                                   state_dir=Path(self.tmp.name) / "expanded-state")
        self.assertEqual(expanded.max_sessions, 8)
        expanded.close_all()
        minimal = TerminalManager(Path(self.tmp.name), max_sessions=0,
                                   state_dir=Path(self.tmp.name) / "minimal-state")
        self.assertEqual(minimal.max_sessions, 1)
        minimal.close_all()

    def test_rename_close_and_private_metadata_recovery(self):
        session = self.manager.create(title="Inicial")
        renamed = self.manager.rename(session["id"], "Sesión de trabajo")
        self.assertEqual(renamed["title"], "Sesión de trabajo")
        closed = self.manager.close(session["id"])
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(self.manager.list_sessions()["sessions"][0]["title"], "Sesión de trabajo")
        metadata = self.state / "sessions.json"
        self.assertTrue(metadata.is_file())
        self.assertEqual(metadata.stat().st_mode & 0o777, 0o600)
        restored = TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(restored.list_sessions()["sessions"][0]["status"], "closed")
        restored.close_all()

    def test_terminal_metadata_rejects_symlink_without_touching_target(self):
        outside = Path(self.tmp.name) / "outside.json"
        outside.write_text('{"sessions":[]}', encoding="utf-8")
        self.manager.close_all()
        metadata = self.state / "sessions.json"
        metadata.unlink(missing_ok=True)
        try:
            metadata.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(TerminalError):
            TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(outside.read_text(encoding="utf-8"), '{"sessions":[]}')

    def test_create_terminates_shell_if_session_metadata_cannot_be_saved(self):
        spawned = []
        original = subprocess.Popen

        def tracked(*args, **kwargs):
            process = original(*args, **kwargs)
            spawned.append(process)
            return process

        with patch("uma_terminal.subprocess.Popen", side_effect=tracked):
            with patch.object(self.manager, "_upsert_record", side_effect=TerminalError("storage unavailable")):
                with self.assertRaises(TerminalError):
                    self.manager.create(title="No persistir")
        self.assertEqual(self.manager.sessions, {})
        self.assertEqual(len(spawned), 1)
        self.assertIsNotNone(spawned[0].poll())

    def test_close_persisted_session_after_manager_restart(self):
        session = self.manager.create(title="Sesión anterior")
        sid = session["id"]
        self.manager.stop(sid)
        restored = TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(restored.list_sessions()["sessions"][0]["status"], "exited")
        closed = restored.close(sid)
        self.assertEqual(closed["status"], "closed")
        self.assertFalse(restored.sessions)
        self.assertEqual(restored.list_sessions()["sessions"][0]["status"], "closed")
        restored.close_all()

    def test_close_unknown_session_returns_terminal_error(self):
        with self.assertRaises(TerminalError):
            self.manager.close("a" * 32)

    def test_rename_persisted_session_after_manager_restart(self):
        session = self.manager.create(title="Antes")
        sid = session["id"]
        self.manager.stop(sid)
        restored = TerminalManager(Path(self.tmp.name), state_dir=self.state)
        renamed = restored.rename(sid, "Después del reinicio")
        self.assertEqual(renamed["title"], "Después del reinicio")
        self.assertEqual(renamed["status"], "exited")
        self.assertEqual(restored.list_sessions()["sessions"][0]["title"], "Después del reinicio")
        restored.close_all()

    def test_delete_permanently_removes_session_and_history(self):
        session = self.manager.create(title="Eliminar")
        sid = session["id"]
        result = self.manager.delete(sid)
        self.assertEqual(result, {"id": sid, "deleted": True})
        self.assertFalse(any(item["id"] == sid for item in self.manager.list_sessions()["sessions"]))
        restored = TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertFalse(any(item["id"] == sid for item in restored.list_sessions()["sessions"]))
        restored.close_all()

    def test_running_session_is_marked_interrupted_after_restart(self):
        session = self.manager.create(title="Recuperar")
        self.manager.stop(session["id"])
        metadata = self.state / "sessions.json"
        payload = json.loads(metadata.read_text(encoding="utf-8"))
        payload["sessions"][0]["status"] = "running"
        metadata.write_text(json.dumps(payload), encoding="utf-8")
        restored = TerminalManager(Path(self.tmp.name), state_dir=self.state)
        rows = restored.list_sessions()["sessions"]
        found = next(item for item in rows if item["id"] == session["id"])
        self.assertEqual(found["status"], "interrupted")
        restored.close_all()


    def test_corrupted_terminal_history_is_preserved_and_fails_closed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        metadata = self.state / "sessions.json"
        original = b"{broken-history"
        metadata.write_bytes(original)
        with self.assertRaises(TerminalError):
            TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(metadata.read_bytes(), original)
    def test_valid_json_with_invalid_terminal_history_shape_fails_closed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        metadata = self.state / "sessions.json"
        original = b'{"sessions": 42}'
        metadata.write_bytes(original)
        with self.assertRaises(TerminalError):
            TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(metadata.read_bytes(), original)


    def test_oversized_terminal_history_fails_closed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        metadata = self.state / "sessions.json"
        metadata.write_bytes(b" " * (1024 * 1024 + 1))
        with self.assertRaises(TerminalError):
            TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertGreater(metadata.stat().st_size, 1024 * 1024)

    def test_existing_terminal_history_permissions_are_restricted_on_load(self):
        self.state.mkdir(parents=True, exist_ok=True)
        metadata = self.state / "sessions.json"
        metadata.write_text('{"sessions":[]}', encoding="utf-8")
        metadata.chmod(0o644)
        manager = TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(metadata.stat().st_mode & 0o777, 0o600)
        manager.close_all()

    def test_terminal_history_symlink_is_rejected(self):
        self.state.mkdir(parents=True, exist_ok=True)
        target = Path(self.tmp.name) / "outside-history.json"
        original = b'{"sessions":[]}'
        target.write_bytes(original)
        metadata = self.state / "sessions.json"
        try:
            metadata.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(TerminalError):
            TerminalManager(Path(self.tmp.name), state_dir=self.state)
        self.assertEqual(target.read_bytes(), original)

    def test_terminal_state_parent_symlink_is_rejected(self):
        base = Path(self.tmp.name)
        real_parent = base / "real-terminal-state"
        real_parent.mkdir()
        linked_parent = base / "linked-terminal-state"
        try:
            linked_parent.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(TerminalError):
            TerminalManager(base, state_dir=linked_parent / "terminal")
        self.assertFalse((real_parent / "terminal").exists())

    def test_terminal_state_directory_symlink_is_rejected(self):
        target = Path(self.tmp.name) / "outside-state"
        target.mkdir()
        link = Path(self.tmp.name) / "linked-state"
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(TerminalError):
            TerminalManager(Path(self.tmp.name), state_dir=link)

    def test_session_starts_inside_selected_registered_project(self):
        project_root = Path(self.tmp.name) / "selected-project"
        project_root.mkdir()
        registry = ProjectRegistry(Path(self.tmp.name) / "project-state")
        project = registry.add("Proyecto seleccionado", str(project_root))
        manager = TerminalManager(Path(self.tmp.name), state_dir=Path(self.tmp.name) / "term-state",
                                  project_registry=registry)
        try:
            session = manager.create(project_id=project["id"])
            self.assertEqual(session["project_id"], project["id"])
            manager.write(session["id"], "pwd\r")
            cursor = 0
            output = b""
            deadline = time.time() + 5
            while time.time() < deadline:
                result = manager.read(session["id"], cursor)
                output += base64.b64decode(result["data"])
                cursor = result["offset"]
                if str(project_root).encode() in output:
                    break
                time.sleep(0.05)
            self.assertIn(str(project_root).encode(), output)
        finally:
            manager.close_all()

    def test_resize_updates_real_pty_dimensions_and_clamps_bounds(self):
        import fcntl
        import struct
        import termios

        session = self.manager.create(title="Redimensionamiento")
        self.manager.resize(session["id"], 200, 500)
        fd = self.manager.sessions[session["id"]]["fd"]
        dimensions = fcntl.ioctl(fd, termios.TIOCGWINSZ, struct.pack("HHHH", 0, 0, 0, 0))
        rows, cols, _, _ = struct.unpack("HHHH", dimensions)
        self.assertEqual((rows, cols), (100, 240))

    def test_terminal_commands_and_output_are_not_persisted_in_session_metadata(self):
        session = self.manager.create(title="Privacidad")
        marker = "UMA_PRIVATE_TERMINAL_CONTENT_7F3A91"
        self.manager.write(session["id"], "echo " + marker + "\r")
        output = b""
        cursor = 0
        deadline = time.time() + 5
        while time.time() < deadline:
            result = self.manager.read(session["id"], cursor)
            output += base64.b64decode(result["data"])
            cursor = result["offset"]
            if marker.encode("ascii") in output:
                break
            time.sleep(0.05)
        self.assertIn(marker.encode("ascii"), output)
        metadata = (self.state / "sessions.json").read_text(encoding="utf-8")
        self.assertNotIn(marker, metadata)
        self.assertNotIn("echo " + marker, metadata)

    def test_read_preserves_raw_utf8_bytes_across_chunk_boundary(self):
        session = self.manager.create(title="UTF-8")
        self.manager.stop(session["id"])
        payload = b"A" * (MAX_READ - 1) + "ñ".encode("utf-8") + b"Z"
        with self.manager.lock:
            current = self.manager.sessions[session["id"]]
            current["buffer"] = bytearray(payload)
            current["base"] = 0
        first = self.manager.read(session["id"], 0)
        second = self.manager.read(session["id"], first["offset"])
        combined = base64.b64decode(first["data"]) + base64.b64decode(second["data"])
        self.assertEqual(combined, payload)
        self.assertEqual(base64.b64decode(first["data"])[-1:], "ñ".encode("utf-8")[:1])
        self.assertEqual(base64.b64decode(second["data"])[:1], "ñ".encode("utf-8")[1:])


if __name__ == "__main__":
    unittest.main()
