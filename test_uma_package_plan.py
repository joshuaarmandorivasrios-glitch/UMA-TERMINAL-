import unittest
from unittest import mock

import uma_packages as packages
from uma_package_plan import plan_package_operation
from uma_package_policy import assess_detected_managers, assess_manager, normalize_architecture


class PackagePlanTests(unittest.TestCase):
    def setUp(self):
        self.manager = packages.Manager(
            "pkg", "/data/data/com.termux/files/usr/bin/pkg", "termux",
            ("install", "{name}"), ("uninstall", "{name}"), ("search", "{name}"),
            ("update",), ("upgrade",), ("list-installed",),
        )

    @mock.patch("uma_package_plan._executable_available", return_value=True)
    def test_plan_is_dry_run_and_never_enables_execution(self, available):
        plan = plan_package_operation(
            self.manager, "install", "python", system="Linux",
            architecture="aarch64", platform_id="android-termux",
        )
        self.assertEqual(plan["status"], "review_required")
        self.assertTrue(plan["dry_run"])
        self.assertFalse(plan["execution_enabled"])
        self.assertTrue(plan["approval_required"])
        self.assertEqual(plan["command_argv"], ["pkg", "install", "python"])
        self.assertEqual(plan["repository_validation"], "not_performed")
        self.assertEqual(plan["postflight"]["status"], "not_run")
        self.assertFalse(plan["rollback"]["supported"])

    @mock.patch("uma_package_plan._executable_available", return_value=False)
    def test_missing_executable_blocks_plan(self, available):
        plan = plan_package_operation(
            self.manager, "install", "python", system="Linux",
            architecture="aarch64", platform_id="android-termux",
        )
        self.assertEqual(plan["status"], "blocked")
        self.assertEqual(plan["command_argv"], [])

    @mock.patch("uma_package_plan._executable_available", return_value=True)
    def test_incompatible_host_blocks_plan(self, available):
        plan = plan_package_operation(
            self.manager, "install", "python", system="Windows",
            architecture="x86_64", platform_id="windows",
        )
        self.assertEqual(plan["status"], "blocked")
        self.assertEqual(plan["command_argv"], [])

    def test_package_option_injection_and_paths_are_rejected(self):
        for name in ("--no-confirm", "../python", "python;whoami", "python\nwhoami", ""):
            with self.subTest(name=name):
                with self.assertRaises(packages.PackageError):
                    plan_package_operation(
                        self.manager, "install", name, system="Linux",
                        architecture="aarch64", platform_id="android-termux",
                    )

    def test_unsupported_actions_are_rejected(self):
        with self.assertRaises(packages.PackageError):
            plan_package_operation(
                self.manager, "upgrade", "", system="Linux",
                architecture="aarch64", platform_id="android-termux",
            )

    @mock.patch("uma_package_plan._executable_available", return_value=True)
    def test_plan_fingerprint_is_stable_and_changes_with_package(self, available):
        first = plan_package_operation(
            self.manager, "install", "python", system="Linux",
            architecture="aarch64", platform_id="android-termux",
        )
        again = plan_package_operation(
            self.manager, "install", "python", system="Linux",
            architecture="aarch64", platform_id="android-termux",
        )
        other = plan_package_operation(
            self.manager, "install", "git", system="Linux",
            architecture="aarch64", platform_id="android-termux",
        )
        self.assertEqual(first["fingerprint"], again["fingerprint"])
        self.assertNotEqual(first["fingerprint"], other["fingerprint"])


class PackagePolicyTests(unittest.TestCase):
    def test_architecture_aliases_are_normalized(self):
        self.assertEqual(normalize_architecture("AMD64"), "x86_64")
        self.assertEqual(normalize_architecture("arm64"), "aarch64")
        self.assertEqual(normalize_architecture("armv7l"), "armv7l")

    def test_termux_pkg_requires_android_termux(self):
        good = assess_manager("pkg", system="Linux", architecture="aarch64",
                              platform_id="android-termux")
        bad = assess_manager("pkg", system="Linux", architecture="aarch64",
                             platform_id="posix")
        self.assertTrue(good["compatible"])
        self.assertFalse(bad["compatible"])

    def test_windows_managers_are_not_marked_compatible_on_linux(self):
        result = assess_manager("winget", system="Linux", architecture="x86_64")
        self.assertFalse(result["compatible"])
        self.assertFalse(result["system_compatible"])

    def test_linux_manager_requires_linux_host(self):
        self.assertTrue(assess_manager("apt", system="Linux",
                                       architecture="x86_64")["compatible"])
        self.assertFalse(assess_manager("apt", system="Darwin",
                                        architecture="x86_64")["compatible"])

    def test_homebrew_supports_linux_and_macos(self):
        self.assertTrue(assess_manager("brew", system="Linux",
                                       architecture="x86_64")["compatible"])
        self.assertTrue(assess_manager("brew", system="Darwin",
                                       architecture="arm64")["compatible"])

    def test_unknown_architecture_requires_manual_review(self):
        result = assess_manager("apt", system="Linux", architecture="mystery64")
        self.assertFalse(result["compatible"])
        self.assertFalse(result["architecture_recognized"])

    def test_unknown_manager_is_not_assumed_compatible(self):
        result = assess_manager("custom-manager", system="Linux",
                                architecture="x86_64")
        self.assertFalse(result["compatible"])

    def test_inventory_report_is_read_only_and_marks_repo_unverified(self):
        from types import SimpleNamespace
        report = assess_detected_managers(
            [SimpleNamespace(id="pkg"), SimpleNamespace(id="unknown")],
            system="Linux", architecture="aarch64", platform_id="android-termux",
        )
        self.assertEqual(report["system"], "android")
        self.assertFalse(report["mutations_enabled"])
        self.assertEqual(report["repository_validation"], "not_performed")
        self.assertEqual(len(report["managers"]), 2)
        self.assertFalse(report["managers"][0]["package_repository_verified"])


if __name__ == "__main__":
    unittest.main()
