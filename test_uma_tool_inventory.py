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


if __name__ == "__main__":
    unittest.main()
