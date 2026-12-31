import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from uma_projects import ProjectRegistry
from uma_run import RunError, discover, main


class ProjectRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.state = self.base / "state"
        self.root = self.base / "project"
        self.root.mkdir()
        self.registry = ProjectRegistry(self.state)
        self.project = self.registry.add("Proyecto de prueba", str(self.root))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_detects_python_entrypoint_and_test_task(self):
        self.write("main.py", "print('hello')\n")
        (self.root / "tests").mkdir()
        data = discover(self.root)
        ids = [task["id"] for task in data["tasks"]]
        self.assertEqual(data["types"], ["python"])
        self.assertIn("python:run", ids)
        self.assertIn("python:test", ids)

    def test_detects_node_scripts_without_exposing_script_body(self):
        self.write("package.json", json.dumps({
            "scripts": {"dev": "vite --host 127.0.0.1", "build": "vite build", "test": "vitest"}
        }))
        self.write("pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
        data = discover(self.root)
        self.assertEqual(data["types"], ["node"])
        task = next(row for row in data["tasks"] if row["id"] == "node:dev")
        self.assertEqual(task["manager"], "pnpm")
        self.assertNotIn("vite", json.dumps(data))

    def test_detects_go_rust_make_and_swift_tasks(self):
        for name, value in (
            ("go.mod", "module example\n"),
            ("Cargo.toml", "[package]\nname='demo'\n"),
            ("Makefile", "build:\n\t@echo build\ntest:\n\t@echo test\n"),
            ("Package.swift", "// swift package\n"),
        ):
            self.write(name, value)
        data = discover(self.root)
        ids = {row["id"] for row in data["tasks"]}
        self.assertTrue({"go:run", "go:test", "cargo:build", "make:build",
                         "make:test", "swift:test", "swift:build"}.issubset(ids))

    def test_run_python_task_uses_argv_and_registered_project_root(self):
        self.write("main.py", "print('hello')\n")
        fake = Mock()
        fake.wait.return_value = 0
        with patch("uma_run.subprocess.Popen", return_value=fake) as popen:
            result = main(["--state", str(self.state), "run", self.project["id"], "python:run"])
        self.assertEqual(result, 0)
        args, kwargs = popen.call_args
        self.assertEqual(args[0][-1], "main.py")
        self.assertEqual(kwargs["cwd"], str(self.root))
        self.assertIs(kwargs["shell"], False)
        if os.name == "posix":
            self.assertIs(kwargs["start_new_session"], True)

    def test_node_task_uses_detected_package_manager(self):
        self.write("package.json", json.dumps({"scripts": {"dev": "vite"}}))
        self.write("pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
        fake = Mock()
        fake.wait.return_value = 0
        with patch("uma_run.shutil.which", return_value="/usr/bin/pnpm"), patch("uma_run.subprocess.Popen", return_value=fake) as popen:
            result = main(["--state", str(self.state), "run", self.project["id"], "node:dev"])
        self.assertEqual(result, 0)
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["/usr/bin/pnpm", "run", "dev"])
        self.assertIs(kwargs["shell"], False)

    def test_generic_exec_requires_explicit_argv_and_never_uses_shell(self):
        fake = Mock()
        fake.wait.return_value = 7
        with patch("uma_run.subprocess.Popen", return_value=fake) as popen:
            result = main(["--state", str(self.state), "exec", self.project["id"], "--", "python", "-V"])
        self.assertEqual(result, 7)
        args, kwargs = popen.call_args
        self.assertEqual(args[0], ["python", "-V"])
        self.assertIs(kwargs["shell"], False)

    def test_generic_exec_timeout_is_bounded(self):
        fake = Mock()
        with patch("uma_run.subprocess.run", fake):
            result = main(["--state", str(self.state), "exec", "--timeout", "3601", self.project["id"],
                           "--", "python", "-V"])
        self.assertEqual(result, 2)
        fake.assert_not_called()

    def test_unknown_task_is_rejected_without_execution(self):
        fake = Mock()
        with patch("uma_run.subprocess.run", fake):
            result = main(["--state", str(self.state), "run", self.project["id"], "node:unknown"])
        self.assertEqual(result, 2)
        fake.assert_not_called()

    def test_symlinked_project_root_is_rejected(self):
        outside = self.base / "outside-project"
        outside.mkdir()
        link = self.base / "project-link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(RunError):
            discover(link)

    def test_symlinked_parent_of_project_root_is_rejected(self):
        real_parent = self.base / "real-parent"
        real_parent.mkdir()
        project = real_parent / "project"
        project.mkdir()
        parent_link = self.base / "parent-link"
        try:
            parent_link.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(RunError):
            discover(parent_link / "project")

    def test_symlinked_manifest_is_rejected(self):
        outside = self.base / "outside.json"
        outside.write_text('{"scripts":{"dev":"echo bad"}}', encoding="utf-8")
        link = self.root / "package.json"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(RunError):
            discover(self.root)

    def test_task_timeout_is_bounded(self):
        self.write("main.py", "print('hello')\n")
        fake = Mock(return_value=Mock(returncode=0))
        with patch("uma_run.subprocess.run", fake):
            result = main(["--state", str(self.state), "run", self.project["id"], "--timeout", "3601", "python:run"])
        self.assertEqual(result, 2)
        fake.assert_not_called()


    def test_timeout_terminates_entire_posix_process_group(self):
        if os.name != "posix":
            self.skipTest("POSIX process groups only")
        import signal
        import subprocess
        from uma_run import _run_task_process
        fake = Mock()
        fake.pid = 12345
        fake.wait.side_effect = [subprocess.TimeoutExpired(["fake"], 1), -15]
        with patch("uma_run.subprocess.Popen", return_value=fake), patch("uma_run.os.killpg") as killpg:
            with self.assertRaises(subprocess.TimeoutExpired):
                _run_task_process(["fake"], self.root, 1)
        self.assertEqual([call.args[1] for call in killpg.call_args_list],
                         [signal.SIGTERM, signal.SIGKILL])

if __name__ == "__main__":
    unittest.main()
