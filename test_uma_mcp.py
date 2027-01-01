import os
import tempfile
import unittest
from pathlib import Path
from uma_mcp import BridgeConnection, call_tool, handle_message, tool_catalog


class McpAdapterTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        def bridge(method, path, data=None):
            self.calls.append((method, path, data))
            return {"ok": True, "method": method, "path": path, "data": data}
        self.bridge = bridge

    def test_initialize_and_discovery(self):
        result = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, self.bridge)
        self.assertEqual(result["result"]["serverInfo"]["name"], "uma-local-bridge")
        tools = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, self.bridge)
        self.assertEqual(len(tools["result"]["tools"]), len(tool_catalog()))

    def test_capabilities_tool_uses_host_capability_endpoint(self):
        result = handle_message({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                                 "params": {"name": "uma_capabilities", "arguments": {}}}, self.bridge)
        self.assertFalse(result["result"]["isError"])
        self.assertEqual(self.calls[0][1], "/v1/capabilities")

    def test_read_tool_routes_only_to_local_bridge_contract(self):
        result = handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                 "params": {"name": "uma_workspace_read", "arguments": {"path": "README.md"}}}, self.bridge)
        self.assertFalse(result["result"]["isError"])
        self.assertEqual(self.calls[0][0], "GET")
        self.assertIn("/v1/workspace/read?", self.calls[0][1])

    def test_workspace_history_tool_is_read_only_and_bounded(self):
        result = call_tool("uma_workspace_history", {"path": "src/main.py", "limit": 7}, self.bridge)
        self.assertFalse(result["isError"])
        self.assertEqual(self.calls[0][0], "GET")
        self.assertIn("/v1/workspace/history?", self.calls[0][1])
        self.assertIn("limit=7", self.calls[0][1])
        self.assertIsNone(self.calls[0][2])
        with self.assertRaises(ValueError):
            call_tool("uma_workspace_history", {"path": "../secret"}, self.bridge)
        with self.assertRaises(ValueError):
            call_tool("uma_workspace_history", {"path": "file", "limit": 51}, self.bridge)

    def test_workspace_recovery_tool_is_read_only_and_bounded(self):
        result = call_tool("uma_workspace_recovery", {"limit": 20, "offset": 40}, self.bridge)
        self.assertFalse(result["isError"])
        self.assertEqual(self.calls[0][0], "GET")
        self.assertIn("/v1/workspace/recovery?", self.calls[0][1])
        self.assertIn("offset=40", self.calls[0][1])
        self.assertIsNone(self.calls[0][2])
        with self.assertRaises(ValueError):
            call_tool("uma_workspace_recovery", {"limit": 101}, self.bridge)
        with self.assertRaises(ValueError):
            call_tool("uma_workspace_recovery", {"offset": 10001}, self.bridge)

    def test_workspace_retention_preview_tool_is_read_only_and_bounded(self):
        result = call_tool("uma_workspace_retention_preview",
                           {"keep_latest_per_path": 3, "older_than_days": 45}, self.bridge)
        self.assertFalse(result["isError"])
        self.assertEqual(self.calls[0][0], "GET")
        self.assertIn("/v1/workspace/retention/preview?", self.calls[0][1])
        self.assertIn("keep_latest_per_path=3", self.calls[0][1])
        self.assertIn("older_than_days=45", self.calls[0][1])
        self.assertIsNone(self.calls[0][2])
        with self.assertRaises(ValueError):
            call_tool("uma_workspace_retention_preview", {"keep_latest_per_path": 101}, self.bridge)
        with self.assertRaises(ValueError):
            call_tool("uma_workspace_retention_preview", {"older_than_days": 0}, self.bridge)

    def test_mutating_job_is_submitted_without_human_token(self):
        handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                        "params": {"name": "uma_submit_job", "arguments": {
                            "title": "crear", "steps": [{"op": "write", "path": "a.txt", "text": "x"}]}}}, self.bridge)
        self.assertEqual(self.calls[0][0], "POST")
        self.assertEqual(self.calls[0][1], "/v1/jobs")
        self.assertEqual(self.calls[0][2]["steps"][0]["op"], "write")

    def test_invalid_arguments_do_not_reach_bridge(self):
        result = handle_message({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                 "params": {"name": "uma_jobs", "arguments": {"limit": 999}}}, self.bridge)
        self.assertTrue(result["result"]["isError"])
        self.assertEqual(self.calls, [])

    def test_malformed_params_return_json_rpc_error_without_crashing(self):
        initialize = handle_message({"jsonrpc": "2.0", "id": 7, "method": "initialize",
                                     "params": ["not", "an", "object"]}, self.bridge)
        self.assertEqual(initialize["error"]["code"], -32602)
        call = handle_message({"jsonrpc": "2.0", "id": 8, "method": "tools/call",
                               "params": "malformed"}, self.bridge)
        self.assertEqual(call["error"]["code"], -32602)
        empty_array = handle_message({"jsonrpc": "2.0", "id": 9, "method": "initialize",
                                      "params": []}, self.bridge)
        self.assertEqual(empty_array["error"]["code"], -32602)
        self.assertEqual(self.calls, [])

    def test_bridge_connection_requires_private_regular_token_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            token = state / "agent.token"
            token.write_text("a" * 36, encoding="utf-8")
            os.chmod(token, 0o600)
            connection = BridgeConnection(state)
            self.assertEqual(len(connection.token), 36)
            os.chmod(token, 0o644)
            with self.assertRaises(ValueError):
                BridgeConnection(state)

    def test_bridge_connection_rejects_symlink_and_oversized_token_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            target = state / "target.token"
            target.write_text("a" * 36, encoding="utf-8")
            os.chmod(target, 0o600)
            link = state / "agent.token"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(ValueError):
                BridgeConnection(state)
            link.unlink()
            link.write_text("a" * 4097, encoding="utf-8")
            os.chmod(link, 0o600)
            with self.assertRaises(ValueError):
                BridgeConnection(state)

    def test_bridge_connection_rejects_symlinked_state_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            (outside / "agent.token").write_text("a" * 36, encoding="utf-8")
            os.chmod(outside / "agent.token", 0o600)
            linked = root / "linked"
            try:
                linked.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(ValueError):
                BridgeConnection(linked)

    def test_bridge_connection_rejects_non_loopback_or_prefixed_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            token = Path(tmp) / "agent.token"
            token.write_text("a" * 36, encoding="utf-8")
            os.chmod(token, 0o600)
            for url in ("https://example.com", "http://example.com:8766",
                        "http://127.0.0.1/private", "http://127.0.0.1:99999"):
                with self.assertRaises(ValueError):
                    BridgeConnection(tmp, url)

    def test_notifications_have_no_response(self):
        self.assertIsNone(handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.bridge))


if __name__ == "__main__":
    unittest.main()
