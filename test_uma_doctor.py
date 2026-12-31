import os
import tempfile
import unittest
from pathlib import Path

from uma_doctor import inspect_token, diagnose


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

    def test_diagnose_returns_structured_local_results(self):
        rows = diagnose(self.root / "state", self.root)
        self.assertTrue(rows)
        self.assertTrue(all(len(row) == 3 for row in rows))
        self.assertTrue(any(row[1] == "Token Agent Bridge" for row in rows))


if __name__ == "__main__":
    unittest.main()
