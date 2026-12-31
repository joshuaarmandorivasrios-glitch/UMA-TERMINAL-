import unittest
from unittest import mock

import uma_telemetry


class TelemetryTests(unittest.TestCase):
    def test_snapshot_has_stable_schema_and_no_sensitive_process_data(self):
        value = uma_telemetry.collect_telemetry()
        self.assertEqual(value["source"], "local-host")
        self.assertIsInstance(value["platform"], str)
        self.assertIsInstance(value["architecture"], str)
        self.assertIsInstance(value["python_version"], str)
        self.assertTrue(value["cpu_count"] is None or value["cpu_count"] > 0)
        self.assertIn("total_bytes", value["memory"])
        self.assertIn("free_bytes", value["disk_home"])
        self.assertNotIn("processes", value)
        self.assertNotIn("username", value)
        self.assertGreater(value["sampled_at"], 0)

    def test_optional_metrics_can_be_unavailable(self):
        with mock.patch.object(uma_telemetry, "_meminfo", return_value=(None, None)), \
             mock.patch.object(uma_telemetry.shutil, "disk_usage", side_effect=OSError("denied")), \
             mock.patch.object(uma_telemetry.os, "getloadavg", side_effect=OSError("unsupported"), create=True), \
             mock.patch.object(uma_telemetry.Path, "read_text", side_effect=OSError("unavailable")):
            value = uma_telemetry.collect_telemetry()
        self.assertIsNone(value["memory"]["available_bytes"])
        self.assertIsNone(value["disk_home"]["free_bytes"])
        self.assertIsNone(value["uptime_seconds"])

    def test_memory_parser_handles_missing_proc_file(self):
        with mock.patch.object(uma_telemetry.Path, "read_text", side_effect=OSError("missing")):
            self.assertEqual(uma_telemetry._meminfo(), (None, None))


if __name__ == "__main__":
    unittest.main()
