import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web" / "console"


class LocalConsoleAssetTests(unittest.TestCase):
    def test_required_assets_exist(self):
        for name in ("index.html", "app.js", "styles.css"):
            with self.subTest(name=name):
                self.assertTrue((WEB / name).is_file())
                self.assertGreater((WEB / name).stat().st_size, 0)

    def test_entrypoint_uses_local_assets_only(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('src="/app.js"', html)
        self.assertIn('href="/styles.css"', html)
        self.assertNotRegex(html, r"https?://")

    def test_console_uses_real_local_api(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        for endpoint in ("/api/status", "/api/queue", "/api/jobs", "/api/projects",
                         "/api/terminal/sessions", "/api/terminal/read",
                         "/api/terminal/input", "/api/workspace/list",
                         "/api/workspace/read", "/api/git/", "/api/diagnostics"):
            with self.subTest(endpoint=endpoint):
                self.assertIn(endpoint, js)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("eval(", js)
        self.assertIn('sessions.filter(s=>s.status==="running")', js)
        self.assertIn('/api/terminal/close', js)
        self.assertIn('/api/terminal/delete', js)
        self.assertIn("Historial de terminales", js)
        self.assertIn("Terminal cerrada", js)

    def test_launcher_does_not_require_node_or_remote_host(self):
        launcher = (ROOT / "uma-web.sh").read_text(encoding="utf-8")
        self.assertIn("127.0.0.1:4174", launcher)
        self.assertNotIn("npm ci", launcher)
        self.assertNotIn("5173", launcher)


if __name__ == "__main__":
    unittest.main()
