import unittest
from types import SimpleNamespace

from uma_package_policy import (
    assess_detected_managers, assess_manager, normalize_architecture,
    normalize_system,
)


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
        managers = [SimpleNamespace(id="pkg"), SimpleNamespace(id="unknown")]
        report = assess_detected_managers(
            managers, system="Linux", architecture="aarch64",
            platform_id="android-termux",
        )
        self.assertEqual(report["system"], "android")
        self.assertFalse(report["mutations_enabled"])
        self.assertEqual(report["repository_validation"], "not_performed")
        self.assertEqual(len(report["managers"]), 2)
        self.assertFalse(report["managers"][0]["package_repository_verified"])


if __name__ == "__main__":
    unittest.main()
