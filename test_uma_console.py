import json
import hashlib
from unittest.mock import patch
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import subprocess
from http.server import ThreadingHTTPServer
from pathlib import Path

from uma_console import BridgeClient, make_handler, safe_events, safe_jobs, validate_bridge_url
from uma_terminal import TerminalManager
from uma_projects import ProjectRegistry, ProjectError
from uma_diagnostics import DiagnosticStore
from uma_agents import AgentRegistry
from uma_packages import Manager


class FakeBridge:
    def post(self, path, payload):
        if path.endswith("/cancel"):
            return {"job": {"status": "cancelled"}}
        if path == "/v1/jobs":
            self.submissions.append(payload)
            return {"job": {"id": "b" * 24, "status": "approval_required"},
                    "pending_approval": {"index": 0}}
        raise RuntimeError("ruta no disponible")

    def get(self, path):
        if getattr(self, "fail", False):
            raise RuntimeError("simulated bridge failure")
        if path == "/v1/queue":
            return {"counts": {"queued": 2, "running": 1, "completed": 7}, "max_active": 100, "max_workers": 2}
        if path == "/health":
            return {"name": "UMA Agent Bridge", "version": "4", "status": "ready",
                    "project": "/private/project/path",
                    "project_fingerprint": getattr(self, "project_fingerprint", "")}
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
        if path.startswith("/v1/workspace/history"):
            return {"path": "main.py", "versions": [], "count": 0}
        if path.startswith("/v1/workspace/recovery"):
            return {"versions": [{"id": "100-0123456789abcdef-file.blob", "path": "deleted.py",
                                  "operation": "delete", "created": 100.0, "size": 4,
                                  "sha256": "a" * 64, "integrity": "ok", "current_state": "deleted"}],
                    "count": 1, "offset": 0, "next_offset": None, "page_count": 1,
                    "page_stats": {"verified": 1, "damaged": 0, "legacy_or_unassociated": 0, "bytes": 4}}
        if path.startswith("/v1/workspace/retention/preview"):
            return {"dry_run": True, "deletion_enabled": False, "candidate_count": 0,
                    "candidate_bytes": 0, "protected_count": 1, "protected_bytes": 4,
                    "candidates": [], "candidates_truncated": False,
                    "excluded": {"legacy_or_unassociated": 0, "missing_or_nonregular": 0,
                                 "integrity_failed": 0, "younger_than_threshold": 0},
                    "policy": {"keep_latest_per_path": 5, "older_than_days": 30}}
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
        self.state = self.root / "state"
        self.projects = ProjectRegistry(self.state)
        self.project_root = self.root / "real-project"
        self.project_root.mkdir()
        (self.project_root / "main.py").write_text("print('real project')", encoding="utf-8")
        (self.project_root / ".env").write_text("SECRET=hidden", encoding="utf-8")
        (self.project_root / ".gitignore").write_text(".env\n", encoding="utf-8")
        subprocess.run(["git", "init", "-b", "main"], cwd=self.project_root, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "config", "user.name", "UMA Console Tests"], cwd=self.project_root, check=True)
        subprocess.run(["git", "config", "user.email", "uma-console@example.invalid"], cwd=self.project_root, check=True)
        subprocess.run(["git", "add", "main.py", ".gitignore"], cwd=self.project_root, check=True)
        subprocess.run(["git", "commit", "-m", "initial"], cwd=self.project_root, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.project = self.projects.add("Proyecto real", str(self.project_root))
        self.terminal = TerminalManager(self.root, state_dir=self.state / "terminal", project_registry=self.projects)
        self.bridge = FakeBridge()
        self.bridge.submissions = []
        self.bridge.project_fingerprint = hashlib.sha256(
            str(self.project_root.resolve()).encode("utf-8")
        ).hexdigest()
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.dist, self.bridge, self.terminal, self.projects,
                         DiagnosticStore(self.state / "diagnostics"), AgentRegistry(self.state))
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

    def test_bridge_client_rejects_symlinked_agent_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.token"
            outside.write_text("a" * 36, encoding="utf-8")
            outside.chmod(0o600)
            link = root / "agent.token"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            client = BridgeClient("http://127.0.0.1:8766", link)
            with self.assertRaises(RuntimeError):
                client._token()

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
        query = "?project_id=" + self.project["id"]
        status, raw = self.request("/api/workspace/list" + query)
        self.assertEqual(status, 200)
        listing = json.loads(raw)
        names = [item["name"] for item in listing["entries"]]
        self.assertIn("main.py", names)
        self.assertNotIn(".env", names)
        status, raw = self.request("/api/workspace/read" + query + "&path=main.py")
        self.assertEqual(status, 200)
        self.assertIn("real project", json.loads(raw)["content"])

    def test_workspace_history_api_checks_project_binding_and_returns_read_only_data(self):
        status, raw = self.request("/api/workspace/history?project_id=" + self.project["id"] + "&path=main.py")
        self.assertEqual(status, 200, raw.decode("utf-8"))
        self.assertEqual(json.loads(raw)["versions"], [])
        self.bridge.get = lambda path: {"project_fingerprint": "wrong"} if path == "/health" else {}
        status, _ = self.request("/api/workspace/history?project_id=" + self.project["id"] + "&path=main.py")
        self.assertEqual(status, 409)

    def test_workspace_write_creates_exact_approval_job_without_writing_in_browser(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        digest = hashlib.sha256(b"print('real project')").hexdigest()
        status, raw = self.request(
            "/api/workspace/write", "POST", headers,
            {"project_id": self.project["id"], "path": "main.py",
             "text": "print('edited safely')", "expected_sha256": digest}
        )
        self.assertEqual(status, 202, raw.decode("utf-8"))
        result = json.loads(raw)
        self.assertEqual(result["status"], "approval_required")
        self.assertTrue(result["approval_required"])
        self.assertEqual(result["job_id"], "b" * 24)
        self.assertEqual(len(self.bridge.submissions), 1)
        step = self.bridge.submissions[0]["steps"][0]
        self.assertEqual(step["op"], "write")
        self.assertEqual(step["path"], "main.py")
        self.assertEqual(step["expected_sha256"], digest)
        self.assertEqual((self.project_root / "main.py").read_text(encoding="utf-8"),
                         "print('real project')")

    def test_workspace_create_file_queues_approved_empty_file_without_writing(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        status, raw = self.request(
            "/api/workspace/create", "POST", headers,
            {"project_id": self.project["id"], "parent": ".", "name": "nuevo.py",
             "kind": "file", "text": "print('nuevo')"}
        )
        self.assertEqual(status, 202, raw.decode("utf-8"))
        result = json.loads(raw)
        self.assertTrue(result["approval_required"])
        self.assertEqual(result["path"], "nuevo.py")
        self.assertEqual(len(self.bridge.submissions), 1)
        step = self.bridge.submissions[0]["steps"][0]
        self.assertEqual(step, {"op": "write", "path": "nuevo.py",
                                "text": "print('nuevo')", "expected_sha256": ""})
        self.assertFalse((self.project_root / "nuevo.py").exists())

    def test_workspace_create_directory_queues_approved_mkdir(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        status, raw = self.request(
            "/api/workspace/create", "POST", headers,
            {"project_id": self.project["id"], "parent": ".", "name": "nueva-carpeta",
             "kind": "directory"}
        )
        self.assertEqual(status, 202, raw.decode("utf-8"))
        step = self.bridge.submissions[0]["steps"][0]
        self.assertEqual(step, {"op": "mkdir", "path": "nueva-carpeta"})
        self.assertFalse((self.project_root / "nueva-carpeta").exists())

    def test_workspace_create_rejects_existing_and_protected_names(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        for name in ("main.py", ".env", "id_rsa", "private.pem", "../escape"):
            with self.subTest(name=name):
                status, _ = self.request(
                    "/api/workspace/create", "POST", headers,
                    {"project_id": self.project["id"], "parent": ".", "name": name,
                     "kind": "file", "text": ""}
                )
                self.assertEqual(status, 400 if name != "main.py" else 409)
        self.assertEqual(self.bridge.submissions, [])

    def test_workspace_create_requires_same_origin(self):
        status, _ = self.request(
            "/api/workspace/create", "POST", {"Content-Type": "application/json"},
            {"project_id": self.project["id"], "parent": ".", "name": "x.txt",
             "kind": "file", "text": ""}
        )
        self.assertEqual(status, 403)
        self.assertEqual(self.bridge.submissions, [])

    def test_workspace_create_rejects_wrong_agent_project_binding(self):
        other_root = self.root / "other-create-project"
        other_root.mkdir()
        other = self.projects.add("Otro para crear", str(other_root))
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        status, _ = self.request(
            "/api/workspace/create", "POST", headers,
            {"project_id": other["id"], "parent": ".", "name": "x.txt",
             "kind": "file", "text": ""}
        )
        self.assertEqual(status, 409)
        self.assertEqual(self.bridge.submissions, [])

    def test_workspace_write_rejects_stale_file_digest(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        status, raw = self.request(
            "/api/workspace/write", "POST", headers,
            {"project_id": self.project["id"], "path": "main.py",
             "text": "stale edit", "expected_sha256": "a" * 64}
        )
        self.assertEqual(status, 409, raw.decode("utf-8"))
        self.assertEqual(self.bridge.submissions, [])

    def test_workspace_write_rejects_project_not_bound_to_agent_bridge(self):
        other_root = self.root / "other-project"
        other_root.mkdir()
        (other_root / "main.py").write_text("other", encoding="utf-8")
        other = self.projects.add("Otro proyecto", str(other_root))
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        digest = hashlib.sha256(b"other").hexdigest()
        status, raw = self.request(
            "/api/workspace/write", "POST", headers,
            {"project_id": other["id"], "path": "main.py",
             "text": "should not be sent", "expected_sha256": digest}
        )
        self.assertEqual(status, 409, raw.decode("utf-8"))
        self.assertEqual(self.bridge.submissions, [])

    def test_workspace_write_requires_same_local_origin(self):
        digest = hashlib.sha256(b"print('real project')").hexdigest()
        status, _ = self.request(
            "/api/workspace/write", "POST",
            {"Content-Type": "application/json"},
            {"project_id": self.project["id"], "path": "main.py",
             "text": "no origin", "expected_sha256": digest}
        )
        self.assertEqual(status, 403)
        self.assertEqual(self.bridge.submissions, [])

    def test_terminal_delete_endpoint_removes_session_history(self):
        session = self.terminal.create(title="API borrar")
        status, raw = self.request(
            "/api/terminal/delete", method="POST",
            headers={"Origin": self.url}, body={"id": session["id"]}
        )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        self.assertEqual(json.loads(raw), {"id": session["id"], "deleted": True})
        status, raw = self.request("/api/terminal/sessions")
        self.assertEqual(status, 200)
        self.assertFalse(any(item["id"] == session["id"] for item in json.loads(raw)["sessions"]))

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

    def test_static_server_rejects_hidden_files_and_symlinks(self):
        (self.dist / ".hidden").write_text("private", encoding="utf-8")
        assets = self.dist / "assets"
        assets.mkdir(exist_ok=True)
        (assets / ".secret").write_text("private", encoding="utf-8")
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("private", encoding="utf-8")
        link = self.dist / "linked.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        for path in ("/.hidden", "/assets/.secret", "/linked.txt"):
            request = urllib.request.Request(self.url + path, headers={"Host": "127.0.0.1:%d" % self.server.server_address[1]})
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=3)
            self.assertEqual(error.exception.code, 404)

    def test_static_frontend_is_served(self):
        status, raw = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"<title>UMA</title>", raw)

    def test_git_read_only_api_returns_real_repository_metadata(self):
        query = "?project_id=" + self.project["id"]
        status, raw = self.request("/api/git/status" + query)
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(payload["branch"], "main")
        self.assertTrue(payload["clean"])
        status, raw = self.request("/api/git/branches" + query)
        self.assertEqual(status, 200)
        self.assertIn("main", json.loads(raw)["local"])
        status, raw = self.request("/api/git/history" + query)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["commits"][0]["message"], "initial")

    def test_git_api_rejects_secret_diff_paths(self):
        query = "?project_id=" + self.project["id"] + "&path=.env"
        status, _ = self.request("/api/git/diff" + query)
        self.assertEqual(status, 400)

    def test_diagnostics_api_accepts_same_origin_report_and_returns_id(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        status, raw = self.request("/api/diagnostics/report", method="POST", headers=headers,
                                   body={"source":"browser","kind":"TypeError","message":"UI failed","stack":"at App.tsx:4","route":"/agents"})
        self.assertEqual(status, 201)
        item = json.loads(raw)
        self.assertRegex(item["id"], r"^UMA-\d{8}-[A-F0-9]{6}$")
        status, raw = self.request("/api/diagnostics")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["reports"][0]["id"], item["id"])

    def test_diagnostics_api_fails_closed_when_local_report_store_is_corrupt(self):
        diagnostics_path = self.state / "diagnostics" / "diagnostics.json"
        diagnostics_path.write_text("{broken", encoding="utf-8")
        status, raw = self.request("/api/diagnostics")
        self.assertEqual(status, 503)
        self.assertIn("no se sobrescribió", json.loads(raw)["error"])
        self.assertEqual(diagnostics_path.read_text(encoding="utf-8"), "{broken")

    def test_local_telemetry_api_returns_minimized_host_snapshot(self):
        status, raw = self.request("/api/telemetry")
        self.assertEqual(status, 200, raw.decode("utf-8"))
        payload = json.loads(raw)
        self.assertEqual(payload["source"], "local-host")
        self.assertIsInstance(payload["platform"], str)
        self.assertIn("memory", payload)
        self.assertIn("disk_home", payload)
        self.assertNotIn("processes", payload)
        self.assertNotIn("username", payload)

    def test_local_telemetry_api_does_not_require_agent_bridge(self):
        self.bridge.get = lambda path: (_ for _ in ()).throw(RuntimeError("offline"))
        status, raw = self.request("/api/telemetry")
        self.assertEqual(status, 200, raw.decode("utf-8"))

    def test_package_plan_api_returns_dry_run_without_executing(self):
        manager = Manager(
            "apt", "/usr/bin/apt", "debian",
            ("install", "{name}"), ("remove", "{name}"), ("search", "{name}"),
            ("update",), ("upgrade",), ("list", "--installed"),
        )
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        with patch("uma_console.detect_managers", return_value=[manager]), \
             patch("uma_package_plan._executable_available", return_value=True), \
             patch("uma_packages.run_command") as run:
            status, raw = self.request(
                "/api/packages/plan", "POST", headers,
                {"manager": "apt", "action": "install", "package": "git"},
            )
        self.assertEqual(status, 200, raw.decode("utf-8"))
        plan = json.loads(raw)
        self.assertEqual(plan["status"], "review_required")
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["execution_enabled"])
        self.assertTrue(plan["approval_required"])
        self.assertEqual(plan["command_argv"], ["apt", "install", "git"])
        run.assert_not_called()

    def test_package_plan_api_rejects_cross_origin(self):
        status, _ = self.request(
            "/api/packages/plan", "POST",
            {"Origin": "https://attacker.example", "Content-Type": "application/json"},
            {"manager": "apt", "action": "install", "package": "git"},
        )
        self.assertEqual(status, 403)

    def test_package_plan_api_rejects_unavailable_manager(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        with patch("uma_console.detect_managers", return_value=[]):
            status, raw = self.request(
                "/api/packages/plan", "POST", headers,
                {"manager": "apt", "action": "install", "package": "git"},
            )
        self.assertEqual(status, 400, raw.decode("utf-8"))

    def test_tool_inventory_api_is_read_only_and_does_not_expose_host_paths(self):
        status, raw = self.request("/api/tools")
        self.assertEqual(status, 200, raw.decode("utf-8"))
        payload = json.loads(raw)
        self.assertEqual(payload["source"], "local-host")
        self.assertEqual(payload["schema_version"], 2)
        self.assertFalse(payload["mutations_enabled"])
        self.assertIsInstance(payload["tools"], list)
        self.assertIsInstance(payload["profiles"], list)
        self.assertIsInstance(payload["managers"], list)
        self.assertIn("manager_compatibility", payload)
        self.assertFalse(payload["manager_compatibility"]["mutations_enabled"])
        self.assertEqual(payload["manager_compatibility"]["repository_validation"], "not_performed")
        self.assertTrue(all("package_repository_verified" in item and not item["package_repository_verified"] for item in payload["manager_compatibility"]["managers"]))
        self.assertFalse(payload["probe_policy"]["shell"])
        self.assertTrue(payload["probe_policy"]["catalog_only"])
        self.assertLessEqual(payload["probe_policy"]["timeout_seconds"], 0.5)
        self.assertLessEqual(payload["probe_policy"]["max_parallel_probes"], 4)
        self.assertTrue(all("version" in item and "category" in item for item in payload["tools"]))
        encoded = raw.decode("utf-8")
        self.assertNotIn("/usr/bin/", encoded)
        self.assertNotIn(str(self.root), encoded)

    def test_vite_development_origin_can_read_api_through_local_proxy(self):
        status, raw = self.request("/api/status", headers={"Origin": "http://127.0.0.1:5173"})
        self.assertEqual(status, 200, raw.decode("utf-8"))
        self.assertTrue(json.loads(raw)["connected"])

    def test_vite_development_origin_can_submit_local_diagnostic_report(self):
        headers = {"Origin": "http://127.0.0.1:5173", "Content-Type": "application/json"}
        status, raw = self.request("/api/diagnostics/report", method="POST", headers=headers,
                                   body={"source":"browser","kind":"ProxyTest","message":"Vite proxy"})
        self.assertEqual(status, 201, raw.decode("utf-8"))

    def test_vite_development_origin_is_not_allowed_for_another_host_port(self):
        status, _ = self.request("/api/status", headers={
            "Host": "127.0.0.1:9999", "Origin": "http://127.0.0.1:5173"})
        self.assertEqual(status, 403)

    def test_diagnostics_api_rejects_cross_origin_report(self):
        status, _ = self.request("/api/diagnostics/report", method="POST",
                                 headers={"Origin":"https://attacker.example","Content-Type":"application/json"},
                                 body={"message":"no"})
        self.assertEqual(status, 403)

    def test_agents_api_returns_independent_profiles_without_executable_paths(self):
        status, raw = self.request("/api/agents")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        ids = {row["id"] for row in payload["agents"]}
        self.assertEqual(ids, {"uma_runtime","nova","claude","codex"})
        self.assertNotIn(str(self.root), raw.decode("utf-8"))

    def test_terminal_session_api_create_rename_close(self):
        origin = {"Origin": self.url, "Content-Type": "application/json"}
        status, raw = self.request("/api/terminal/sessions", "POST", origin, {"title": "Pruebas"})
        self.assertEqual(status, 201)
        session = json.loads(raw)
        self.assertEqual(session["title"], "Pruebas")

        status, raw = self.request("/api/terminal/sessions")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(payload["sessions"][0]["title"], "Pruebas")
        self.assertEqual(payload["active_limit"], 6)

        status, raw = self.request("/api/terminal/rename", "POST", origin,
                                   {"id": session["id"], "title": "Proyecto UMA"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["title"], "Proyecto UMA")

        status, raw = self.request("/api/terminal/close", "POST", origin, {"id": session["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["status"], "closed")

    def test_terminal_input_api_rejects_non_string_payload(self):
        session = self.terminal.create(title="Entrada inválida")
        status, raw = self.request(
            "/api/terminal/input", "POST",
            {"Origin": self.url, "Content-Type": "application/json"},
            {"id": session["id"], "data": 123}
        )
        self.assertEqual(status, 400, raw.decode("utf-8"))
        self.assertIn("no válida", json.loads(raw)["error"])

    def test_terminal_mutations_require_exact_local_origin(self):
        status, _ = self.request("/api/terminal/sessions", "POST",
                                 {"Content-Type": "application/json"}, {"title": "No permitido"})
        self.assertEqual(status, 403)


    def test_projects_api_and_workspace_are_local_and_minimized(self):
        status, raw = self.request("/api/projects")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(payload["active_id"], self.project["id"])
        self.assertNotIn(str(self.project_root), raw.decode("utf-8"))
        query = "?project_id=" + self.project["id"]
        status, raw = self.request("/api/workspace/list" + query)
        self.assertEqual(status, 200)
        listing = json.loads(raw)
        names = [item["name"] for item in listing["entries"]]
        self.assertIn("main.py", names)
        self.assertNotIn(".env", names)
        status, raw = self.request("/api/workspace/read" + query + "&path=main.py")
        self.assertEqual(status, 200)
        self.assertIn("real project", json.loads(raw)["content"])

    def test_workspace_search_api_returns_bounded_nested_matches(self):
        (self.project_root / "src").mkdir(exist_ok=True)
        (self.project_root / "src" / "app.py").write_text("UMA searchable phrase\\n", encoding="utf-8")
        query = "?project_id=" + self.project["id"] + "&q=searchable"
        status, raw = self.request("/api/workspace/search" + query)
        self.assertEqual(status, 200, raw.decode("utf-8"))
        payload = json.loads(raw)
        self.assertEqual(payload["results"][0]["path"], "src/app.py")
        self.assertEqual(payload["results"][0]["line"], 1)

    def test_project_switch_requires_same_local_origin(self):
        second_root = self.root / "second-project"
        second_root.mkdir()
        second = self.projects.add("Segundo proyecto", str(second_root))
        status, _ = self.request("/api/projects/active", "POST",
                                 {"Content-Type": "application/json"}, {"project_id": second["id"]})
        self.assertEqual(status, 403)
        status, raw = self.request("/api/projects/active", "POST",
                                   {"Origin": self.url, "Content-Type": "application/json"},
                                   {"project_id": second["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["id"], second["id"])
        self.assertEqual(self.projects.active_id, second["id"])

    def test_terminal_session_uses_registered_project_context(self):
        status, raw = self.request("/api/terminal/sessions", "POST",
                                   {"Origin": self.url, "Content-Type": "application/json"},
                                   {"project_id": self.project["id"]})
        self.assertEqual(status, 201)
        session = json.loads(raw)
        self.assertEqual(session["project_id"], self.project["id"])
        self.assertEqual(session["project_name"], "Proyecto real")


    def test_queue_api_returns_only_bounded_counts(self):
        status, raw = self.request("/api/queue")
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(data["active"], 3)
        self.assertEqual(data["counts"]["completed"], 7)
        self.assertNotIn("steps", data)

    def test_local_operator_can_cancel_job_but_requires_same_origin(self):
        job_id = "a" * 24
        status, _ = self.request("/api/jobs/" + job_id + "/cancel", "POST",
                                 {"Content-Type": "application/json"}, {})
        self.assertEqual(status, 403)
        status, raw = self.request("/api/jobs/" + job_id + "/cancel", "POST",
                                   {"Origin": self.url, "Content-Type": "application/json"}, {})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["status"], "cancelled")


    def test_backend_5xx_response_gets_copyable_diagnostic_identifier(self):
        self.bridge.fail = True
        status, raw = self.request("/api/queue")
        self.assertEqual(status, 503)
        payload = json.loads(raw)
        self.assertRegex(payload["diagnostic_id"], r"^UMA-\d{8}-[A-F0-9]{6}$")
        self.assertIn("simulated bridge failure", payload["error"])
        status, raw = self.request("/api/diagnostics")
        self.assertEqual(status, 200)
        reports = json.loads(raw)["reports"]
        self.assertEqual(reports[0]["id"], payload["diagnostic_id"])
        self.assertEqual(reports[0]["source"], "backend")


    def test_projects_api_returns_safe_service_error_when_registry_is_damaged(self):
        with patch.object(self.projects, "refresh", side_effect=ProjectError("registry damaged")):
            status, raw = self.request("/api/projects")
        self.assertEqual(status, 503)
        payload = json.loads(raw)
        self.assertIn("requiere revisión", payload["error"])
        self.assertNotIn(str(self.project_root), raw.decode("utf-8"))

    def test_projects_api_refreshes_registry_written_by_separate_cli_process(self):
        second_root = self.root / "external-project"
        second_root.mkdir()
        external_registry = ProjectRegistry(self.state)
        second = external_registry.add("Proyecto externo", str(second_root))
        external_registry.activate(second["id"])
        status, raw = self.request("/api/projects")
        self.assertEqual(status, 200)
        payload = json.loads(raw)
        self.assertEqual(payload["active_id"], second["id"])
        self.assertIn(second["id"], {item["id"] for item in payload["projects"]})


    def test_android_local_api_requires_ephemeral_token_but_static_assets_do_not(self):
        token = "android-local-token-" + "x" * 32
        secure_server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.dist, self.bridge, self.terminal, self.projects,
                         DiagnosticStore(self.state / "secure-diagnostics"),
                         AgentRegistry(self.state), local_token=token)
        )
        secure_server.daemon_threads = True
        thread = threading.Thread(target=secure_server.serve_forever, daemon=True)
        thread.start()
        url = "http://127.0.0.1:%d" % secure_server.server_address[1]
        try:
            request = urllib.request.Request(url + "/api/status", headers={"Origin": url})
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(request, timeout=3)
            self.assertEqual(error.exception.code, 403)
            request = urllib.request.Request(url + "/api/status", headers={
                "Origin": url, "X-UMA-Local-Token": token})
            with urllib.request.urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 200)
            request = urllib.request.Request(url + "/", headers={"Host": "127.0.0.1:%d" % secure_server.server_address[1]})
            with urllib.request.urlopen(request, timeout=3) as response:
                self.assertEqual(response.status, 200)
        finally:
            secure_server.shutdown()
            secure_server.server_close()
            thread.join(timeout=2)


    def test_workspace_recovery_catalog_requires_matching_project_and_is_read_only(self):
        query = "?project_id=" + self.project["id"] + "&limit=20&offset=0"
        status, raw = self.request("/api/workspace/recovery" + query)
        self.assertEqual(status, 200, raw.decode("utf-8"))
        data = json.loads(raw)
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["versions"][0]["path"], "deleted.py")
        self.assertEqual(data["versions"][0]["current_state"], "deleted")
        self.bridge.project_fingerprint = "wrong"
        status, _ = self.request("/api/workspace/recovery" + query)
        self.assertEqual(status, 409)

    def test_workspace_retention_preview_requires_matching_project_and_is_read_only(self):
        query = ("?project_id=" + self.project["id"]
                 + "&keep_latest_per_path=3&older_than_days=45")
        status, raw = self.request("/api/workspace/retention/preview" + query)
        self.assertEqual(status, 200, raw.decode("utf-8"))
        data = json.loads(raw)
        self.assertTrue(data["dry_run"])
        self.assertFalse(data["deletion_enabled"])
        self.assertEqual(data["protected_count"], 1)
        self.bridge.project_fingerprint = "wrong"
        status, _ = self.request("/api/workspace/retention/preview" + query)
        self.assertEqual(status, 409)
        self.bridge.project_fingerprint = hashlib.sha256(
            str(self.project_root.resolve()).encode("utf-8")
        ).hexdigest()
        status, _ = self.request(
            "/api/workspace/retention/preview?project_id=" + self.project["id"]
            + "&keep_latest_per_path=101")
        self.assertEqual(status, 400)

    def test_workspace_restore_submits_approved_job_without_browser_write(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        original = b"print('real project')"
        digest = hashlib.sha256(original).hexdigest()
        status, raw = self.request(
            "/api/workspace/restore", "POST", headers,
            {"project_id": self.project["id"], "path": "main.py",
             "backup_id": "100-0123456789abcdef-main.blob", "expected_sha256": digest}
        )
        self.assertEqual(status, 202, raw.decode("utf-8"))
        result = json.loads(raw)
        self.assertTrue(result["approval_required"])
        self.assertEqual(result["job_id"], "b" * 24)
        self.assertEqual((self.project_root / "main.py").read_bytes(), original)
        step = self.bridge.submissions[-1]["steps"][0]
        self.assertEqual(step["op"], "restore")
        self.assertEqual(step["backup_id"], "100-0123456789abcdef-main.blob")

    def test_workspace_restore_rejects_wrong_project_binding_and_stale_hash(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        payload = {"project_id": self.project["id"], "path": "main.py",
                   "backup_id": "100-0123456789abcdef-main.blob",
                   "expected_sha256": hashlib.sha256(b"print('real project')").hexdigest()}
        self.bridge.project_fingerprint = "wrong"
        status, _ = self.request("/api/workspace/restore", "POST", headers, payload)
        self.assertEqual(status, 409)
        self.bridge.project_fingerprint = hashlib.sha256(str(self.project_root.resolve()).encode("utf-8")).hexdigest()
        payload["expected_sha256"] = "0" * 64
        status, _ = self.request("/api/workspace/restore", "POST", headers, payload)
        self.assertEqual(status, 409)
        self.assertEqual(self.bridge.submissions, [])

    def test_package_metadata_api_uses_detected_manager_and_local_query(self):
        manager = Manager("apt", "/usr/bin/apt", "debian",
                          ("install", "{name}"), ("remove", "{name}"),
                          ("search", "{name}"), ("update",), ("upgrade",), ("list",))
        payload = {"schema_version": 1, "manager": "apt", "query": "python",
                   "status": "found", "cache_only": True, "network_access": False,
                   "records": ["python3 - interpreter"]}
        with patch("uma_console.detect_managers", return_value=[manager]), \
             patch("uma_console.query_package_metadata", return_value=payload) as query:
            status, raw = self.request("/api/packages/metadata?manager=apt&package=python")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)["status"], "found")
        query.assert_called_once_with("apt", "python", detail=False)

    def test_package_metadata_api_rejects_undetected_manager(self):
        with patch("uma_console.detect_managers", return_value=[]):
            status, raw = self.request("/api/packages/metadata?manager=apt&package=python")
        self.assertEqual(status, 400)
        self.assertIn("no está detectado", json.loads(raw)["error"])

    def test_package_dependency_resolver_api_is_local_and_bounded(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        manager = Manager("apt", "/usr/bin/apt", "debian",
                          ("install", "{name}"), ("remove", "{name}"),
                          ("search", "{name}"), ("update",), ("upgrade",), ("list",))
        result = {"schema_version": 1, "status": "partial", "manager": "apt",
                  "root": "python3", "nodes": [{"name": "python3"}],
                  "edges": [], "unresolved": [], "cycles": [],
                  "network_access": False, "execution_enabled": False, "dry_run": True}
        with patch("uma_console.detect_managers", return_value=[manager]), \
             patch("uma_console.resolve_package_dependencies", return_value=result) as resolve:
            status, raw = self.request("/api/packages/resolve", "POST", headers,
                                       {"manager": "apt", "package": "python3"})
        self.assertEqual(status, 200, raw.decode("utf-8"))
        self.assertFalse(json.loads(raw)["execution_enabled"])
        resolve.assert_called_once_with("apt", "python3")

    def test_package_dependency_resolver_api_rejects_cross_origin(self):
        manager = Manager("apt", "/usr/bin/apt", "debian",
                          ("install", "{name}"), ("remove", "{name}"),
                          ("search", "{name}"), ("update",), ("upgrade",), ("list",))
        with patch("uma_console.detect_managers", return_value=[manager]), \
             patch("uma_console.resolve_package_dependencies") as resolve:
            status, raw = self.request("/api/packages/resolve", "POST",
                                       {"Origin": "http://evil.example", "Content-Type": "application/json"},
                                       {"manager": "apt", "package": "python3"})
        self.assertEqual(status, 403)
        resolve.assert_not_called()

    def test_package_dependency_resolver_api_rejects_undetected_manager(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        with patch("uma_console.detect_managers", return_value=[]), \
             patch("uma_console.resolve_package_dependencies") as resolve:
            status, raw = self.request("/api/packages/resolve", "POST", headers,
                                       {"manager": "apt", "package": "python3"})
        self.assertEqual(status, 400)
        resolve.assert_not_called()

    def test_package_audit_api_returns_read_only_installed_state(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        manager = Manager("apt", "/usr/bin/apt", "debian",
                          ("install", "{name}"), ("remove", "{name}"),
                          ("search", "{name}"), ("update",), ("upgrade",), ("list",))
        result = {"schema_version": 1, "manager": "apt", "root": "python3",
                  "graph_status": "complete", "installed_packages": [
                      {"package": "python3", "status": "installed", "version": "3.11"}
                  ], "installed_count": 1, "missing_packages": [],
                  "unknown_packages": [], "conflict_checks": [],
                  "declared_conflicts_installed": [], "checks": 1,
                  "network_access": False, "execution_enabled": False, "dry_run": True}
        with patch("uma_console.detect_managers", return_value=[manager]), \
             patch("uma_console.audit_package_dependencies", return_value=result) as audit:
            status, raw = self.request("/api/packages/audit", "POST", headers,
                                       {"manager": "apt", "package": "python3"})
        self.assertEqual(status, 200, raw.decode("utf-8"))
        self.assertEqual(json.loads(raw)["installed_count"], 1)
        self.assertFalse(json.loads(raw)["execution_enabled"])
        audit.assert_called_once_with("apt", "python3")

    def test_package_audit_api_rejects_cross_origin(self):
        with patch("uma_console.audit_package_dependencies") as audit:
            status, _ = self.request("/api/packages/audit", "POST",
                                     {"Origin": "https://attacker.example",
                                      "Content-Type": "application/json"},
                                     {"manager": "apt", "package": "python3"})
        self.assertEqual(status, 403)
        audit.assert_not_called()

    def test_package_audit_api_rejects_undetected_manager(self):
        headers = {"Origin": self.url, "Content-Type": "application/json"}
        with patch("uma_console.detect_managers", return_value=[]), \
             patch("uma_console.audit_package_dependencies") as audit:
            status, _ = self.request("/api/packages/audit", "POST", headers,
                                     {"manager": "apt", "package": "python3"})
        self.assertEqual(status, 400)
        audit.assert_not_called()

if __name__ == "__main__":
    unittest.main()
