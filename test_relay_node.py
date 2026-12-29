import unittest

from relay_node import RelayNode, require_secure_url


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


if __name__ == "__main__":
    unittest.main()
