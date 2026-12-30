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
