import os
import tempfile
import unittest
from pathlib import Path

from relay_node import RelayNode, require_secure_url, require_local_bridge_url, read_private_text


class RelayNodeTests(unittest.TestCase):
    def test_public_summary_never_exports_file_text_or_stdout(self):
        job = {
            "status": "completed",
            "results": [
                {"index": 0, "op": "read", "result": {"text": "PRIVATE FILE CONTENT", "sha256": "abc"}},
                {"index": 1, "op": "exec", "result": {"exit_code": 0, "stdout": "PRIVATE OUTPUT", "stderr": ""}},
                {"index": 2, "op": "list", "result": ["secret-name.txt", "project.py"]},
            ],
        }
        summary = RelayNode.public_summary(job)
        encoded = str(summary)
        self.assertNotIn("PRIVATE FILE CONTENT", encoded)
        self.assertNotIn("PRIVATE OUTPUT", encoded)
        self.assertNotIn("secret-name.txt", encoded)
        self.assertEqual(summary["steps"][0]["characters"], 20)
        self.assertEqual(summary["steps"][1]["exit_code"], 0)
        self.assertEqual(summary["steps"][2]["items_count"], 2)

    def test_remote_http_is_rejected(self):
        with self.assertRaises(RuntimeError):
            require_secure_url("http://example.com")

    def test_local_http_and_remote_https_are_allowed(self):
        require_secure_url("http://127.0.0.1:8766")
        require_secure_url("https://relay.example.com")

    def test_urls_reject_credentials_paths_queries_and_remote_agent_bridge(self):
        for url in ("https://user:pass@relay.example.com", "https://relay.example.com/path",
                    "https://relay.example.com/?token=secret", "http://attacker.example"):
            with self.subTest(url=url):
                with self.assertRaises(RuntimeError):
                    require_secure_url(url)
        for url in ("https://attacker.example", "http://attacker.example:8766",
                    "http://127.0.0.1/private", "http://user:pass@127.0.0.1:8766"):
            with self.subTest(url=url):
                with self.assertRaises(RuntimeError):
                    require_local_bridge_url(url)
        require_local_bridge_url("http://127.0.0.1:8766")

    def test_private_token_reader_rejects_symlinks_and_open_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.token"
            target.write_text("a" * 40, encoding="utf-8")
            target.chmod(0o600)
            self.assertEqual(read_private_text(target), "a" * 40)
            link = root / "agent.token"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(RuntimeError):
                read_private_text(link)
            link.unlink()
            target.chmod(0o644)
            with self.assertRaises(RuntimeError):
                read_private_text(target)

    def test_relay_state_directory_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            link = root / "linked"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(RuntimeError):
                RelayNode("https://relay.example.com", "http://127.0.0.1:8766", link, "test")



if __name__ == "__main__":
    unittest.main()
