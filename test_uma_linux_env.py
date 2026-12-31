import unittest
from unittest import mock

import uma_linux_env as env


class LinuxEnvironmentTests(unittest.TestCase):
    def test_rejects_non_termux_host(self):
        with mock.patch.object(env, "_termux", return_value=False):
            with self.assertRaises(env.LinuxEnvError):
                env.build_command("list")

    def test_requires_installed_proot_distro(self):
        with mock.patch.object(env, "_termux", return_value=True), \
             mock.patch.object(env.shutil, "which", return_value=None):
            with self.assertRaises(env.LinuxEnvError):
                env.build_command("list")

    def test_login_builds_interactive_command(self):
        with mock.patch.object(env, "_termux", return_value=True), \
             mock.patch.object(env.shutil, "which", return_value="/usr/bin/proot-distro"):
            self.assertEqual(env.build_command("login", "debian"),
                             ["/usr/bin/proot-distro", "login", "debian"])

    def test_run_passes_argv_without_shell(self):
        with mock.patch.object(env, "_termux", return_value=True), \
             mock.patch.object(env.shutil, "which", return_value="/usr/bin/proot-distro"):
            self.assertEqual(env.build_command("run", "debian", ["apt", "install", "nodejs"]),
                             ["/usr/bin/proot-distro", "login", "debian", "--", "apt", "install", "nodejs"])

    def test_rejects_invalid_distro_name(self):
        with mock.patch.object(env, "_termux", return_value=True), \
             mock.patch.object(env.shutil, "which", return_value="/usr/bin/proot-distro"):
            with self.assertRaises(env.LinuxEnvError):
                env.build_command("login", "../../home")

    def test_install_requires_confirmation(self):
        with mock.patch.object(env, "_termux", return_value=True), \
             mock.patch.object(env.shutil, "which", return_value="/usr/bin/proot-distro"), \
             mock.patch.object(env.subprocess, "run") as run:
            with self.assertRaises(env.LinuxEnvError):
                env.main(["install", "debian"])
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
