import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from uma_projects import ProjectRegistry, ProjectError


class ProjectRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.state = self.base / "state"
        self.root = self.base / "project-a"
        self.root.mkdir()
        (self.root / "src").mkdir()
        (self.root / "src" / "main.py").write_text("print('UMA')\n", encoding="utf-8")
        (self.root / ".env").write_text("SECRET=never", encoding="utf-8")
        (self.root / ".git").mkdir()
        (self.root / ".git" / "config").write_text("secret", encoding="utf-8")
        (self.root / "large.txt").write_bytes(b"x" * (256 * 1024 + 1))
        self.registry = ProjectRegistry(self.state)

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_activate_and_persist_private_registry(self):
        first = self.registry.add("Proyecto Alfa", str(self.root))
        second_root = self.base / "project-b"
        second_root.mkdir()
        second = self.registry.add("Proyecto Beta", str(second_root))
        self.assertTrue(first["active"])
        self.assertFalse(second["active"])
        active = self.registry.activate(second["id"])
        self.assertTrue(active["active"])
        restored = ProjectRegistry(self.state)
        self.assertEqual(restored.active_id, second["id"])
        self.assertEqual(len(restored.projects), 2)
        self.assertEqual((self.state / "projects.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o700)

    def test_duplicate_names_and_overlapping_roots_are_rejected(self):
        self.registry.add("Proyecto Alfa", str(self.root))
        with self.assertRaises(ProjectError):
            self.registry.add("proyecto alfa", str(self.base / "project-a"))
        child = self.root / "src"
        with self.assertRaises(ProjectError):
            self.registry.add("Proyecto Hijo", str(child))
        with self.assertRaises(ProjectError):
            self.registry.add("Proyecto Padre", str(self.base))

    def test_workspace_list_and_read_filter_secrets_and_large_files(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        listing = self.registry.workspace_list(project["id"], ".")
        names = [entry["name"] for entry in listing["entries"]]
        self.assertIn("src", names)
        self.assertNotIn(".env", names)
        self.assertNotIn(".git", names)
        large = next(entry for entry in listing["entries"] if entry["name"] == "large.txt")
        self.assertFalse(large["readable"])
        data = self.registry.workspace_read(project["id"], "src/main.py")
        self.assertEqual(data["content"], "print('UMA')\n")
        self.assertEqual(len(data["sha256"]), 64)

    def test_rejects_traversal_protected_paths_and_symlinks(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        for path in ("../state/projects.json", ".env", ".git/config", "/etc/passwd"):
            with self.subTest(path=path):
                with self.assertRaises(ProjectError):
                    self.registry.workspace_read(project["id"], path)
        outside = self.base / "outside.txt"
        outside.write_text("outside", encoding="utf-8")
        link = self.root / "escape.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(ProjectError):
            self.registry.workspace_read(project["id"], "escape.txt")

    def test_workspace_search_finds_nested_utf8_text_and_skips_protected_files(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        (self.root / "src" / "main.py").write_text("saludo = 'Buenos días'\\nprint('UMA')\\n", encoding="utf-8")
        (self.root / ".env").write_text("Buenos días SECRET=private\\n", encoding="utf-8")
        result = self.registry.workspace_search(project["id"], "buenos días")
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["path"], "src/main.py")
        self.assertEqual(result["results"][0]["line"], 1)
        self.assertNotIn(".env", [item["path"] for item in result["results"]])
        self.assertFalse(result["truncated"])

    def test_workspace_search_rejects_empty_or_oversized_queries(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        for query in ("", "   ", "x" * 201, "bad\0query"):
            with self.subTest(query=query[:20]):
                with self.assertRaises(ProjectError):
                    self.registry.workspace_search(project["id"], query)

    def test_remove_active_project_selects_next(self):
        first = self.registry.add("Proyecto Alfa", str(self.root))
        second_root = self.base / "project-b"
        second_root.mkdir()
        second = self.registry.add("Proyecto Beta", str(second_root))
        self.registry.activate(second["id"])
        result = self.registry.remove(second["id"])
        self.assertEqual(result["active_id"], first["id"])
        self.assertEqual(len(self.registry.list_projects()["projects"]), 1)

    def test_large_file_is_rejected_before_reading_contents(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        large = self.root / "large.txt"
        self.assertGreater(large.stat().st_size, 256 * 1024)
        with patch.object(Path, "read_bytes", side_effect=AssertionError("unbounded read attempted")):
            with self.assertRaises(ProjectError):
                self.registry.workspace_read(project["id"], "large.txt")

    def test_workspace_read_rejects_non_regular_file(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        folder = self.root / "folder"
        folder.mkdir()
        with self.assertRaises(ProjectError):
            self.registry.workspace_read(project["id"], "folder")

    def test_nul_bytes_and_backslash_paths_are_rejected(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        binary = self.root / "binary.dat"
        binary.write_bytes(b"safe\0secret")
        listing = self.registry.workspace_list(project["id"], ".")
        entry = next(item for item in listing["entries"] if item["name"] == "binary.dat")
        self.assertFalse(entry["readable"])
        with self.assertRaises(ProjectError):
            self.registry.workspace_read(project["id"], "binary.dat")
        with self.assertRaises(ProjectError):
            self.registry.workspace_read(project["id"], r"src\main.py")
        with self.assertRaises(ProjectError):
            self.registry.workspace_read(project["id"], "src/\0main.py")

    def test_workspace_listing_is_capped_at_300_entries(self):
        project = self.registry.add("Proyecto Alfa", str(self.root))
        for index in range(305):
            (self.root / ("file-%03d.txt" % index)).write_text("x", encoding="utf-8")
        listing = self.registry.workspace_list(project["id"], ".")
        self.assertEqual(len(listing["entries"]), 300)

    def test_public_listing_does_not_expose_absolute_paths(self):
        self.registry.add("Proyecto Alfa", str(self.root))
        payload = json.dumps(self.registry.list_projects())
        self.assertNotIn(str(self.base), payload)

    def test_existing_registry_permissions_are_restricted_on_load(self):
        self.state.mkdir(parents=True, exist_ok=True)
        registry_file = self.state / "projects.json"
        registry_file.write_text('{"projects":[],"active_id":null}', encoding="utf-8")
        registry_file.chmod(0o644)
        ProjectRegistry(self.state)
        self.assertEqual(registry_file.stat().st_mode & 0o777, 0o600)

    def test_registry_symlink_is_rejected_without_reading_target(self):
        target = self.base / "external-registry.json"
        target.write_text(json.dumps({"projects": []}), encoding="utf-8")
        registry_file = self.state / "projects.json"
        registry_file.symlink_to(target)
        with self.assertRaises(ProjectError):
            ProjectRegistry(self.state)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"projects": []})

    def test_oversized_registry_fails_closed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        registry_file = self.state / "projects.json"
        registry_file.write_bytes(b" " * (1024 * 1024 + 1))
        with self.assertRaises(ProjectError):
            ProjectRegistry(self.state)
        self.assertGreater(registry_file.stat().st_size, 1024 * 1024)

    def test_corrupted_registry_is_preserved_and_not_silently_reset(self):
        self.state.mkdir(parents=True, exist_ok=True)
        registry_file = self.state / "projects.json"
        original = b"{corrupted-json"
        registry_file.write_bytes(original)
        with self.assertRaises(ProjectError):
            ProjectRegistry(self.state)
        self.assertEqual(registry_file.read_bytes(), original)
    def test_valid_json_with_invalid_registry_shape_fails_closed(self):
        self.state.mkdir(parents=True, exist_ok=True)
        registry_file = self.state / "projects.json"
        original = b'{"projects": "not-a-list"}'
        registry_file.write_bytes(original)
        with self.assertRaises(ProjectError):
            ProjectRegistry(self.state)
        self.assertEqual(registry_file.read_bytes(), original)


    def test_state_directory_symlink_is_rejected(self):
        target = self.base / "external-state"
        target.mkdir()
        link = self.base / "state-link"
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(ProjectError):
            ProjectRegistry(link)


if __name__ == "__main__":
    unittest.main()
