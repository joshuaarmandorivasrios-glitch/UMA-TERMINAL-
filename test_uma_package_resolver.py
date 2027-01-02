import unittest

from uma_package_resolver import (
    PackageResolutionError, parse_package_metadata, resolve_package_dependencies,
)


class PackageMetadataParserTests(unittest.TestCase):
    def test_parses_debian_dependencies_alternatives_and_constraints(self):
        raw = """Package: app
Version: 2.0
Architecture: all
Pre-Depends: libc6 (>= 2.30)
Depends: python3 (>= 3.10), libssl3 | libssl1.1
Recommends: git
Conflicts: old-app
"""
        result = parse_package_metadata("apt", raw, "app")
        self.assertEqual(result["status"], "parsed")
        self.assertEqual(result["name"], "app")
        self.assertEqual(result["version"], "2.0")
        self.assertEqual([x["name"] for x in result["dependencies"][0]], ["libc6"])
        self.assertEqual(result["dependencies"][0][0]["constraint"], ">= 2.30")
        self.assertEqual([x["name"] for x in result["dependencies"][2]], ["libssl3", "libssl1.1"])
        self.assertEqual(result["optional_dependencies"][0][0]["name"], "git")
        self.assertEqual(result["conflicts"][0]["name"], "old-app")

    def test_debian_metadata_must_match_requested_package_exactly(self):
        result = parse_package_metadata("apt", "Package: unrelated-prefix" + "\n" + "Version: 1" + "\n", "unrelated")
        self.assertEqual(result["status"], "unparsed")
        self.assertTrue(any("No se reconoció" in item for item in result["warnings"]))

    def test_parses_pacman_fields(self):
        raw = """Repository : extra
Name : app
Version : 1.2-1
Architecture : x86_64
Depends On : glibc>=2.30 zlib
Optional Deps : git: for source control
Conflicts With : old-app
"""
        result = parse_package_metadata("pacman", raw, "app")
        self.assertEqual(result["name"], "app")
        self.assertEqual(result["version"], "1.2-1")
        self.assertEqual([x[0]["name"] for x in result["dependencies"]], ["glibc", "zlib"])
        self.assertEqual(result["optional_dependencies"][0][0]["name"], "git")
        self.assertEqual(result["conflicts"][0]["name"], "old-app")

    def test_parses_yum_requires_and_conflicts(self):
        raw = """Name : app
Version : 2.0
Requires : liba >= 1
Conflicts : old-app
"""
        result = parse_package_metadata("yum", raw, "app")
        self.assertEqual(result["status"], "parsed")
        self.assertEqual(result["dependencies"][0][0]["name"], "liba")
        self.assertEqual(result["conflicts"][0]["name"], "old-app")

    def test_unknown_and_unsupported_formats_are_not_guessed(self):
        self.assertEqual(parse_package_metadata("apk", "x", "x")["status"], "unsupported")
        self.assertEqual(parse_package_metadata("apt", "garbage", "x")["status"], "unparsed")

    def test_architecture_condition_matches_normalized_host(self):
        result = parse_package_metadata(
            "apt", "Package: app\nDepends: libc6 [amd64]\n", "app",
            host_architecture="x86_64")
        self.assertEqual(result["dependencies"][0][0]["name"], "libc6")
        self.assertEqual(result["dependencies"][0][0]["architecture_status"], "satisfied")

    def test_architecture_condition_excludes_other_architecture(self):
        raw = "\n".join(("Package: app", "Depends: libc6 [any !arm64]")) + "\n"
        result = parse_package_metadata(
            "apt", raw, "app", host_architecture="aarch64")
        self.assertEqual(result["dependencies"], [])

    def test_negative_architecture_condition_overrides_any(self):
        result = parse_package_metadata(
            "apt", "Package: app\\nDepends: libc6 [any !arm64]\\n", "app",
            host_architecture="aarch64")
        self.assertEqual(result["dependencies"], [])

    def test_build_profile_condition_is_preserved_as_unknown(self):
        result = parse_package_metadata(
            "apt", "Package: app\nDepends: libc6 <stage1>\n", "app",
            host_architecture="x86_64")
        atom = result["dependencies"][0][0]
        self.assertEqual(atom["profile_condition"], "stage1")
        self.assertEqual(atom["profile_status"], "unknown")

    def test_debian_continuation_lines_are_preserved(self):
        raw = "Package: app\nDepends: one,\n two (>= 1)\n"
        result = parse_package_metadata("apt", raw, "app")
        self.assertEqual([g[0]["name"] for g in result["dependencies"]], ["one", "two"])


class PackageDependencyResolverTests(unittest.TestCase):
    def setUp(self):
        self.metadata = {
            "app": "Package: app\nVersion: 2\nDepends: liba (>= 1), libb | libb-alt\n",
            "liba": "Package: liba\nVersion: 1.5\nDepends: libc\n",
            "libb": "Package: libb\nVersion: 3\n",
            "libb-alt": "Package: libb-alt\nVersion: 3\n",
            "libc": "Package: libc\nVersion: 4\n",
        }
        self.calls = []
    def lookup(self, manager, package, **kwargs):
        self.calls.append((manager, package, kwargs))
        raw = self.metadata.get(package)
        return {"status": "found", "output": raw} if raw else {"status": "not_found", "output": ""}
    def test_builds_bounded_graph_and_selects_first_available_alternative(self):
        result = resolve_package_dependencies("apt", "app", query_fn=self.lookup)
        self.assertEqual(result["status"], "complete")
        self.assertEqual({n["name"] for n in result["nodes"]}, {"app", "liba", "libb", "libc"})
        self.assertNotIn("libb-alt", {n["name"] for n in result["nodes"]})
        edge = next(item for item in result["edges"] if item["to"] == "liba")
        self.assertEqual(edge["version_constraint"], ">= 1")
        self.assertTrue(edge["constraint_evaluated"])
        self.assertEqual(edge["constraint_status"], "satisfied")
        self.assertEqual(edge["candidate_version"], "1.5")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["network_access"])
        self.assertLessEqual(result["queries"], result["limits"]["max_queries"])
    def test_skips_candidate_with_incompatible_cached_version(self):
        data = {
            "app": "Package: app\nDepends: liba (>= 1.0) | libb (>= 1.0)\n",
            "liba": "Package: liba\nVersion: 0.9\n",
            "libb": "Package: libb\nVersion: 1.5\n",
        }
        result = resolve_package_dependencies("apt", "app", query_fn=lambda m,p,**k:
            {"status": "found", "output": data[p]} if p in data
            else {"status": "not_found", "output": ""})
        edge = next(item for item in result["edges"] if item["from"] == "app")
        self.assertEqual(edge["to"], "libb")
        self.assertEqual(edge["constraint_status"], "satisfied")
        self.assertTrue(any("incompatible" in item for item in result["warnings"]))

    def test_skips_candidate_with_incompatible_architecture(self):
        data = {
            "app": "Package: app\nDepends: liba [amd64] | libb [arm64]\n",
            "liba": "Package: liba\nVersion: 1\nArchitecture: amd64\n",
            "libb": "Package: libb\nVersion: 1\nArchitecture: arm64\n",
        }
        result = resolve_package_dependencies(
            "apt", "app", architecture="x86_64",
            query_fn=lambda m,p,**k: {"status":"found","output":data[p]} if p in data
            else {"status":"not_found","output":""})
        self.assertEqual(result["edges"][0]["to"], "liba")
        self.assertEqual(result["edges"][0]["architecture_status"], "satisfied")
        self.assertTrue(result["architecture_conditions_evaluated"])

    def test_missing_dependency_is_reported(self):
        result = resolve_package_dependencies("apt", "app", query_fn=lambda m,p,**k:
            {"status": "found", "output": "Package: app\nDepends: absent-pkg\n"} if p == "app"
            else {"status": "not_found", "output": ""})
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["unresolved"][0]["alternatives"], ["absent-pkg"])
    def test_cycles_are_reported(self):
        data = {"app":"Package: app\nDepends: liba\n", "liba":"Package: liba\nDepends: app\n"}
        result = resolve_package_dependencies("apt", "app", query_fn=lambda m,p,**k:
            {"status":"found","output":data[p]})
        self.assertTrue(result["cycles"])
    def test_yum_manager_is_supported_by_resolver(self):
        result = resolve_package_dependencies("yum", "app", query_fn=lambda m,p,**k:
            {"status": "found", "output": "Name : app\nVersion : 1\n"} if p == "app"
            else {"status": "not_found", "output": ""})
        self.assertEqual(result["manager"], "yum")
        self.assertEqual(result["status"], "complete")

    def test_invalid_package_is_rejected(self):
        with self.assertRaises(PackageResolutionError):
            resolve_package_dependencies("apt", "../etc", query_fn=self.lookup)


if __name__ == "__main__":
    unittest.main()
