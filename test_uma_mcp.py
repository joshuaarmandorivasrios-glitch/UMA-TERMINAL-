import unittest
from uma_mcp import call_tool, handle_message, tool_catalog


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

    def test_notifications_have_no_response(self):
        self.assertIsNone(handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.bridge))


if __name__ == "__main__":
    unittest.main()
