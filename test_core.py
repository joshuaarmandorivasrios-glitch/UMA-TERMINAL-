import os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from core import Core, Denied

class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.root = Path(self.d.name, "p"); self.root.mkdir()
        self.c = Core(self.root, Path(self.d.name, "s"))
        self.token = self.c.add_client("dev", 2); self.c.add_client("ro", 0)
    def tearDown(self): self.d.cleanup()

    def approved(self, fn, *a):
        with self.assertRaises(Denied) as e: fn(*a)
        self.c.approve(str(e.exception).split("aprobación ")[1].split(";")[0])
        return fn(*a)

    def test_auth_and_revoke(self):
        self.assertEqual(self.c.auth(self.token)["name"], "dev")
        self.assertIsNone(self.c.auth("malo"))
        self.c.revoke("dev")
        with self.assertRaises(Denied): self.c.list("dev")

    def test_readonly_client(self):
        with self.assertRaises(Denied): self.c.write("ro", "a", "x")
        with self.assertRaises(Denied): self.c.execute("ro", ["echo"])

    def test_paths(self):
        os.symlink(self.d.name, self.root / "link")
        for bad in ("../x", "/etc/passwd", "link/x", ".env", ".git/config"):
            with self.assertRaises(Denied): self.c.path(bad)

    def test_overwrite_needs_hash_and_approval(self):
        self.c.write("dev", "a.txt", "1")
        with self.assertRaises(Denied): self.c.write("dev", "a.txt", "2")
        sha = self.c.read("dev", "a.txt")["sha256"]
        self.approved(self.c.write, "dev", "a.txt", "2", sha)
        self.assertEqual((self.root / "a.txt").read_text(), "2")

    def test_execute_isolation_and_cancel(self):
        pid = self.approved(self.c.execute, "dev", [sys.executable, "-c", "import time;time.sleep(30)"])
        with self.assertRaises(Denied): self.c.output("ro", pid)
        self.c.stop("dev", pid); time.sleep(0.5)
        self.assertNotEqual(self.c.output("dev", pid)["exit_code"], None)

    def test_emergency_stop(self):
        (self.c.state / "STOP").touch()
        with self.assertRaises(Denied): self.c.list("dev")

    def test_git_commit(self):
        for a in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
            subprocess.run(["git", *a], cwd=self.root, check=True)
        self.c.write("dev", "a.txt", "1")
        self.approved(self.c.git, "dev", "commit", "uno", ["a.txt"])
        self.assertIn("uno", self.c.git("dev", "log"))

    def test_diff_hides_secrets(self):
        (self.root / "sub").mkdir(); f = self.root / "sub" / "k.pem"; f.write_text("a")
        for a in (["init", "-q"], ["add", "-f", "sub/k.pem"]): subprocess.run(["git", *a], cwd=self.root, check=True)
        f.write_text("SECRETO")
        self.assertNotIn("SECRETO", self.c.git("dev", "diff"))

    def test_expiry_and_project_binding(self):
        os.environ["UMA_TOKEN_DAYS"] = "-1"
        try: self.assertIsNone(self.c.auth(self.c.add_client("viejo", 2)))
        finally: del os.environ["UMA_TOKEN_DAYS"]
        other = Path(self.d.name, "q"); other.mkdir(); c2 = Core(other, self.c.state)
        with self.assertRaises(Denied) as e: self.c.execute("dev", ["echo"])
        self.c.approve(str(e.exception).split("aprobación ")[1].split(";")[0])
        with self.assertRaises(Denied): c2.execute("dev", ["echo"])

unittest.main()
