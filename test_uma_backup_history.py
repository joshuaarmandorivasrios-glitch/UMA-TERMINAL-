import os
import tempfile
import unittest
from unittest.mock import patch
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


    def test_catalog_includes_deleted_paths_and_reports_integrity(self):
        old_name = "100-0123456789abcdef-file.blob"
        deleted_name = "101-1123456789abcdef-file.blob"
        damaged_name = "102-2123456789abcdef-file.blob"
        self.store(old_name, "src/keep.py", b"old")
        self.store(deleted_name, "src/deleted.py", b"deleted", "delete")
        self.store(damaged_name, "src/damaged.py", b"original")
        (self.backups / damaged_name).write_bytes(b"tampered")
        (self.root / "src").mkdir()
        (self.root / "src/keep.py").write_bytes(b"current")
        catalog = self.history.catalog(limit=2, offset=0)
        self.assertEqual(catalog["count"], 3)
        self.assertEqual(catalog["page_count"], 2)
        self.assertIsNotNone(catalog["next_offset"])
        rows = {row["path"]: row for row in catalog["versions"]}
        self.assertEqual(rows["src/deleted.py"]["current_state"], "deleted")
        self.assertEqual(rows["src/damaged.py"]["integrity"], "failed")
        self.assertEqual(rows["src/damaged.py"]["current_state"], "deleted")
        second = self.history.catalog(limit=2, offset=2)
        self.assertEqual(second["versions"][0]["path"], "src/keep.py")

    def test_storage_health_reports_orphans_missing_and_unsafe_entries(self):
        missing_name = "100-0123456789abcdef-missing.blob"
        self.store(missing_name, "src/file.py", b"indexed")
        (self.backups / missing_name).unlink()
        orphan = self.backups / "200-0123456789abcdef-orphan.blob"
        orphan.write_bytes(b"unindexed")
        os.chmod(orphan, 0o600)
        outside = self.root.parent / "outside-secret"
        outside.write_bytes(b"do not read")
        link = self.backups / "300-0123456789abcdef-link.blob"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        health = self.history.catalog()["storage_health"]
        self.assertEqual(health["missing_or_nonregular_indexed"], 1)
        self.assertEqual(health["orphan_regular_files"], 1)
        self.assertEqual(health["orphan_bytes"], len(b"unindexed"))
        self.assertEqual(health["unsafe_entries"], 1)
        self.assertEqual(health["cleanup"], "manual_review_only")
        self.assertEqual(outside.read_bytes(), b"do not read")

    def test_catalog_is_project_scoped_bounded_and_includes_legacy_as_unassociated(self):
        self.store("100-0123456789abcdef-file.blob", None, b"legacy", "legacy")
        catalog = self.history.catalog(limit=10, offset=0)
        self.assertEqual(catalog["count"], 1)
        self.assertEqual(catalog["versions"][0]["current_state"], "unassociated")
        with self.assertRaises(BackupHistoryError):
            self.history.catalog(limit=101)
        with self.assertRaises(BackupHistoryError):
            self.history.catalog(offset=10001)


    def test_history_process_lock_rejects_symlink(self):
        outside = self.root.parent / "outside-lock"
        outside.write_text("unchanged", encoding="utf-8")
        lock = self.state / ".agent-backups.lock"
        try:
            lock.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(BackupHistoryError):
            with self.history._process_lock():
                pass
        self.assertEqual(outside.read_text(encoding="utf-8"), "unchanged")

    def test_history_process_lock_uses_private_regular_file(self):
        with self.history._process_lock():
            pass
        lock = self.state / ".agent-backups.lock"
        self.assertTrue(lock.is_file())
        if os.name == "posix":
            self.assertEqual(lock.stat().st_mode & 0o777, 0o600)


    def test_process_lock_works_without_fchmod(self):
        with patch.object(os, "fchmod", None, create=True):
            with self.history._process_lock():
                pass

    def test_retention_preview_preserves_latest_and_excludes_unsafe_versions(self):
        names = [
            "100-0000000000000001-a.blob",
            "101-0000000000000002-a.blob",
            "102-0000000000000003-a.blob",
            "103-0000000000000004-a.blob",
            "104-0000000000000005-a.blob",
            "105-0000000000000006-a.blob",
        ]
        with patch("uma_backup_history.time.time", side_effect=[10, 20, 30, 40, 50, 60, 70, 80]):
            for index, name in enumerate(names):
                self.store(name, "src/a.py", ("version-%d" % index).encode())
            self.store("106-0000000000000007-b.blob", "src/b.py", b"single")
            self.store("107-0000000000000008-legacy.blob", None, b"legacy", "legacy")
        (self.backups / names[0]).write_bytes(b"tampered!")
        (self.backups / names[1]).unlink()
        before = sorted(item.name for item in self.backups.iterdir())

        preview = self.history.retention_preview(
            keep_latest_per_path=2, older_than_days=30, now=100 * 86400
        )

        after = sorted(item.name for item in self.backups.iterdir())
        self.assertEqual(before, after)
        self.assertTrue(preview["dry_run"])
        self.assertFalse(preview["deletion_enabled"])
        self.assertEqual(preview["candidate_count"], 2)
        self.assertEqual(preview["protected_count"], 3)
        self.assertEqual(preview["excluded"]["integrity_failed"], 1)
        self.assertEqual(preview["excluded"]["missing_or_nonregular"], 1)
        self.assertEqual(preview["excluded"]["legacy_or_unassociated"], 1)
        self.assertEqual({item["path"] for item in preview["candidates"]}, {"src/a.py"})
        self.assertEqual({item["id"] for item in preview["candidates"]},
                         set(names[2:4]))

    def test_retention_preview_is_project_scoped_and_validates_policy(self):
        self.store("100-0000000000000001-file.blob", "main.py", b"old")
        other_root = self.root.parent / "other-project"
        other_root.mkdir()
        other = BackupHistory(other_root, self.state)
        preview = other.retention_preview(now=100 * 86400)
        self.assertEqual(preview["candidate_count"], 0)
        for kwargs in (
            {"keep_latest_per_path": 0},
            {"keep_latest_per_path": 101},
            {"older_than_days": 0},
            {"older_than_days": 3651},
            {"now": -1},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(BackupHistoryError):
                    self.history.retention_preview(**kwargs)

    def test_retention_preview_bounds_candidate_metadata(self):
        with patch("uma_backup_history.time.time", side_effect=range(1, 206)):
            for index in range(205):
                name = "%d-%016x-many.blob" % (index + 1, index)
                self.store(name, "src/many.py", b"version")
        preview = self.history.retention_preview(
            keep_latest_per_path=1, older_than_days=1, now=100 * 86400
        )
        self.assertEqual(preview["candidate_count"], 204)
        self.assertEqual(len(preview["candidates"]), 200)
        self.assertTrue(preview["candidates_truncated"])
        self.assertEqual(preview["protected_count"], 1)


if __name__ == "__main__":
    unittest.main()
