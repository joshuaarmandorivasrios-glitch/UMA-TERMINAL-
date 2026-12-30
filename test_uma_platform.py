import unittest
from unittest import mock
import uma_platform

class PlatformCapabilityTests(unittest.TestCase):
    def test_posix_reports_only_implemented_pty_backend(self):
        with mock.patch.object(uma_platform.os, "name", "posix"), mock.patch.object(uma_platform.sys, "platform", "linux"), mock.patch.dict(uma_platform.os.environ, {}, clear=True):
            info = uma_platform.detect_platform()
        self.assertEqual(info.family, "posix")
        self.assertTrue(info.native_pty)
        self.assertEqual(info.pty_backend, "posix-pty")
        self.assertFalse(info.windows_conpty_ready)
        self.assertEqual(info.status, "supported")

    def test_termux_is_identified(self):
        with mock.patch.object(uma_platform.os, "name", "posix"), mock.patch.object(uma_platform.sys, "platform", "linux"), mock.patch.dict(uma_platform.os.environ, {"PREFIX": "/data/data/com.termux/files/usr"}, clear=True):
            info = uma_platform.detect_platform()
        self.assertEqual(info.platform_id, "android-termux")
        self.assertEqual(info.pty_backend, "posix-pty")

    def test_windows_is_scaffold_not_claimed_backend(self):
        with mock.patch.object(uma_platform.os, "name", "nt"), mock.patch.object(uma_platform.sys, "platform", "win32"):
            info = uma_platform.detect_platform()
        self.assertEqual(info.platform_id, "windows")
        self.assertIsNone(info.pty_backend)
        self.assertFalse(info.windows_conpty_ready)
        self.assertEqual(info.status, "windows-adapter-planned")
        with mock.patch.object(uma_platform, "detect_platform", return_value=info):
            with self.assertRaises(uma_platform.PlatformCapabilityError):
                uma_platform.require_pty_backend()

    def test_capabilities_are_json_safe(self):
        self.assertIn("platform_id", uma_platform.capabilities_dict())

if __name__ == "__main__":
    unittest.main()
