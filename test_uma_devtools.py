"""Pruebas del diagnóstico de herramientas y perfiles de desarrollo UMA."""
import contextlib
import io
import unittest
from unittest.mock import patch

import uma_devtools as dev


class Result:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


class DevToolsTests(unittest.TestCase):
    def test_profiles_are_known_and_nova_is_python_first(self):
        self.assertIn("nova", dev.PROFILES)
        self.assertEqual(dev.PROFILES["nova"].required, ("python", "pip", "git"))

    def test_unknown_tool_rejected(self):
        with self.assertRaises(dev.DevToolsError):
            dev.inspect_tool("not-a-real-tool")

    def test_missing_tool_reported(self):
        result = dev.inspect_tool("git", which=lambda _: None)
        self.assertFalse(result["installed"])
        self.assertIsNone(result["path"])

    def test_installed_tool_version_detected(self):
        result = dev.inspect_tool(
            "git", which=lambda name: "/usr/bin/git",
            runner=lambda *a, **k: Result(stdout="git version 2.50.0"),
        )
        self.assertTrue(result["installed"])
        self.assertEqual(result["version"], "git version 2.50.0")


    def test_version_probe_uses_caller_supplied_timeout(self):
        seen = {}
        def runner(args, **kwargs):
            seen.update(kwargs)
            raise __import__("subprocess").TimeoutExpired(args, kwargs["timeout"])
        result = dev.inspect_tool("git", which=lambda name: "/usr/bin/git", runner=runner, timeout=1.5)
        self.assertTrue(result["installed"])
        self.assertEqual(result["version"], "disponible (versión no consultable)")
        self.assertEqual(seen["timeout"], 1.5)


    def test_pip_module_missing_is_not_reported_as_installed(self):
        result = dev.inspect_tool(
            "pip", which=lambda name: "/usr/bin/python3",
            runner=lambda *a, **k: Result(stderr="No module named pip", returncode=1),
        )
        self.assertFalse(result["installed"])

    def test_profile_ready_requires_all_required_tools(self):
        def which(name):
            # pip se consulta mediante el mismo intérprete Python; su presencia
            # en PATH no demuestra que el módulo pip esté instalado.
            return "/bin/" + name if name in ("python3", "git") else None

        def runner(args, **kwargs):
            if "-m" in args and "pip" in args:
                return Result(stderr="No module named pip", returncode=1)
            return Result(stdout="ok")

        report = dev.inspect_profile("python", which=which, runner=runner)
        self.assertFalse(report["ready"])
        self.assertEqual(report["missing_required"], ["pip"])

    def test_termux_plan_deduplicates_node_package(self):
        plan = dev.build_install_plan("web", "termux", ["node", "npm", "git"])
        self.assertEqual(plan["packages"], ["nodejs-lts", "git"])
        self.assertEqual(plan["unmapped_tools"], [])

    def test_unknown_family_marks_manual_review(self):
        plan = dev.build_install_plan("nova", "unknown", ["python", "pip", "git"])
        self.assertEqual(plan["packages"], [])
        self.assertEqual(plan["unmapped_tools"], ["python", "pip", "git"])

    def test_plan_does_not_run_package_manager(self):
        output = io.StringIO()
        with patch.object(dev, "detect_managers", return_value=[]):
            with contextlib.redirect_stdout(output):
                with self.assertRaises(dev.DevToolsError):
                    dev.main(["plan", "nova"])
        self.assertEqual(output.getvalue(), "")

    def test_json_profile_check(self):
        with patch.object(dev, "inspect_profile", return_value={
            "profile": "nova", "ready": True, "required": [], "optional": [], "missing_required": []
        }):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = dev.main(["check", "nova", "--json"])
        self.assertEqual(code, 0)
        self.assertIn('"ready": true', output.getvalue())


if __name__ == "__main__":
    unittest.main()
