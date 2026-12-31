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
        candidate.write_text("#!/bin/sh\necho adapter\n", encoding="utf-8")
        candidate.chmod(0o700)
        row = self.registry.configure("nova", str(candidate))
        self.assertEqual(row["status"], "adapter_ready")
        self.assertNotIn(str(candidate), str(row))

    def test_corrupt_agent_registry_is_ignored_safely(self):
        self.registry.path.write_text('{"nova":"not-an-object","claude":{"executable":42}}', encoding="utf-8")
        self.assertEqual(self.registry.get("nova")["status"], "not_configured")
        self.assertEqual(self.registry.get("claude")["status"], "not_configured")

    def test_corrupt_registry_is_not_overwritten_by_configuration(self):
        self.registry.path.write_text("{broken", encoding="utf-8")
        candidate = Path(self.tmp.name) / "agent-cli"
        candidate.write_text("#!/bin/sh\necho adapter\n", encoding="utf-8")
        candidate.chmod(0o700)
        with self.assertRaises(ValueError):
            self.registry.configure("nova", str(candidate))
        self.assertEqual(self.registry.path.read_text(encoding="utf-8"), "{broken")

    def test_agent_registry_rejects_symlinked_state_directory(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        linked = Path(self.tmp.name) / "linked"
        try:
            linked.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            AgentRegistry(linked)
        self.assertEqual(list(outside.iterdir()), [])

    def test_agent_registry_persistence_is_private_and_atomic(self):
        candidate = Path(self.tmp.name) / "agent-cli"
        candidate.write_text("#!/bin/sh\\necho adapter\\n", encoding="utf-8")
        candidate.chmod(0o700)
        self.registry.configure("nova", str(candidate))
        self.assertEqual(self.registry.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.registry.state.stat().st_mode & 0o777, 0o700)
        self.assertEqual(list(self.registry.state.glob(".agents-*.tmp")), [])

    def test_remove_only_affects_configurable_profile(self):
        with self.assertRaises(ValueError):
            self.registry.remove("uma_runtime")
        self.registry.remove("nova")
        self.assertEqual(self.registry.get("nova")["status"], "not_configured")


if __name__ == "__main__":
    unittest.main()
