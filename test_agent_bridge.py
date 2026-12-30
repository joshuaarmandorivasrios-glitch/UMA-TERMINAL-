import hashlib
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from agent_bridge import make_handler
from agent_runtime import AgentRuntime


class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.root = base / "project"
        cls.root.mkdir()
        cls.runtime = AgentRuntime(cls.root, base / "state", "agent-token-for-test-123456789")
        cls.approval = "human-approval-token-123456789"
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(cls.runtime, hashlib.sha256(cls.approval.encode()).digest())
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


if __name__ == "__main__":
    unittest.main()
