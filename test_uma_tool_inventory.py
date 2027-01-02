import unittest
from unittest.mock import patch

from uma_tool_inventory import collect_tool_inventory


class ToolInventoryTests(unittest.TestCase):
    def test_inventory_reports_detected_tools_without_paths(self):
        def which(name):
            return "/usr/bin/" + name if name in {"python3", "git"} else None

        with patch("uma_tool_inventory.capabilities_dict", return_value={"platform_id": "posix"}):
            result = collect_tool_inventory(
                which=which,
                manager_detector=lambda: [
                    type("Manager", (), {"id": "apt", "family": "debian"})()
                ],
            )
        tools = {item["id"]: item for item in result["tools"]}
        self.assertTrue(tools["python"]["installed"])
        self.assertTrue(tools["git"]["installed"])
        self.assertFalse(tools["node"]["installed"])
        self.assertNotIn("path", tools["git"])
        self.assertEqual(tools["git"]["executable"], "git")
        self.assertFalse(str(tools["git"]["executable"]).startswith("/"))
        self.assertEqual(result["managers"], [{"id": "apt", "family": "debian"}])
        self.assertFalse(result["mutations_enabled"])

    def test_inventory_is_read_only_and_does_not_need_package_manager(self):
        with patch("uma_tool_inventory.capabilities_dict", return_value={"platform_id": "unknown"}):
            result = collect_tool_inventory(which=lambda _: None, manager_detector=lambda: [])
        self.assertEqual(result["managers"], [])
        self.assertTrue(all(not item["installed"] for item in result["tools"]))
        self.assertEqual(result["source"], "local-host")

    def test_inventory_reports_versions_and_profile_readiness_without_paths(self):
        detected = {"python": "/data/data/com.termux/files/usr/bin/python",
                    "git": "/data/data/com.termux/files/usr/bin/git"}
        def inspect(tool_id, **kwargs):
            return {
                "id": tool_id, "installed": tool_id in {"python", "pip", "git"},
                "executable": "python" if tool_id in {"python", "pip"} else tool_id,
                "path": "/private/host/" + tool_id,
                "version": "Python 3.14.11 from /private/host/site-packages" if tool_id == "python" else "v1.0",
            }
        with patch("uma_tool_inventory.capabilities_dict", return_value={"platform_id": "android-termux"}):
            result = collect_tool_inventory(
                which=lambda name: detected.get(name), manager_detector=lambda: [],
                inspector=inspect, machine=lambda: "aarch64", python_version=lambda: "3.14.11",
            )
        tools = {item["id"]: item for item in result["tools"]}
        self.assertEqual(tools["python"]["version"], "Python 3.14.11")
        self.assertEqual(tools["python"]["category"], "runtime")
        self.assertEqual(result["architecture"], "aarch64")
        self.assertEqual(result["python_version"], "3.14.11")
        profiles = {item["id"]: item for item in result["profiles"]}
        self.assertTrue(profiles["python"]["ready"])
        self.assertEqual(profiles["python"]["missing_required"], [])
        self.assertIn("node", profiles["web"]["missing_required"])
        self.assertNotIn("path", tools["python"])
        self.assertNotIn("/private/host", repr(result))
        self.assertNotIn("/data/data", repr(result))

    def test_inventory_uses_windows_executable_basename(self):
        with patch("uma_tool_inventory.capabilities_dict", return_value={"platform_id": "windows"}):
            result = collect_tool_inventory(
                which=lambda name: "C:\\Program Files\\Git\\cmd\\git.exe" if name == "git" else None,
                manager_detector=lambda: [],
                inspector=lambda tool_id, **kwargs: {
                    "id": tool_id, "installed": tool_id == "git", "executable": "git.exe",
                    "path": "C:\\Program Files\\Git\\cmd\\git.exe", "version": "git version 2.45.0",
                },
                machine=lambda: "AMD64", python_version=lambda: "3.14.11",
            )
        git = next(item for item in result["tools"] if item["id"] == "git")
        self.assertEqual(git["executable"], "git.exe")
        self.assertNotIn("C:\\Program Files", repr(result))

    def test_inventory_keeps_installed_status_when_version_probe_fails(self):
        with patch("uma_tool_inventory.capabilities_dict", return_value={"platform_id": "posix"}):
            result = collect_tool_inventory(
                which=lambda name: "/usr/bin/git" if name == "git" else None,
                manager_detector=lambda: [],
                inspector=lambda tool_id, **kwargs: {
                    "id": tool_id, "installed": tool_id == "git",
                    "executable": "git" if tool_id == "git" else None,
                    "path": "/usr/bin/git" if tool_id == "git" else None,
                    "version": "disponible (versión no consultable)" if tool_id == "git" else None,
                },
                machine=lambda: "x86_64", python_version=lambda: "3.14.11",
            )
        git = next(item for item in result["tools"] if item["id"] == "git")
        self.assertTrue(git["installed"])
        self.assertEqual(git["status"], "version_unavailable")


if __name__ == "__main__":
    unittest.main()
