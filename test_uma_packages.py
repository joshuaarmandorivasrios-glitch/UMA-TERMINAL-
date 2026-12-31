import os
import unittest
from unittest import mock

import uma_packages as packages


class PackageManagerTests(unittest.TestCase):
    def test_termux_detects_pkg(self):
        with mock.patch.object(packages.os, "name", "posix"), \
             mock.patch.dict(packages.os.environ, {"PREFIX": "/data/data/com.termux/files/usr"}, clear=True), \
             mock.patch.object(packages.shutil, "which", side_effect=lambda name: "/usr/bin/pkg" if name == "pkg" else None):
            found = packages.detect_managers()
        self.assertEqual([m.id for m in found], ["pkg"])

    def test_windows_prefers_native_winget_when_present(self):
        with mock.patch.object(packages.os, "name", "nt"), \
             mock.patch.object(packages.shutil, "which", side_effect=lambda name: "C:/winget.exe" if name == "winget" else None):
            found = packages.detect_managers()
        self.assertEqual([m.id for m in found], ["winget"])

    def test_command_uses_argv_without_shell(self):
        manager = packages.Manager("pkg", "/usr/bin/pkg", "termux",
                                   ("install", "{name}"), ("uninstall", "{name}"),
                                   ("search", "{name}"), ("update",), ("upgrade",), ("list-installed",))
        self.assertEqual(packages.build_command(manager, "install", "nodejs"),
                         ["/usr/bin/pkg", "install", "nodejs"])

    def test_rejects_control_characters(self):
        manager = packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                                   ("uninstall", "{name}"), ("search", "{name}"),
                                   ("update",), ("upgrade",), ("list-installed",))
        with self.assertRaises(packages.PackageError):
            packages.build_command(manager, "install", "nodejs\nwhoami")

    def test_mutation_requires_explicit_yes(self):
        with mock.patch.object(packages, "detect_managers", return_value=[
            packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                             ("uninstall", "{name}"), ("search", "{name}"),
                             ("update",), ("upgrade",), ("list-installed",))
        ]), mock.patch.object(packages, "run_command") as run:
            result = packages.main(["install", "python"])
        self.assertEqual(result, 2)
        run.assert_not_called()

    def test_search_is_not_treated_as_mutation(self):
        manager = packages.Manager("pkg", "pkg", "termux", ("install", "{name}"),
                                   ("uninstall", "{name}"), ("search", "{name}"),
                                   ("update",), ("upgrade",), ("list-installed",))
        with mock.patch.object(packages, "detect_managers", return_value=[manager]), \
             mock.patch.object(packages, "run_command", return_value=mock.Mock(returncode=0)) as run:
            result = packages.main(["search", "python"])
        self.assertEqual(result, 0)
        run.assert_called_once_with(["pkg", "search", "python"])


    def test_confirmation_flags_are_added_only_after_explicit_authorization(self):
        manager = packages.Manager("pkg", "/usr/bin/pkg", "termux",
                                   ("install", "{name}"), ("uninstall", "{name}"),
                                   ("search", "{name}"), ("update",), ("upgrade",), ("list-installed",))
        self.assertEqual(packages.build_command(manager, "install", "git"),
                         ["/usr/bin/pkg", "install", "git"])
        self.assertEqual(packages.build_command(manager, "install", "git", confirmed=True),
                         ["/usr/bin/pkg", "install", "git", "-y"])
        apt = packages.Manager("apt", "/usr/bin/apt", "debian", ("install", "{name}"),
                               ("remove", "{name}"), ("search", "{name}"), ("update",),
                               ("upgrade",), ("list", "--installed"))
        self.assertEqual(packages.build_command(apt, "upgrade", confirmed=True),
                         ["/usr/bin/apt", "upgrade", "-y"])
        pacman = packages.Manager("pacman", "/usr/bin/pacman", "arch", ("-S", "{name}"),
                                  ("-R", "{name}"), ("-Ss", "{name}"), ("-Sy",),
                                  ("-Syu",), ("-Q",))
        self.assertEqual(packages.build_command(pacman, "install", "git", confirmed=True),
                         ["/usr/bin/pacman", "-S", "git", "--noconfirm"])

    def test_update_upgrade_and_list_work_without_package_name(self):
        manager = packages.Manager("apt", "/usr/bin/apt", "debian", ("install", "{name}"),
                                   ("remove", "{name}"), ("search", "{name}"), ("update",),
                                   ("upgrade",), ("list", "--installed"))
        self.assertEqual(packages.build_command(manager, "update"), ["/usr/bin/apt", "update"])
        self.assertEqual(packages.build_command(manager, "upgrade", confirmed=True),
                         ["/usr/bin/apt", "upgrade", "-y"])
        self.assertEqual(packages.build_command(manager, "list"),
                         ["/usr/bin/apt", "list", "--installed"])

if __name__ == "__main__":
    unittest.main()
