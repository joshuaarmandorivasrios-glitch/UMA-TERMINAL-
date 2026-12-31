import hashlib
import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from uma_backup import BackupError, restore_archive


class BackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.state = self.base / ".uma"
        self.state.mkdir()
        (self.state / "old.txt").write_text("old", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def make_archive(self, name, entries):
        archive = self.base / name
        with tarfile.open(archive, "w:gz") as bundle:
            for info, data in entries:
                if data is None:
                    bundle.addfile(info)
                else:
                    bundle.addfile(info, io.BytesIO(data))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        Path(str(archive) + ".sha256").write_text(digest + "  " + archive.name + "\n", encoding="ascii")
        return archive

    def test_valid_archive_replaces_state_and_restores_private_files(self):
        info = tarfile.TarInfo("./agent.token")
        info.size = 6
        info.mode = 0o644
        archive = self.make_archive("valid.tar.gz", [(info, b"secret")])
        result = restore_archive(archive, self.state)
        self.assertTrue(result["restored"])
        self.assertEqual((self.state / "agent.token").read_text(), "secret")
        self.assertFalse((self.state / "old.txt").exists())
        self.assertEqual((self.state / "agent.token").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)

    def test_path_traversal_is_rejected(self):
        info = tarfile.TarInfo("../escape.txt")
        info.size = 4
        archive = self.make_archive("traversal.tar.gz", [(info, b"evil")])
        with self.assertRaises(BackupError):
            restore_archive(archive, self.state)
        self.assertFalse((self.base / "escape.txt").exists())
        self.assertTrue((self.state / "old.txt").exists())

    def test_symbolic_links_are_rejected(self):
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/tmp/target"
        archive = self.make_archive("link.tar.gz", [(info, None)])
        with self.assertRaises(BackupError):
            restore_archive(archive, self.state)
        self.assertTrue((self.state / "old.txt").exists())

    def test_root_destination_is_rejected(self):
        info = tarfile.TarInfo("safe.txt")
        info.size = 1
        archive = self.make_archive("root.tar.gz", [(info, b"x")])
        with self.assertRaises(BackupError):
            restore_archive(archive, Path(self.base.anchor))

    def test_archive_symlink_is_rejected(self):
        info = tarfile.TarInfo("safe.txt")
        info.size = 1
        archive = self.make_archive("real.tar.gz", [(info, b"x")])
        link = self.base / "linked.tar.gz"
        link.symlink_to(archive)
        with self.assertRaises(BackupError):
            restore_archive(link, self.state)

    def test_checksum_symlink_is_rejected(self):
        info = tarfile.TarInfo("safe.txt")
        info.size = 1
        archive = self.make_archive("sidecar.tar.gz", [(info, b"x")])
        checksum = Path(str(archive) + ".sha256")
        real = self.base / "real.sha256"
        real.write_text(checksum.read_text(), encoding="ascii")
        checksum.unlink()
        checksum.symlink_to(real)
        with self.assertRaises(BackupError):
            restore_archive(archive, self.state)

    def test_state_symlink_is_rejected_without_touching_target(self):
        target = self.base / "outside-state"
        target.mkdir()
        (target / "keep.txt").write_text("keep", encoding="utf-8")
        link = self.base / "linked-state"
        link.symlink_to(target, target_is_directory=True)
        info = tarfile.TarInfo("safe.txt")
        info.size = 1
        archive = self.make_archive("state-link.tar.gz", [(info, b"x")])
        with self.assertRaises(BackupError):
            restore_archive(archive, link)
        self.assertEqual((target / "keep.txt").read_text(encoding="utf-8"), "keep")
        self.assertTrue(link.is_symlink())

    def test_state_parent_symlink_is_rejected(self):
        real_parent = self.base / "real-parent"
        real_parent.mkdir()
        link_parent = self.base / "linked-parent"
        link_parent.symlink_to(real_parent, target_is_directory=True)
        info = tarfile.TarInfo("safe.txt")
        info.size = 1
        archive = self.make_archive("parent-link.tar.gz", [(info, b"x")])
        with self.assertRaises(BackupError):
            restore_archive(archive, link_parent / ".uma")
        self.assertFalse((real_parent / ".uma").exists())

    def test_archive_parent_symlink_is_rejected(self):
        real_parent = self.base / "real-archives"
        real_parent.mkdir()
        link_parent = self.base / "linked-archives"
        link_parent.symlink_to(real_parent, target_is_directory=True)
        info = tarfile.TarInfo("safe.txt")
        info.size = 1
        archive = self.make_archive("real-archive.tar.gz", [(info, b"x")])
        import shutil
        shutil.copy2(archive, real_parent / archive.name)
        shutil.copy2(Path(str(archive) + ".sha256"), Path(str(real_parent / archive.name) + ".sha256"))
        with self.assertRaises(BackupError):
            restore_archive(link_parent / archive.name, self.state)
        self.assertTrue((self.state / "old.txt").exists())

    def test_duplicate_normalized_tar_paths_are_rejected(self):
        first = tarfile.TarInfo("folder/../escape.txt")
        first.size = 1
        archive = self.make_archive("bad-normalized.tar.gz", [(first, b"x")])
        with self.assertRaises(BackupError):
            restore_archive(archive, self.state)
        self.assertTrue((self.state / "old.txt").exists())

    def test_checksum_mismatch_is_rejected(self):
        info = tarfile.TarInfo("file.txt")
        info.size = 2
        archive = self.make_archive("checksum.tar.gz", [(info, b"ok")])
        archive.write_bytes(archive.read_bytes() + b"tamper")
        with self.assertRaises(BackupError):
            restore_archive(archive, self.state)
        self.assertTrue((self.state / "old.txt").exists())


if __name__ == "__main__":
    unittest.main()
