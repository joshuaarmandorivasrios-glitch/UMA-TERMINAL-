import json
from concurrent.futures import ThreadPoolExecutor
import tempfile
import unittest
from pathlib import Path

from uma_audit import AuditError, HashChainAuditLog


class HashChainAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "state" / "audit.jsonl"
        self.audit = HashChainAuditLog(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_and_appended_chain_verifies(self):
        self.assertTrue(self.audit.verify()["valid"])
        self.audit.append({"type": "job.created", "job_id": "abc"})
        self.audit.append({"type": "job.completed", "job_id": "abc"})
        report = self.audit.verify()
        self.assertTrue(report["valid"])
        self.assertEqual(report["records"], 2)

    def test_tampering_is_detected_and_append_fails_closed(self):
        self.audit.append({"type": "step.started", "detail": "safe"})
        lines = self.path.read_text(encoding="utf-8").splitlines()
        record = json.loads(lines[0])
        record["event"]["detail"] = "changed"
        self.path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        with self.assertRaises(AuditError):
            self.audit.append({"type": "next"})
        with self.assertRaises(AuditError):
            self.audit.verify()

    def test_size_limit_fails_closed(self):
        tiny = HashChainAuditLog(Path(self.tmp.name) / "tiny.jsonl", max_bytes=1024)
        with self.assertRaises(AuditError):
            for index in range(100):
                tiny.append({"type": "event", "payload": "x" * 100})

    def test_audit_rejects_symlink_without_touching_target(self):
        outside = Path(self.tmp.name) / "outside.jsonl"
        outside.write_text("private", encoding="utf-8")
        self.path.unlink(missing_ok=True)
        try:
            self.path.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AuditError):
            HashChainAuditLog(self.path)
        self.assertEqual(outside.read_text(encoding="utf-8"), "private")

    def test_audit_lock_rejects_symlink_without_touching_target(self):
        outside = Path(self.tmp.name) / "outside-lock"
        outside.write_text("unchanged", encoding="utf-8")
        lock = self.path.parent / ".audit.lock"
        lock.unlink()
        try:
            lock.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AuditError):
            self.audit.append({"type": "must-not-write"})
        self.assertEqual(outside.read_text(encoding="utf-8"), "unchanged")

    def test_multiple_audit_instances_serialize_appends(self):
        logs = [HashChainAuditLog(self.path) for _ in range(6)]
        def append_one(index):
            return logs[index % len(logs)].append({"type": "parallel", "index": index})
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(append_one, range(30)))
        report = self.audit.verify()
        self.assertTrue(report["valid"])
        self.assertEqual(report["records"], 30)

    def test_audit_rejects_symlinked_parent_directory(self):
        real_parent = Path(self.tmp.name) / "real-state"
        real_parent.mkdir()
        link_parent = Path(self.tmp.name) / "linked-state"
        try:
            link_parent.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AuditError):
            HashChainAuditLog(link_parent / "audit.jsonl")
        self.assertFalse((real_parent / "audit.jsonl").exists())

    def test_audit_parent_chain_creates_private_directory(self):
        nested = Path(self.tmp.name) / "new" / "nested" / "state"
        log = HashChainAuditLog(nested / "audit.jsonl")
        log.append({"type": "nested"})
        self.assertEqual(log.verify()["records"], 1)
        if __import__("os").name == "posix":
            self.assertEqual(nested.stat().st_mode & 0o777, 0o700)

    def test_private_file_permissions_on_posix(self):
        if __import__("os").name == "posix":
            self.audit.append({"type": "permission-check"})
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
