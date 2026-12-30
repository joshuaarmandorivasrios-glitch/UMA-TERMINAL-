import os
import tempfile
import unittest
from pathlib import Path

from uma_agents import AgentRegistry, PROFILES


class AgentRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.registry = AgentRegistry(Path(self.tmp.name) / "state")

    def tearDown(self):
        self.tmp.cleanup()

    def test_catalog_has_independent_agent_profiles(self):
        rows = self.registry.list_agents(False)["agents"]
        self.assertEqual({row["id"] for row in rows}, set(PROFILES))
        self.assertEqual(next(row for row in rows if row["id"] == "uma_runtime")["status"], "offline")

    def test_internal_runtime_status_tracks_bridge(self):
        self.assertEqual(self.registry.get("uma_runtime", True)["status"], "connected")

    def test_command_adapter_requires_real_executable(self):
        with self.assertRaises(ValueError):
            self.registry.configure("nova", "not-a-real-uma-executable-xyz")
        candidate = Path(self.tmp.name) / "agent-cli"
        candidate.write_text("#!/bin/sh\\necho adapter\\n", encoding="utf-8")
        candidate.chmod(0o700)
        row = self.registry.configure("nova", str(candidate))
        self.assertEqual(row["status"], "adapter_ready")
        self.assertNotIn(str(candidate), str(row))

    def test_remove_only_affects_configurable_profile(self):
        with self.assertRaises(ValueError):
            self.registry.remove("uma_runtime")
        self.registry.remove("nova")
        self.assertEqual(self.registry.get("nova")["status"], "not_configured")


if __name__ == "__main__":
    unittest.main()
