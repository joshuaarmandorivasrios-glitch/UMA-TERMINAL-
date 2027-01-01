import os
import tempfile
import unittest
from pathlib import Path

from uma_backup_history import BackupHistory, BackupHistoryError


class BackupHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.state = base / "state"
        self.state.mkdir()
        self.root = base / "project"
        self.root.mkdir()
        self.backups = self.state / "agent-backups"
        self.backups.mkdir(mode=0o700)
        self.history = BackupHistory(self.root, self.state)

    def tearDown(self):
        self.tmp.cleanup()

    def store(self, name, path, data, operation="overwrite"):
        (self.backups / name).write_bytes(data)
        os.chmod(self.backups / name, 0o600)
        return self.history.record(name, path, operation, data)

    def test_history_is_bound_to_project_and_exact_relative_path(self):
        self.store("100-0123456789abcdef-file.blob", "src/main.py", b"old")
        self.store("101-1123456789abcdef-file.blob", "src/main.py", b"older", "delete")
        self.store("102-2123456789abcdef-file.blob", "src/other.py", b"other")
        result = self.history.history("src/main.py")
        self.assertEqual(result["count"], 2)
        self.assertEqual({row["operation"] for row in result["versions"]}, {"overwrite", "delete"})
        other_root = self.root.parent / "other-project"
        other_root.mkdir()
        other = BackupHistory(other_root, self.state)
        self.assertEqual(other.history("src/main.py")["count"], 0)

    def test_history_verifies_blob_hash_and_size(self):
        name = "100-0123456789abcdef-file.blob"
        self.store(name, "main.py", b"before")
        self.assertEqual(self.history.history("main.py")["versions"][0]["integrity"], "ok")
        (self.backups / name).write_bytes(b"tampered")
        self.assertEqual(self.history.history("main.py")["versions"][0]["integrity"], "failed")

    def test_history_does_not_follow_backup_symlink(self):
        name = "100-0123456789abcdef-file.blob"
        outside = self.root.parent / "outside"
        outside.write_bytes(b"secret")
        try:
            (self.backups / name).symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        # Create valid metadata without writing through the symlink.
        self.history.record(name, "main.py", "overwrite", b"secret")
        row = self.history.history("main.py")["versions"][0]
        self.assertEqual(row["integrity"], "failed")
        self.assertEqual(outside.read_bytes(), b"secret")

    def test_rejects_traversal_and_invalid_limits(self):
        for path in ("../secret", "/absolute", "a/../b", "a\\b", "a\x00b"):
            with self.subTest(path=path):
                with self.assertRaises(BackupHistoryError):
                    self.history.history(path)
        with self.assertRaises(BackupHistoryError):
            self.history.history("file.txt", 0)

    def test_rejects_symlinked_manifest_and_malformed_manifest(self):
        outside = self.root.parent / "outside-index"
        outside.write_text('{"version":1,"entries":[]}', encoding="utf-8")
        try:
            self.history.index.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(BackupHistoryError):
            self.history.history("main.py")
        self.history.index.unlink()
        self.history.index.write_text('{"version":99,"entries":[]}', encoding="utf-8")
        with self.assertRaises(BackupHistoryError):
            self.history.history("main.py")

    def test_rejects_duplicate_blob_identifiers(self):
        name = "100-0123456789abcdef-file.blob"
        self.store(name, "main.py", b"old")
        with self.assertRaises(BackupHistoryError):
            self.history.record(name, "main.py", "overwrite", b"old")


    def test_restore_data_requires_exact_project_path_and_verified_blob(self):
        name = "100-0123456789abcdef-file.blob"
        self.store(name, "src/main.py", b"previous")
        data, metadata = self.history.restore_data(name, "src/main.py")
        self.assertEqual(data, b"previous")
        self.assertEqual(metadata["sha256"], __import__("hashlib").sha256(b"previous").hexdigest())
        with self.assertRaises(BackupHistoryError):
            self.history.restore_data(name, "src/other.py")
        other_root = self.root.parent / "other-project"
        other_root.mkdir()
        other = BackupHistory(other_root, self.state)
        with self.assertRaises(BackupHistoryError):
            other.restore_data(name, "src/main.py")
        with self.assertRaises(BackupHistoryError):
            self.history.restore_data("../" + name, "src/main.py")
        (self.backups / name).write_bytes(b"tampered")
        with self.assertRaises(BackupHistoryError):
            self.history.restore_data(name, "src/main.py")

    def test_restore_data_rejects_legacy_unassociated_backup(self):
        name = "100-0123456789abcdef-file.blob"
        self.store(name, None, b"legacy", "legacy")
        with self.assertRaises(BackupHistoryError):
            self.history.restore_data(name, "main.py")


if __name__ == "__main__":
    unittest.main()
