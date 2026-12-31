import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web" / "console"
REACT = ROOT / "apps" / "web"


class LocalConsoleAssetTests(unittest.TestCase):
    def test_required_fallback_assets_exist(self):
        for name in ("index.html", "app.js", "styles.css"):
            with self.subTest(name=name):
                self.assertTrue((WEB / name).is_file())
                self.assertGreater((WEB / name).stat().st_size, 0)

    def test_react_operations_studio_sources_exist(self):
        for path in ("package.json", "package-lock.json", "index.html",
                     "src/App.tsx", "src/TerminalView.tsx", "src/styles.css",
                     "vite.config.ts"):
            with self.subTest(path=path):
                target = REACT / path
                self.assertTrue(target.is_file())
                self.assertGreater(target.stat().st_size, 0)

    def test_vite_is_loopback_only_and_proxies_local_api(self):
        config = (REACT / "vite.config.ts").read_text(encoding="utf-8")
        self.assertIn('host: "127.0.0.1"', config)
        self.assertIn('target: "http://127.0.0.1:4174"', config)
        self.assertNotIn('host: "0.0.0.0"', config)

    def test_npm_scripts_never_bind_to_public_interfaces(self):
        package = (REACT / "package.json").read_text(encoding="utf-8")
        self.assertNotIn("0.0.0.0", package)
        self.assertIn('"dev": "vite --host 127.0.0.1"', package)
        self.assertIn('"preview": "vite preview --host 127.0.0.1"', package)

    def test_react_workspace_editor_uses_approval_gated_save_api(self):
        app = (REACT / "src" / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("/api/workspace/write", app)
        self.assertIn("expected_sha256", app)
        self.assertIn("Solicitar guardado", app)
        self.assertIn("agentctl approve", app)
        self.assertIn("APROBACIÓN PENDIENTE", app)
        css = (REACT / "src" / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".workspace-editor", css)
        self.assertIn(".workspace-save-bar", css)

    def test_launcher_uses_react_studio_and_local_ports(self):
        launcher = (ROOT / "uma-web.sh").read_text(encoding="utf-8")
        self.assertIn("npm ci --no-audit --no-fund", launcher)
        self.assertIn("npm run build", launcher)
        self.assertIn("127.0.0.1:4174", launcher)
        self.assertIn("127.0.0.1:5173", launcher)
        self.assertIn("--host 127.0.0.1", launcher)
        self.assertIn("stop-api", launcher)

    def test_fallback_console_keeps_terminal_lifecycle_contract(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn('sessions.filter(s=>s.status==="running")', js)
        self.assertIn('/api/terminal/close', js)
        self.assertIn('/api/terminal/delete', js)
        self.assertIn("Historial de terminales", js)
        self.assertIn("Terminal cerrada", js)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("eval(", js)


if __name__ == "__main__":
    unittest.main()
