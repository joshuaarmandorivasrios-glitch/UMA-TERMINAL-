import subprocess
import unittest
from unittest import mock

import uma_package_metadata as metadata


class PackageMetadataTests(unittest.TestCase):
    def test_rejects_option_injection_and_paths(self):
        for value in ("--help", "../python", "python;id", "", "python\nwhoami"):
            with self.subTest(value=value):
                with self.assertRaises(metadata.PackageMetadataError):
                    metadata.query_package_metadata("apt", value)

    def test_unknown_manager_is_explicitly_unsupported(self):
        result = metadata.query_package_metadata("winget", "python")
        self.assertEqual(result["status"], "unsupported")
        self.assertFalse(result["network_access"])

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/apt-cache")
    @mock.patch.object(metadata.subprocess, "run")
    def test_apt_uses_fixed_local_index_command_without_shell(self, run, which):
        run.return_value = subprocess.CompletedProcess(
            ["apt-cache", "search", "python"], 0, b"python3 - interpreter", b""
        )
        result = metadata.query_package_metadata("apt", "python")
        self.assertEqual(result["status"], "found")
        self.assertEqual(run.call_args.args[0], ["/usr/bin/apt-cache", "search", "python"])
        self.assertFalse(run.call_args.kwargs["shell"])
        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertTrue(result["cache_only"])
        self.assertFalse(result["network_access"])

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/dnf")
    @mock.patch.object(metadata.subprocess, "run")
    def test_dnf_forces_cache_only(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, b"Name : python", b"")
        metadata.query_package_metadata("dnf", "python", detail=True)
        self.assertEqual(run.call_args.args[0],
                         ["/usr/bin/dnf", "--cacheonly", "repoquery", "--available", "--info", "python"])

    @mock.patch.object(metadata.shutil, "which", return_value="/sbin/apk")
    @mock.patch.object(metadata.subprocess, "run")
    def test_apk_search_explicitly_disables_network(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, b"python-3.12", b"")
        metadata.query_package_metadata("apk", "python")
        self.assertEqual(run.call_args.args[0],
                         ["/sbin/apk", "--no-network", "search", "-v", "python"])

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/zypper")
    @mock.patch.object(metadata.subprocess, "run")
    def test_zypper_query_does_not_refresh_repositories(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, b"Name: python", b"")
        metadata.query_package_metadata("zypper", "python", detail=True)
        self.assertEqual(run.call_args.args[0],
                         ["/usr/bin/zypper", "--no-refresh", "info", "python"])

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/yum")
    @mock.patch.object(metadata.subprocess, "run")
    def test_yum_uses_cache_only_info(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, b"Name : python", b"")
        metadata.query_package_metadata("yum", "python", detail=True)
        self.assertEqual(run.call_args.args[0],
                         ["/usr/bin/yum", "--cacheonly", "info", "python"])

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/apt-cache")
    @mock.patch.object(metadata.subprocess, "run", side_effect=subprocess.TimeoutExpired("apt-cache", 2))
    def test_timeout_is_reported_without_retry(self, run, which):
        result = metadata.query_package_metadata("apt", "python")
        self.assertEqual(result["status"], "timeout")
        run.assert_called_once()

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/apt-cache")
    @mock.patch.object(metadata.subprocess, "run")
    def test_output_is_bounded_and_sanitized_to_utf8(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 0, (b"x" * 600 + b"\n") * 100, b"")
        result = metadata.query_package_metadata("apt", "python")
        self.assertLessEqual(len(result["output"].encode("utf-8")), 80 * 500 + 79)
        self.assertTrue(result["truncated"])

    @mock.patch.object(metadata.shutil, "which", return_value="/usr/bin/apt-cache")
    @mock.patch.object(metadata.subprocess, "run")
    def test_nonzero_exit_is_error_not_package_not_found(self, run, which):
        run.return_value = subprocess.CompletedProcess([], 100, b"", b"temporary repository failure")
        result = metadata.query_package_metadata("apt", "python")
        self.assertEqual(result["status"], "error")
        self.assertTrue(result["stderr_present"])
        self.assertFalse(result["network_access"])

    def test_invalid_manager_and_boolean_timeout_are_rejected(self):
        with self.assertRaises(metadata.PackageMetadataError):
            metadata.query_package_metadata(None, "python")
        with self.assertRaises(metadata.PackageMetadataError):
            metadata.query_package_metadata("apt", "python", timeout=True)

    def test_timeout_limit_cannot_be_overridden(self):
        with self.assertRaises(metadata.PackageMetadataError):
            metadata.query_package_metadata("apt", "python", timeout=30)


if __name__ == "__main__":
    unittest.main()
