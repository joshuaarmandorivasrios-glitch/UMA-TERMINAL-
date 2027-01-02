import unittest
from unittest.mock import patch

from uma_package_audit import (
    PackageAuditError, audit_package_dependencies, query_installed_package,
)


class InstalledPackageQueryTests(unittest.TestCase):
    def test_parses_dpkg_query_output(self):
        completed = type("Result", (), {"returncode": 0,
            "stdout": b"libssl3:amd64\t3.0.2-0\t amd64\n", "stderr": b""})()
        with patch("uma_package_audit.shutil.which", return_value="/usr/bin/dpkg-query"), \
             patch("uma_package_audit.subprocess.run", return_value=completed) as run:
            result = query_installed_package("apt", "libssl3")
        self.assertEqual(result["status"], "installed")
        self.assertEqual(result["version"], "3.0.2-0")
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_nonzero_exit_means_missing(self):
        completed = type("Result", (), {"returncode": 1, "stdout": b"", "stderr": b"package not found"})()
        with patch("uma_package_audit.shutil.which", return_value="/usr/bin/dpkg-query"), \
             patch("uma_package_audit.subprocess.run", return_value=completed):
            self.assertEqual(query_installed_package("apt", "missing")["status"], "missing")

    def test_unclassified_manager_error_is_unknown(self):
        completed = type("Result", (), {"returncode": 1, "stdout": b"",
            "stderr": b"permission denied"})()
        with patch("uma_package_audit.shutil.which", return_value="/usr/bin/dpkg-query"), \
             patch("uma_package_audit.subprocess.run", return_value=completed):
            self.assertEqual(query_installed_package("apt", "git")["status"], "unknown")

    def test_unknown_manager_is_unknown(self):
        self.assertEqual(query_installed_package("winget", "git")["status"], "unknown")

    def test_timeout_is_unknown(self):
        import subprocess
        with patch("uma_package_audit.shutil.which", return_value="/usr/bin/dpkg-query"), \
             patch("uma_package_audit.subprocess.run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(query_installed_package("apt", "git")["status"], "unknown")

    def test_rejects_injection(self):
        with self.assertRaises(PackageAuditError):
            query_installed_package("apt", "--help")


class PackageAuditTests(unittest.TestCase):
    def graph(self, manager, package):
        return {
            "status": "complete", "nodes": [
                {"name": "app", "declared_conflicts": ["oldlib"]},
                {"name": "lib", "declared_conflicts": []},
            ],
        }

    def test_compares_graph_with_installed_state_and_conflicts(self):
        def query(manager, package, **kwargs):
            return {"status": "installed" if package in ("app", "oldlib") else "missing",
                    "version": "1.0", "reason": "fixture"}
        result = audit_package_dependencies("apt", "app", resolver_fn=self.graph,
                                            installed_query_fn=query)
        self.assertEqual(result["installed_count"], 1)
        self.assertEqual(result["conflict_checks"][0]["package"], "oldlib")
        self.assertEqual(result["missing_packages"], ["lib"])
        self.assertEqual(result["declared_conflicts_installed"][0]["conflicts_with"], "oldlib")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["network_access"])

    def test_evaluates_installed_dependency_version_constraint(self):
        graph = {"status": "complete", "nodes": [
            {"name": "app", "declared_conflicts": []},
            {"name": "lib", "declared_conflicts": []},
        ], "edges": [{"from": "app", "to": "lib", "version_constraint": ">= 2.0"}]}
        def query(manager, package, **kwargs):
            return {"status": "installed", "version": "1.5" if package == "lib" else "3.0",
                    "reason": "fixture"}
        result = audit_package_dependencies("apt", "app",
            resolver_fn=lambda m,p: graph, installed_query_fn=query)
        self.assertEqual(result["version_constraints"][0]["status"], "unsatisfied")
        self.assertEqual(result["version_constraint_failures"][0]["package"], "lib")
        self.assertTrue(result["version_constraints_evaluated"])

    def test_missing_dependency_version_does_not_claim_constraint_evaluated(self):
        graph = {"status": "complete", "nodes": [
            {"name": "app", "declared_conflicts": []},
            {"name": "lib", "declared_conflicts": []},
        ], "edges": [{"from": "app", "to": "lib", "version_constraint": ">= 2.0"}]}
        result = audit_package_dependencies("apt", "app",
            resolver_fn=lambda m,p: graph,
            installed_query_fn=lambda m,p,**k: {"status": "missing", "version": None})
        self.assertEqual(result["version_constraints"][0]["status"], "missing")
        self.assertFalse(result["version_constraints"][0]["evaluated"])
        self.assertFalse(result["version_constraints_evaluated"])

    def test_unknown_installed_version_does_not_claim_constraint_success(self):
        graph = {"status": "complete", "nodes": [
            {"name": "app", "declared_conflicts": []},
            {"name": "lib", "declared_conflicts": []},
        ], "edges": [{"from": "app", "to": "lib", "version_constraint": ">= 2.0"}]}
        result = audit_package_dependencies("apt", "app",
            resolver_fn=lambda m,p: graph,
            installed_query_fn=lambda m,p,**k: {"status": "installed", "version": None})
        self.assertEqual(result["version_constraints"][0]["status"], "unknown")
        self.assertFalse(result["version_constraints_evaluated"])

    def test_caps_checks(self):
        graph = {"status": "complete", "nodes":[
            {"name": "pkg%d" % i, "declared_conflicts": []} for i in range(50)
        ]}
        result = audit_package_dependencies("apt", "root",
            resolver_fn=lambda m,p: graph,
            installed_query_fn=lambda m,p,**k: {"status":"unknown"})
        self.assertEqual(result["checks"], 32)
        self.assertEqual(len(result["unknown_packages"]), 32)

    def test_rejects_unknown_manager(self):
        with self.assertRaises(PackageAuditError):
            audit_package_dependencies("winget", "app")


if __name__ == "__main__":
    unittest.main()
