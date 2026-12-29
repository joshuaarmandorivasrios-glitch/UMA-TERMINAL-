import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from uma_relay import RelayStore, make_handler
from http.server import ThreadingHTTPServer
import hashlib


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = RelayStore(str(Path(self.tmp.name) / "relay.sqlite3"))
        self.enroll = "e" * 48
        self.control = "c" * 48
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(
            self.store, hashlib.sha256(self.enroll.encode()).digest(),
            hashlib.sha256(self.control.encode()).digest()))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.store.close()
        self.tmp.cleanup()

    def request(self, method, path, data=None, headers=None):
        raw = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=raw, method=method, headers=headers or {})
        if raw:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=3) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def test_enroll_requires_pairing_secret(self):
        status, _ = self.request("POST", "/v1/enroll", {"name":"phone"}, {"X-UMA-Enroll":"wrong"})
        self.assertEqual(status, 401)
        status, data = self.request("POST", "/v1/enroll", {"name":"phone"}, {"X-UMA-Enroll":self.enroll})
        self.assertEqual(status, 201)
        self.assertIn("device_token", data)

    def test_command_round_trip_and_device_isolation(self):
        _, enrolled = self.request("POST", "/v1/enroll", {"name":"phone"}, {"X-UMA-Enroll":self.enroll})
        device_token = enrolled["device_token"]
        auth = {"Authorization":"Bearer " + self.control}
        status, queued = self.request("POST", "/v1/control/commands", {
            "device_id":enrolled["device_id"],
            "command":{"title":"readme","steps":[{"op":"list","path":"."}]}
        }, auth)
        self.assertEqual(status, 202)
        status, polled = self.request("GET", "/v1/device/poll", headers={"Authorization":"Bearer "+device_token})
        self.assertEqual(status, 200)
        self.assertEqual(polled["commands"][0]["id"], queued["id"])
        status, result = self.request("POST", "/v1/device/commands/"+queued["id"]+"/result",
            {"status":"completed","summary":"ok"}, {"Authorization":"Bearer "+device_token})
        self.assertEqual(status, 200)
        status, fetched = self.request("GET", "/v1/control/commands/"+queued["id"], headers=auth)
        self.assertEqual(status, 200)
        self.assertEqual(fetched["command"]["status"], "completed")

    def test_expired_delivery_is_retried(self):
        enrolled = self.store.enroll("phone")
        queued = self.store.queue(enrolled["device_id"], {
            "title": "retry", "steps": [{"op": "list", "path": "."}]
        })
        first = self.store.poll(enrolled["device_id"])
        self.assertEqual(first[0]["id"], queued["id"])
        self.store.db.execute("UPDATE commands SET delivered=0 WHERE id=?", (queued["id"],))
        second = self.store.poll(enrolled["device_id"])
        self.assertEqual(second[0]["id"], queued["id"])
        row = self.store.command(queued["id"])
        self.assertGreater(row["delivered"], 0)

    def test_device_revocation_and_control_events(self):
        _, enrolled = self.request("POST", "/v1/enroll", {"name":"phone"}, {"X-UMA-Enroll":self.enroll})
        device_auth = {"Authorization":"Bearer " + enrolled["device_token"]}
        control_auth = {"Authorization":"Bearer " + self.control}
        status, _ = self.request("GET", "/v1/device/poll", headers=device_auth)
        self.assertEqual(status, 200)
        status, events = self.request("GET", "/v1/control/events", headers=control_auth)
        self.assertEqual(status, 200)
        self.assertTrue(any(x["kind"] == "device.enrolled" for x in events["events"]))
        status, revoked = self.request("POST", "/v1/control/devices/" + enrolled["device_id"] + "/revoke", {}, control_auth)
        self.assertEqual(status, 200)
        self.assertTrue(revoked["revoked"])
        status, _ = self.request("GET", "/v1/device/poll", headers=device_auth)
        self.assertEqual(status, 401)

    def test_shell_string_rejected(self):
        _, enrolled = self.request("POST", "/v1/enroll", {"name":"phone"}, {"X-UMA-Enroll":self.enroll})
        status, _ = self.request("POST", "/v1/control/commands", {
            "device_id":enrolled["device_id"],
            "command":{"title":"bad","steps":[{"op":"exec","command":"rm -rf /"}]}
        }, {"Authorization":"Bearer "+self.control})
        self.assertEqual(status, 400)

    def test_control_auth_required(self):
        status, _ = self.request("GET", "/v1/control/devices")
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
