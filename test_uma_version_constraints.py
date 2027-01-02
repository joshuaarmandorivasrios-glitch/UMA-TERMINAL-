import unittest

from uma_version_constraints import (
    compare_debian, compare_rpm, evaluate_version_constraint,
)


class DebianVersionTests(unittest.TestCase):
    def test_epoch_and_revision_order(self):
        self.assertGreater(compare_debian("2:1.0-1", "1:9.9-9"), 0)
        self.assertLess(compare_debian("1.0~rc1", "1.0"), 0)
        self.assertLess(compare_debian("1.0-1", "1.0-2"), 0)
        self.assertEqual(compare_debian("1.001", "1.1"), 0)

    def test_debian_constraints(self):
        self.assertEqual(evaluate_version_constraint("apt", "1.4", ">= 1.2")["status"], "satisfied")
        self.assertEqual(evaluate_version_constraint("pkg", "1.0~beta", ">= 1.0")["status"], "unsatisfied")


class RpmVersionTests(unittest.TestCase):
    def test_numeric_and_alpha_segments(self):
        self.assertGreater(compare_rpm("1.10", "1.9"), 0)
        self.assertLess(compare_rpm("1.0~rc1", "1.0"), 0)
        self.assertLess(compare_rpm("1.0", "1.0^git1"), 0)
        self.assertGreater(compare_rpm("2.0", "1.99"), 0)

    def test_rpm_constraints(self):
        self.assertEqual(evaluate_version_constraint("dnf", "2.1-3", ">= 2.0")["status"], "satisfied")
        self.assertEqual(evaluate_version_constraint("pacman", "1.2", "< 1.0")["status"], "unsatisfied")


class UnsupportedVersionTests(unittest.TestCase):
    def test_unsupported_manager_and_missing_version_are_unknown(self):
        self.assertEqual(evaluate_version_constraint("apk", "1.2", ">= 1.0")["status"], "unknown")
        self.assertEqual(evaluate_version_constraint("apt", None, ">= 1.0")["status"], "unknown")

    def test_unconstrained_dependency_does_not_require_version(self):
        self.assertEqual(evaluate_version_constraint("apt", None, None)["status"], "not_required")


if __name__ == "__main__":
    unittest.main()
