import json, os, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error
from pathlib import Path
from core import Core, digest

class MCP(unittest.TestCase):
    @classmethod
    def setUpClass(c):
        c.d = tempfile.TemporaryDirectory(); c.p = Path(c.d.name, "p"); c.p.mkdir()
        c.core = Core(c.p, Path(c.d.name, "s")); c.t = c.core.add_client("chatgpt", 2); c.ro = c.core.add_client("nova", 0)
        (c.core.state / "panel.hash").write_text(digest("adm"))
        c.env = {**os.environ, "UMA_STATE": str(c.core.state), "PORT": "8765"}
        c.s = subprocess.Popen([sys.executable, "server.py", str(c.p)], env=c.env, stdout=subprocess.PIPE)
        c.s.stdout.readline(); time.sleep(0.5)
    @classmethod
    def tearDownClass(c): c.s.kill(); c.s.wait(); c.s.stdout.close(); c.d.cleanup()

    def post(self, body, headers, path="/mcp"):
        r = urllib.request.Request("http://127.0.0.1:8765" + path, json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read() or "null")
        except urllib.error.HTTPError as e: e.close(); return e.code, None
    def call(self, name, args, token=None):
        m = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        return self.post(m, {"Authorization": "Bearer " + (token or self.t)})[1]["result"]

    def wait(self, fn, want):
        end = time.time() + 20
        while time.time() < end:
            r = fn()
            if (r["exit_code"] is not None) if want is None else (r is True if want is True else want in r): return r
            time.sleep(0.05)
        self.fail("tiempo agotado")

    def test_flow(self):
        h = {"Authorization": "Bearer " + self.t}
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
        self.assertEqual(self.post(init, h)[1]["result"]["serverInfo"]["name"], "UMA")
        self.assertEqual(self.post(init, {})[0], 401)
        self.assertEqual(self.post(init, {**h, "Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.post(init, {}, f"/{self.t}/mcp")[0], 401)  # sin tokens en URL
        self.assertEqual(len(self.post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, h)[1]["result"]["tools"]), 21)
        self.assertTrue(self.call("filesystem_write", {"path": "a", "text": "x"}, self.ro)["isError"])
        args = {"argv": [sys.executable, "-c", "print('hola')"]}
        msg = self.call("terminal_execute", args)["content"][0]["text"]
        key = msg.split("aprobación ")[1].split(";")[0]
        self.assertEqual(self.post({"action": "approve", "value": key}, h, "/api/action")[0], 401)
        self.assertEqual(self.post({"action": "approve", "value": key}, {"X-Admin": "adm"}, "/api/action")[0], 200)
        pid = self.call("terminal_execute", args)["content"][0]["text"]; 
        self.assertIn("hola", self.wait(lambda: self.call("terminal_get_output", {"pid": pid})["content"][0]["text"], '"exit_code": 0'))
        self.assertIn("error", self.post({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "filesystem_list", "arguments": {"project": "otro"}}}, h)[1])
        self.assertTrue(self.call("terminal_execute", args)["isError"])

    def test_stdio(self):
        r = subprocess.run([sys.executable, "server.py", str(self.p), "--stdio"], env={**self.env, "UMA_TOKEN": self.t},
            input='{"jsonrpc":"2.0","id":1,"method":"ping"}\n', capture_output=True, text=True, timeout=20)
        self.assertEqual(json.loads(r.stdout)["result"], {})

    def test_panel_and_tasks(self):
        a = {"X-Admin": "adm"}
        run = {"action": "run", "value": "git --version"}
        self.assertEqual(self.post(run, {"Authorization": "Bearer " + self.t}, "/api/action")[0], 401)
        pid = self.post(run, a, "/api/action")[1]["result"]
        out = self.wait(lambda: self.post({"action": "output", "value": pid}, a, "/api/action")[1]["result"], None)
        self.assertEqual(out["exit_code"], 0)
        self.post({"action": "task_add", "value": "git --version", "minutes": 1}, a, "/api/action"); 
        self.wait(lambda: "last" in (self.core.state / "tasks.json").read_text(), True)
        with self.assertRaises(Exception): self.core.add_client("humano", 2)

unittest.main()
