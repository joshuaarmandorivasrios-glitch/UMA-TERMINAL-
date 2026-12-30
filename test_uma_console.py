import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from uma_console import BridgeClient, make_handler, safe_events, safe_jobs, validate_bridge_url
from uma_terminal import TerminalManager


class FakeBridge:
    def get(self, path):
        if path == "/health":
            return {"name": "UMA Agent Bridge", "version": "4", "status": "ready",
                    "project": "/private/project/path"}
        if path.startswith("/v1/jobs"):
            return {"jobs": [{
                "id": "job-123",
                "title": "Trabajo de prueba",
                "status": "approval_required",
                "created": 100.0,
                "updated": 101.0,
                "steps": [{"op": "write", "path": "secret.txt", "text": "PRIVATE-CONTENT"}],
                "results": [{"result": "PRIVATE-OUTPUT"}],
                "error": "PRIVATE-ERROR"
            }]}
        if path.startswith("/v1/workspace/list"):
            return {"path": "src", "entries": [
                {"name": "main.py", "type": "file", "size": 42, "modified": 100.0, "readable": True},
                {"name": "sub", "type": "directory", "size": None, "modified": 99.0, "readable": False},
                {"name": "../escape", "type": "file", "size": 1, "modified": 1.0, "readable": True}
            ]}
        if path.startswith("/v1/workspace/read"):
            return {"path": "src/main.py", "content": "print('UMA')", "sha256": "a" * 64}
        if path.startswith("/v1/events"):
            return {"events": [{
                "time": 102.0,
                "job_id": "job-123",
                "type": "step.completed",
                "detail": "PRIVATE-EVENT-CONTENT"
            }], "next": 1}
        raise RuntimeError("not found")


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dist = self.root / "dist"
        self.dist.mkdir()
        (self.dist / "index.html").write_text("<!doctype html><title>UMA</title>", encoding="utf-8")
        self.terminal = TerminalManager(self.root, state_dir=self.root / "state")
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.dist, FakeBridge(), self.terminal)
        )
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.terminal.close_all()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def request(self, path, method="GET", headers=None, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=3) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def test_only_loopback_bridge_url_is_accepted(self):
        self.assertEqual(validate_bridge_url("http://127.0.0.1:8766"), "http://127.0.0.1:8766")
        self.assertEqual(validate_bridge_url("http://localhost:8766"), "http://localhost:8766")
        for url in ("https://127.0.0.1:8766", "http://example.com:8766",
                    "http://user:pass@127.0.0.1:8766", "http://127.0.0.1:8766/private"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    validate_bridge_url(url)

    def test_job_projection_never_returns_steps_or_process_output(self):
        result = safe_jobs(FakeBridge().get("/v1/jobs"))[0]
        encoded = json.dumps(result)
        self.assertNotIn("PRIVATE", encoded)
        self.assertNotIn("secret.txt", encoded)
        self.assertNotIn("steps", result)
        self.assertNotIn("results", result)
        self.assertTrue(result["approval_required"])

    def test_event_projection_drops_untrusted_detail_text(self):
        result = safe_events(FakeBridge().get("/v1/events"))
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result["events"][0]["detail"], {})

    def test_api_exposes_minimized_data_only(self):
        status, raw = self.request("/api/status")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(payload["connected"], True)
        self.assertNotIn("project", payload)

        status, raw = self.request("/api/jobs")
        self.assertEqual(status, 200)
        self.assertNotIn("PRIVATE", raw.decode("utf-8"))
        self.assertNotIn("secret.txt", raw.decode("utf-8"))

        status, raw = self.request("/api/events")
        self.assertEqual(status, 200)
        self.assertNotIn("PRIVATE", raw.decode("utf-8"))

    def test_workspace_projection_filters_unsafe_entries(self):
        from uma_console import safe_workspace_list, safe_workspace_file
        result = safe_workspace_list(FakeBridge().get("/v1/workspace/list"))
        self.assertEqual([x["name"] for x in result["entries"]], ["main.py", "sub"])
        self.assertEqual(result["path"], "src")
        file_data = safe_workspace_file(FakeBridge().get("/v1/workspace/read"))
        self.assertEqual(file_data["content"], "print('UMA')")
        self.assertNotIn("PRIVATE", json.dumps(file_data))

    def test_workspace_read_api_returns_only_bounded_text(self):
        status, raw = self.request("/api/workspace/list?path=src")
        self.assertEqual(status, 200)
        self.assertNotIn("../escape", raw.decode("utf-8"))
        status, raw = self.request("/api/workspace/read?path=src%2Fmain.py")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["content"], "print('UMA')")

    def test_browser_cannot_mutate_or_approve(self):
        for method in ("POST", "PUT", "DELETE"):
            with self.subTest(method=method):
                status, raw = self.request("/api/jobs", method=method)
                self.assertEqual(status, 405)
                self.assertIn("solo lectura", raw.decode("utf-8"))

    def test_external_origin_and_host_are_rejected(self):
        status, _ = self.request("/api/status", headers={"Origin": "https://attacker.example"})
        self.assertEqual(status, 403)
        status, _ = self.request("/api/status", headers={"Host": "attacker.example"})
        self.assertEqual(status, 403)

    def test_static_frontend_is_served(self):
        status, raw = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<title>UMA</title>", raw)

    def test_terminal_session_api_create_rename_close(self):
        origin = {"Origin": self.url, "Content-Type": "application/json"}
        status, raw = self.request("/api/terminal/sessions", "POST", origin, {"title": "Pruebas"})
        self.assertEqual(status, 201)
        session = json.loads(raw)
        self.assertEqual(session["title"], "Pruebas")

        status, raw = self.request("/api/terminal/sessions")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["sessions"][0]["title"], "Pruebas")

        status, raw = self.request("/api/terminal/rename", "POST", origin,
                                   {"id": session["id"], "title": "Proyecto UMA"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["title"], "Proyecto UMA")

        status, raw = self.request("/api/terminal/close", "POST", origin, {"id": session["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["status"], "closed")

    def test_terminal_mutations_require_exact_local_origin(self):
        status, _ = self.request("/api/terminal/sessions", "POST",
                                 {"Content-Type": "application/json"}, {"title": "No permitido"})
        self.assertEqual(status, 403)


if __name__ == "__main__":
    unittest.main()
