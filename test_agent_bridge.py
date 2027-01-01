import hashlib
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from pathlib import Path

from agent_bridge import make_handler, validate_bind_host, validate_credential_paths, read_private_token, write_private_token
from agent_runtime import AgentRuntime
from uma_scheduler import LocalScheduler


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.root = base / "project"
        cls.root.mkdir()
        cls.runtime = AgentRuntime(cls.root, base / "state", "agent-token-for-test-123456789")
        cls.scheduler = LocalScheduler(cls.runtime, base / "state")
        cls.approval = "human-approval-token-123456789"
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(cls.runtime, hashlib.sha256(cls.approval.encode()).digest(), cls.scheduler)
        )
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = "http://127.0.0.1:%d" % cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.tmp.cleanup()

    def request(self, method, path, data=None, agent=True, human=False):
        headers = {}
        if agent:
            headers["Authorization"] = "Bearer agent-token-for-test-123456789"
        if human:
            headers["X-UMA-Approval"] = self.approval
        raw = None if data is None else json.dumps(data).encode()
        if raw is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url + path, data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_agent_bridge_refuses_non_loopback_bind_addresses(self):
        self.assertEqual(validate_bind_host("127.0.0.1"), "127.0.0.1")
        for host in ("0.0.0.0", "192.168.1.20", "::1", "localhost"):
            with self.assertRaises(ValueError):
                validate_bind_host(host)

    def test_private_token_helpers_reject_symlinks_and_preserve_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            token_path = root / "agent.token"
            write_private_token(token_path, "a" * 40)
            self.assertEqual(read_private_token(token_path), "a" * 40)
            self.assertEqual(token_path.stat().st_mode & 0o777, 0o600)
            outside = root / "outside.token"
            outside.write_text("b" * 40, encoding="utf-8")
            outside.chmod(0o600)
            link = root / "linked.token"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(ValueError):
                read_private_token(link)

    def test_private_token_helpers_reject_symlinked_parent_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            outside = base / "outside"
            outside.mkdir()
            link = base / "linked-parent"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            victim = outside / "token"
            victim.write_text("unchanged", encoding="utf-8")
            victim.chmod(0o600)
            with self.assertRaises(ValueError):
                read_private_token(link / "token")
            with self.assertRaises(ValueError):
                write_private_token(link / "token", "c" * 40)
            self.assertEqual(victim.read_text(encoding="utf-8"), "unchanged")

    def test_credential_paths_must_be_separate_and_outside_project(self):
        with self.assertRaises(ValueError):
            validate_credential_paths(self.root, self.root / "agent.token", self.root / "approval.token")
        shared = self.root.parent / "shared.token"
        with self.assertRaises(ValueError):
            validate_credential_paths(self.root, shared, shared)
        agent = self.root.parent / "agent.token"
        approval = self.root.parent / "approval.token"
        root, agent_path, approval_path = validate_credential_paths(self.root, agent, approval)
        self.assertEqual(root, self.root.resolve())
        self.assertNotEqual(agent_path, approval_path)

    def test_workspace_recovery_catalog_endpoint_is_authenticated(self):
        backup = self.runtime._store_backup("deleted.py", b"old", "deleted.py", "delete")
        status, catalog = self.request("GET", "/v1/workspace/recovery?limit=10&offset=0")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(catalog["count"], 1)
        matching = [row for row in catalog["versions"] if row["id"] == backup.name]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["current_state"], "deleted")
        status, _ = self.request("GET", "/v1/workspace/recovery", agent=False)
        self.assertEqual(status, 401)
        status, _ = self.request("GET", "/v1/workspace/recovery?limit=101")
        self.assertEqual(status, 400)

    def test_workspace_retention_preview_endpoint_is_authenticated_and_bounded(self):
        self.runtime._store_backup("old.py", b"old", "old.py", "overwrite")
        status, preview = self.request(
            "GET", "/v1/workspace/retention/preview?keep_latest_per_path=1&older_than_days=30")
        self.assertEqual(status, 200)
        self.assertTrue(preview["dry_run"])
        self.assertFalse(preview["deletion_enabled"])
        status, _ = self.request("GET", "/v1/workspace/retention/preview", agent=False)
        self.assertEqual(status, 401)
        status, _ = self.request(
            "GET", "/v1/workspace/retention/preview?keep_latest_per_path=101")
        self.assertEqual(status, 400)

    def test_workspace_history_endpoint_is_authenticated_and_bounded(self):
        (self.root / "history.txt").write_text("old", encoding="utf-8")
        digest = hashlib.sha256(b"old").hexdigest()
        self.runtime._execute({"op": "write", "path": "history.txt", "text": "new",
                               "expected_sha256": digest})
        status, history = self.request("GET", "/v1/workspace/history?path=history.txt")
        self.assertEqual(status, 200)
        self.assertEqual(history["count"], 1)
        self.assertEqual(history["versions"][0]["integrity"], "ok")
        status, _ = self.request("GET", "/v1/workspace/history?path=history.txt", agent=False)
        self.assertEqual(status, 401)
        status, _ = self.request("GET", "/v1/workspace/history?path=../outside")
        self.assertEqual(status, 400)

    def test_workspace_endpoints_require_agent_auth_and_block_secret_paths(self):
        (self.root / "readme.txt").write_text("UMA workspace", encoding="utf-8")
        status, listing = self.request("GET", "/v1/workspace/list")
        self.assertEqual(status, 200)
        self.assertIn("readme.txt", [x["name"] for x in listing["entries"]])
        status, data = self.request("GET", "/v1/workspace/read?path=readme.txt")
        self.assertEqual(status, 200)
        self.assertEqual(data["content"], "UMA workspace")
        status, _ = self.request("GET", "/v1/workspace/read?path=.env")
        self.assertEqual(status, 400)
        status, _ = self.request("GET", "/v1/workspace/list", agent=False)
        self.assertEqual(status, 401)

    def test_storage_errors_return_service_unavailable_not_bad_request(self):
        with patch.object(self.runtime, "queue_stats", side_effect=OSError("private disk path")):
            status, payload = self.request("GET", "/v1/queue")
        self.assertEqual(status, 503)
        self.assertEqual(payload["error"], "almacenamiento local no disponible")
        self.assertNotIn("private disk path", json.dumps(payload))

        with patch.object(self.runtime, "events", side_effect=OSError("private event path")):
            status, payload = self.request("GET", "/v1/events")
        self.assertEqual(status, 503)
        self.assertEqual(payload["error"], "almacenamiento local no disponible")

    def test_auth_and_human_approval_are_separate(self):
        status, _ = self.request("GET", "/health", agent=False)
        self.assertEqual(status, 401)

        status, created = self.request("POST", "/v1/jobs", {
            "title": "crear",
            "steps": [{"op": "write", "path": "new.txt", "text": "ok"}]
        })
        self.assertIn(status, (200, 202))
        job_id = created["job"]["id"]

        end = time.time() + 5
        pending = None
        while time.time() < end:
            status, detail = self.request("GET", "/v1/jobs/" + job_id)
            pending = detail.get("pending_approval")
            if pending:
                break
            time.sleep(0.02)
        self.assertIsNotNone(pending)

        status, _ = self.request("POST", "/v1/jobs/" + job_id + "/approve", {
            "step_index": pending["index"], "fingerprint": pending["fingerprint"]
        })
        self.assertEqual(status, 403)

        status, _ = self.request("POST", "/v1/jobs/" + job_id + "/approve", {
            "step_index": pending["index"], "fingerprint": pending["fingerprint"]
        }, human=True)
        self.assertEqual(status, 200)

        end = time.time() + 5
        while time.time() < end:
            job = self.runtime.get(job_id)
            if job["status"] == "completed":
                break
            time.sleep(0.02)
        self.assertEqual(job["status"], "completed")
        self.assertEqual((self.root / "new.txt").read_text(), "ok")


    def test_kill_switch_requires_human_token_and_blocks_new_jobs(self):
        status, data = self.request("GET", "/v1/safety")
        self.assertEqual(status, 200)
        self.assertFalse(data["kill_switch"])
        status, _ = self.request("POST", "/v1/safety/kill", {})
        self.assertEqual(status, 403)
        status, result = self.request("POST", "/v1/safety/kill", {}, human=True)
        self.assertEqual(status, 200)
        self.assertTrue(result["active"])
        status, _ = self.request("POST", "/v1/jobs", {
            "title": "no debe iniciar", "steps": [{"op": "list", "path": "."}]
        })
        self.assertEqual(status, 400)
        status, result = self.request("POST", "/v1/safety/release", {}, human=True)
        self.assertEqual(status, 200)
        self.assertFalse(result["active"])

    def test_schedule_management_requires_human_approval_and_starts_disabled(self):
        payload = {"title": "listar proyecto", "interval_seconds": 3600,
                   "steps": [{"op": "list", "path": "."}]}
        status, denied = self.request("POST", "/v1/schedules", payload)
        self.assertEqual(status, 403)
        status, created = self.request("POST", "/v1/schedules", payload, human=True)
        self.assertEqual(status, 201)
        schedule_id = created["schedule"]["id"]
        self.assertFalse(created["schedule"]["enabled"])
        status, listed = self.request("GET", "/v1/schedules")
        self.assertEqual(status, 200)
        self.assertEqual(listed["schedules"][0]["id"], schedule_id)
        status, _ = self.request("POST", "/v1/schedules/" + schedule_id + "/enable", {})
        self.assertEqual(status, 403)
        status, enabled = self.request("POST", "/v1/schedules/" + schedule_id + "/enable", {}, human=True)
        self.assertEqual(status, 200)
        self.assertTrue(enabled["schedule"]["enabled"])
        status, _ = self.request("POST", "/v1/schedules/" + schedule_id + "/disable", {}, human=True)
        self.assertEqual(status, 200)
        status, removed = self.request("POST", "/v1/schedules/" + schedule_id + "/remove", {}, human=True)
        self.assertEqual(status, 200)
        self.assertEqual(removed["removed"], schedule_id)

    def test_schedule_rejects_invalid_interval(self):
        status, _ = self.request("POST", "/v1/schedules", {
            "title": "rápida", "interval_seconds": 1,
            "steps": [{"op": "list", "path": "."}]
        }, human=True)
        self.assertEqual(status, 400)

    def test_health_does_not_disclose_absolute_project_path(self):
        status, data = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ready")
        self.assertNotIn("project", data)
        self.assertRegex(data.get("project_fingerprint", ""), r"^[a-f0-9]{64}$")
        self.assertNotIn(str(self.root), json.dumps(data))

    def test_capabilities_endpoint_reports_host_without_claiming_windows(self):
        status, data = self.request("GET", "/v1/capabilities")
        self.assertEqual(status, 200)
        self.assertIn(data["family"], ("posix", "windows", "unknown"))
        self.assertIn("windows_conpty_ready", data)

    def test_queue_endpoint_reports_worker_limits(self):
        status, data = self.request("GET", "/v1/queue")
        self.assertEqual(status, 200)
        self.assertEqual(data["max_workers"], 2)
        self.assertEqual(data["max_active"], 100)
        self.assertIn("queued", data["counts"])

    def test_cancel_endpoint_stops_running_job(self):
        import sys
        created_status, created = self.request("POST", "/v1/jobs", {
            "title": "cancelar proceso",
            "steps": [{"op": "exec", "argv": [sys.executable, "-c", "import time; time.sleep(30)"], "timeout": 60}]
        })
        self.assertIn(created_status, (200, 202))
        job_id = created["job"]["id"]
        end = time.time() + 5
        while time.time() < end and self.runtime.get(job_id)["status"] != "approval_required":
            time.sleep(0.02)
        pending = self.runtime.pending_approval(job_id)
        self.assertIsNotNone(pending)
        status, _ = self.request("POST", "/v1/jobs/" + job_id + "/approve", {
            "step_index": pending["index"], "fingerprint": pending["fingerprint"]
        }, human=True)
        self.assertEqual(status, 200)
        end = time.time() + 5
        while time.time() < end and self.runtime.get(job_id)["status"] != "running":
            time.sleep(0.02)
        status, result = self.request("POST", "/v1/jobs/" + job_id + "/cancel", {})
        self.assertEqual(status, 200)
        self.assertIn(result["job"]["status"], ("running", "cancelled"))
        end = time.time() + 5
        while time.time() < end and self.runtime.get(job_id)["status"] != "cancelled":
            time.sleep(0.02)
        self.assertEqual(self.runtime.get(job_id)["status"], "cancelled")

    def test_resume_endpoint_requires_human_token(self):
        job = self.runtime.submit("fallo recuperable", [{"op": "read", "path": "created-later.txt"}])
        end = time.time() + 5
        while time.time() < end and self.runtime.get(job["id"])["status"] != "failed":
            time.sleep(0.02)
        self.assertEqual(self.runtime.get(job["id"])["status"], "failed")
        (self.root / "created-later.txt").write_text("recuperado", encoding="utf-8")
        status, _ = self.request("POST", "/v1/jobs/" + job["id"] + "/resume", {})
        self.assertEqual(status, 403)
        status, result = self.request("POST", "/v1/jobs/" + job["id"] + "/resume", {}, human=True)
        self.assertEqual(status, 202)
        end = time.time() + 5
        while time.time() < end and self.runtime.get(job["id"])["status"] != "completed":
            time.sleep(0.02)
        self.assertEqual(self.runtime.get(job["id"])["status"], "completed")


if __name__ == "__main__":
    unittest.main()
