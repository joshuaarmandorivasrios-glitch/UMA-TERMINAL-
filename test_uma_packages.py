import os
import unittest
from unittest import mock

import uma_packages as packages
from uma_package_plan import plan_package_operation
from uma_package_policy import assess_detected_managers, assess_manager, normalize_architecture


class PackageManagerTests(unittest.TestCase):
    def test_termux_detects_pkg(self):
        with mock.patch.object(packages.os, "name", "posix"), \
             mock.patch.dict(packages.os.environ, {"PREFIX": "/data/data/com.termux/files/usr"}, clear=True), \
             mock.patch.object(packages.shutil, "which", side_effect=lambda name: "/usr/bin/pkg" if name == "pkg" else None):
            found = packages.detect_managers()
        self.assertEqual([m.id for m in found], ["pkg"])

    def test_windows_prefers_native_winget_when_present(self):
        with mock.patch.object(packages.os, "name", "nt"), \
             mock.patch.object(packages.shutil, "which", side_effect=lambda name: "C:/winget.exe" if name == "winget" else None):
            found = packages.detect_managers()
        self.assertEqual([m.id for m in found], ["winget"])

    def test_macos_detection_does_not_offer_linux_package_managers(self):
        with mock.patch.object(packages.os, "name", "posix"), \
             mock.patch.object(packages._platform, "system", return_value="Darwin"), \
             mock.patch.dict(packages.os.environ, {}, clear=True), \
             mock.patch.object(packages.shutil, "which", side_effect=lambda name: "/opt/homebrew/bin/brew" if name == "brew" else "/usr/bin/apt" if name == "apt" else None):
            found = packages.detect_managers()
        self.assertEqual([m.id for m in found], ["brew"])

    def test_android_without_termux_does_not_offer_linux_managers(self):
        with mock.patch.object(packages.os, "name", "posix"), \\
             mock.patch.object(packages._platform, "system", return_value="Linux"), \\
             mock.patch.dict(packages.os.environ, {"ANDROID_ROOT": "/system"}, clear=True), \\
             mock.patch.object(packages.shutil, "which", return_value="/usr/bin/apt"):
            self.assertEqual(packages.detect_managers(), [])

    def test_unknown_host_does_not_assume_linux_managers(self):
        with mock.patch.object(packages.os, "name", "posix"), \
             mock.patch.object(packages._platform, "system", return_value="FreeBSD"), \
             mock.patch.dict(packages.os.environ, {}, clear=True), \
             mock.patch.object(packages.shutil, "which", return_value="/usr/bin/apt"):
            self.assertEqual(packages.detect_managers(), [])

    def test_rejects_option_paths_and_argument_injection(self):
        manager = packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                                   ("uninstall", "{name}"), ("search", "{name}"),
                                   ("update",), ("upgrade",), ("list-installed",))
        for value in ("--help", "../python", "python;id", "python\\\\whoami", ""):
            with self.subTest(value=value):
                with self.assertRaises(packages.PackageError):
                    packages.build_command(manager, "install", value)

    def test_run_command_uses_timeout_and_closed_stdin(self):
        with mock.patch.object(packages.subprocess, "run", return_value=mock.Mock(returncode=0)) as run:
            packages.run_command(["pkg", "search", "python"], timeout=15)
        self.assertEqual(run.call_args.kwargs["timeout"], 15.0)
        self.assertEqual(run.call_args.kwargs["stdin"], packages.subprocess.DEVNULL)
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_run_command_timeout_becomes_safe_package_error(self):
        with mock.patch.object(packages.subprocess, "run",
                               side_effect=packages.subprocess.TimeoutExpired("pkg", 1)):
            with self.assertRaises(packages.PackageError):
                packages.run_command(["pkg", "install", "python"], timeout=1)

    def test_command_uses_argv_without_shell(self):
        manager = packages.Manager("pkg", "/usr/bin/pkg", "termux",
                                   ("install", "{name}"), ("uninstall", "{name}"),
                                   ("search", "{name}"), ("update",), ("upgrade",), ("list-installed",))
        self.assertEqual(packages.build_command(manager, "install", "nodejs"),
                         ["/usr/bin/pkg", "install", "nodejs"])

    def test_rejects_control_characters(self):
        manager = packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                                   ("uninstall", "{name}"), ("search", "{name}"),
                                   ("update",), ("upgrade",), ("list-installed",))
        with self.assertRaises(packages.PackageError):
            packages.build_command(manager, "install", "nodejs\nwhoami")

    def test_mutation_requires_explicit_yes(self):
        with mock.patch.object(packages, "detect_managers", return_value=[
            packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                             ("uninstall", "{name}"), ("search", "{name}"),
                             ("update",), ("upgrade",), ("list-installed",))
        ]), mock.patch.object(packages, "run_command") as run:
            result = packages.main(["install", "python"])
        self.assertEqual(result, 2)
        run.assert_not_called()

    def test_search_is_not_treated_as_mutation(self):
        manager = packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                                   ("uninstall", "{name}"), ("search", "{name}"),
                                   ("update",), ("upgrade",), ("list-installed",))
        with mock.patch.object(packages, "detect_managers", return_value=[manager]), \
             mock.patch.object(packages, "run_command", return_value=mock.Mock(returncode=0)) as run:
            result = packages.main(["search", "python"])
        self.assertEqual(result, 0)
        run.assert_called_once_with(["pkg", "search", "python"])


    def test_confirmation_flags_are_added_only_after_explicit_authorization(self):
        manager = packages.Manager("pkg", "/usr/bin/pkg", "termux",
                                   ("install", "{name}"), ("uninstall", "{name}"),
                                   ("search", "{name}"), ("update",), ("upgrade",), ("list-installed",))
        self.assertEqual(packages.build_command(manager, "install", "git"),
                         ["/usr/bin/pkg", "install", "git"])
        self.assertEqual(packages.build_command(manager, "install", "git", confirmed=True),
                         ["/usr/bin/pkg", "install", "git", "-y"])
        apt = packages.Manager("apt", "/usr/bin/apt", "debian", ("install", "{name}"),
                               ("remove", "{name}"), ("search", "{name}"), ("update",),
                               ("upgrade",), ("list", "--installed"))
        self.assertEqual(packages.build_command(apt, "upgrade", confirmed=True),
                         ["/usr/bin/apt", "upgrade", "-y"])
        pacman = packages.Manager("pacman", "/usr/bin/pacman", "arch", ("-S", "{name}"),
                                  ("-R", "{name}"), ("-Ss", "{name}"), ("-Sy",),
                                  ("-Syu",), ("-Q",))
        self.assertEqual(packages.build_command(pacman, "install", "git", confirmed=True),
                         ["/usr/bin/pacman", "-S", "git", "--noconfirm"])

    def test_update_upgrade_and_list_work_without_package_name(self):
        manager = packages.Manager("apt", "/usr/bin/apt", "debian", ("install", "{name}"),
                                   ("remove", "{name}"), ("search", "{name}"), ("update",),
                                   ("upgrade",), ("list", "--installed"))
        self.assertEqual(packages.build_command(manager, "update"), ["/usr/bin/apt", "update"])
        self.assertEqual(packages.build_command(manager, "upgrade", confirmed=True),
                         ["/usr/bin/apt", "upgrade", "-y"])
        self.assertEqual(packages.build_command(manager, "list"),
                         ["/usr/bin/apt", "list", "--installed"])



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
        for name in ("--no-confirm", "../python", "python;whoami", "python\\nwhoami", ""):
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
