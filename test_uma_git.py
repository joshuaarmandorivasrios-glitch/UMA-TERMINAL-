import subprocess
import io
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from uma_git import GitWorkspace, GitError, safe_relative


class GitWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.root.mkdir()
        self.git(["init", "-b", "main"])
        self.git(["config", "user.name", "UMA Tests"])
        self.git(["config", "user.email", "uma-tests@example.invalid"])
        (self.root / "README.md").write_text("base\n", encoding="utf-8")
        self.git(["add", "README.md"])
        self.git(["commit", "-m", "initial"])
        self.workspace = GitWorkspace(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, args):
        return subprocess.run(["git", *args], cwd=self.root, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_status_and_branch(self):
        state = self.workspace.status()
        self.assertEqual(state["branch"], "main")
        self.assertTrue(state["clean"])
        self.assertIn("main", self.workspace.branches()["local"])

    def test_status_lists_changed_file_without_contents(self):
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        state = self.workspace.status()
        self.assertFalse(state["clean"])
        self.assertEqual(state["changes"][0]["path"], "README.md")

    def test_diff_is_bounded_and_scoped(self):
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        result = self.workspace.diff("README.md")
        self.assertIn("+changed", result["diff"])
        with self.assertRaises(GitError):
            self.workspace.diff("../outside")

    def test_secret_paths_are_rejected(self):
        for value in (".env", ".ssh/id_rsa", "credentials/token.txt", "private.pem"):
            with self.subTest(value=value):
                with self.assertRaises(GitError):
                    safe_relative(value)

    def test_non_repository_rejected(self):
        folder = Path(self.tmp.name) / "not-repo"
        folder.mkdir()
        with self.assertRaises(GitError):
            GitWorkspace(folder)

    def test_commit_requires_operator_confirmation(self):
        (self.root / "README.md").write_text("changed\n", encoding="utf-8")
        self.git(["add", "README.md"])
        # The test must be deterministic even when the suite itself runs in a TTY.
        with patch("uma_git.sys.stdin", io.StringIO("")):
            with self.assertRaises(GitError):
                self.workspace.commit("test without tty")


if __name__ == "__main__":
    unittest.main()
