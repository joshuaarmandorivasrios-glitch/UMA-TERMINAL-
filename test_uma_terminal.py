import base64
import tempfile
import time
import unittest
from pathlib import Path

from uma_terminal import TerminalManager, TerminalError


class TerminalManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = TerminalManager(Path(self.tmp.name))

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

    def test_rejects_invalid_session_and_oversized_input(self):
        with self.assertRaises(TerminalError):
            self.manager.read("../escape")
        session = self.manager.create()
        with self.assertRaises(TerminalError):
            self.manager.write(session["id"], "x" * 20000)

    def test_stop_terminates_session(self):
        session = self.manager.create()
        result = self.manager.stop(session["id"])
        self.assertEqual(result["status"], "exited")


if __name__ == "__main__":
    unittest.main()
