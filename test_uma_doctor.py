import os
import tempfile
import unittest
from pathlib import Path

from uma_doctor import inspect_token, diagnose
from uma_audit import HashChainAuditLog


class UmaDoctorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_private_token_is_detected_without_displaying_it(self):
        path = self.root / "agent.token"
        path.write_text("a" * 40, encoding="utf-8")
        path.chmod(0o600)
        ok, detail, token = inspect_token(path)
        self.assertTrue(ok)
        self.assertEqual(detail, "archivo privado válido")
        self.assertEqual(token, "a" * 40)

    def test_world_readable_token_is_rejected(self):
        path = self.root / "agent.token"
        path.write_text("a" * 40, encoding="utf-8")
        path.chmod(0o644)
        ok, detail, token = inspect_token(path)
        self.assertFalse(ok)
        self.assertIn("permisos", detail)
        self.assertIsNone(token)

    def test_symlink_token_is_rejected(self):
        target = self.root / "target"
        target.write_text("a" * 40, encoding="utf-8")
        target.chmod(0o600)
        link = self.root / "agent.token"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        ok, _, token = inspect_token(link)
        self.assertFalse(ok)
        self.assertIsNone(token)

    def test_missing_token_is_reported_without_crashing(self):
        ok, detail, token = inspect_token(self.root / "missing.token")
        self.assertFalse(ok)
        self.assertEqual(detail, "no existe")
        self.assertIsNone(token)

    def test_diagnose_checks_project_runner_and_audit_integrity(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        audit = HashChainAuditLog(state / "agent-audit.jsonl")
        audit.append({"type": "doctor-test"})
        rows = diagnose(state, self.root)
        self.assertTrue(any(row[1] == "Código uma_run.py" for row in rows))
        audit_row = next(row for row in rows if row[1] == "Auditoría local")
        self.assertEqual(audit_row[0], "OK")
        self.assertIn("1 registro", audit_row[2])

    def test_diagnose_reports_corrupt_audit_without_overwriting_it(self):
        state = self.root / "state"
        state.mkdir(mode=0o700)
        audit_path = state / "agent-audit.jsonl"
        audit_path.write_text("corrupt\n", encoding="utf-8")
        audit_path.chmod(0o600)
        rows = diagnose(state, self.root)
        audit_row = next(row for row in rows if row[1] == "Auditoría local")
        self.assertEqual(audit_row[0], "ERROR")
        self.assertEqual(audit_path.read_text(encoding="utf-8"), "corrupt\n")

    def test_diagnose_returns_structured_local_results(self):
        rows = diagnose(self.root / "state", self.root)
        self.assertTrue(rows)
        self.assertTrue(all(len(row) == 3 for row in rows))
        self.assertTrue(any(row[1] == "Token Agent Bridge" for row in rows))

    def test_diagnose_checks_react_operations_studio_assets(self):
        app = self.root / "apps" / "web"
        source = app / "src"
        source.mkdir(parents=True)
        for name in ("package.json", "package-lock.json", "index.html", "vite.config.ts"):
            (app / name).write_text("{}", encoding="utf-8")
        for name in ("App.tsx", "TerminalView.tsx", "styles.css", "main.tsx"):
            (source / name).write_text("source", encoding="utf-8")
        rows = diagnose(self.root / "state", self.root)
        studio = next(row for row in rows if row[1] == "Recursos Operations Studio")
        self.assertEqual(studio[0], "OK")

    def test_diagnose_reports_vite_and_api_ports_separately(self):
        source = Path(__file__).resolve().parent / "uma_doctor.py"
        code = source.read_text(encoding="utf-8")
        self.assertIn('port_open(4174)', code)
        self.assertIn('port_open(5173)', code)
        self.assertIn('Operations Studio (5173)', code)
        self.assertIn('API de consola (4174)', code)


if __name__ == "__main__":
    unittest.main()
