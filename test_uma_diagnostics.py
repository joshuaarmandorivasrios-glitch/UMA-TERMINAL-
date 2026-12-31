import json
import tempfile
import unittest
from pathlib import Path

from uma_diagnostics import DiagnosticStore, sanitize


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = DiagnosticStore(Path(self.tmp.name) / "state")

    def tearDown(self):
        self.tmp.cleanup()

    def test_report_has_copyable_stable_identifier_and_is_persistent(self):
        item = self.store.report({"source":"browser","kind":"TypeError","message":"Cannot read property","stack":"at app.js:4","route":"/agents"})
        self.assertRegex(item["id"], r"^UMA-\d{8}-[A-F0-9]{6}$")
        self.assertEqual(self.store.list_reports()["reports"][0]["id"], item["id"])
        second = DiagnosticStore(Path(self.tmp.name) / "state")
        self.assertEqual(second.list_reports()["total"], 1)

    def test_secrets_are_redacted(self):
        item = self.store.report({"message":"Authorization: Bearer abcdef123456 token=supersecret https://user:pass@example.com"})
        encoded = json.dumps(item)
        for secret in ("abcdef123456", "supersecret", "user:pass"):
            self.assertNotIn(secret, encoded)

    def test_report_sizes_and_history_are_bounded(self):
        for i in range(205):
            self.store.report({"message":"error " + str(i)})
        result = self.store.list_reports(100)
        self.assertEqual(len(result["reports"]), 100)
        self.assertEqual(result["total"], 200)

    def test_backend_source_is_preserved(self):
        item = self.store.report({"source":"backend","kind":"ValueError","message":"backend failed"})
        self.assertEqual(item["source"], "backend")

    def test_invalid_source_is_normalized(self):
        item = self.store.report({"source":"remote attacker","message":"bad"})
        self.assertEqual(item["source"], "browser")


    def test_extended_secret_formats_and_jwt_are_redacted(self):
        jwt = "eyJabcdefghijk.eyJabcdefghijk.eyJabcdefghijk"
        item = self.store.report({"message":
            "x-api-key=api-secret-123 cookie=session-secret " + jwt +
            " https://example.test/path?auth=auth-secret"})
        encoded = json.dumps(item)
        for secret in ("api-secret-123", "session-secret", "auth-secret", jwt):
            self.assertNotIn(secret, encoded)
        self.assertIn("[REDACTED_JWT]", encoded)


    def test_api_source_is_preserved_for_failed_requests(self):
        item = self.store.report({"source":"api","kind":"HTTP_503","message":"API unavailable","route":"/api/agents"})
        self.assertEqual(item["source"], "api")


    def test_diagnostic_store_rejects_symlink_and_corrupt_state_without_overwriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.json"
            outside.write_text("[]", encoding="utf-8")
            state = root / "state"
            state.mkdir()
            path = state / "diagnostics.json"
            try:
                path.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            store = DiagnosticStore(state)
            with self.assertRaises(RuntimeError):
                store.list_reports()
            self.assertEqual(outside.read_text(encoding="utf-8"), "[]")
            path.unlink()
            path.write_text("{broken", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                store.report({"message": "must not overwrite"})
            self.assertEqual(path.read_text(encoding="utf-8"), "{broken")


if __name__ == "__main__":
    unittest.main()
