import os
import tempfile
import unittest
from pathlib import Path

from uma_scheduler import LocalScheduler, SchedulerError


class FakeRuntime:
    def __init__(self):
        self.jobs = []
        class Audit:
            def append(self, event):
                return {"seq": 1, "hash": "test"}
        self.audit = Audit()
    def _validate_step(self, step):
        if not isinstance(step, dict) or step.get("op") not in {"list", "read", "write", "mkdir", "delete", "exec", "search"}:
            raise ValueError("invalid step")
    def submit(self, title, steps):
        job = {"id": "job-%d" % (len(self.jobs) + 1), "status": "approval_required" if steps[0]["op"] in {"write", "delete", "mkdir", "exec"} else "completed"}
        self.jobs.append((title, steps, job))
        return job
    def get(self, job_id):
        for _, _, job in self.jobs:
            if job["id"] == job_id:
                return job
        raise ValueError("missing")


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runtime = FakeRuntime()
        self.scheduler = LocalScheduler(self.runtime, Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_schedule_is_disabled_until_operator_enables(self):
        item = self.scheduler.add("revisar", 60, [{"op": "list", "path": "."}])
        self.assertFalse(item["enabled"])
        self.assertEqual(self.scheduler.tick(now=10**12), [])
        self.assertEqual(self.runtime.jobs, [])
        enabled = self.scheduler.set_enabled(item["id"], True)
        self.assertTrue(enabled["enabled"])

    def test_due_schedule_dispatches_once_and_keeps_approval_flow(self):
        item = self.scheduler.add("crear", 60, [{"op": "write", "path": "x", "text": "1"}])
        self.scheduler.set_enabled(item["id"], True)
        due_at = self.scheduler.items[item["id"]]["next_run"]
        result = self.scheduler.tick(now=due_at + 1)
        self.assertEqual(len(result), 1)
        self.assertEqual(self.runtime.jobs[0][2]["status"], "approval_required")
        self.assertEqual(self.scheduler.tick(now=due_at + 2), [])
        self.assertEqual(len(self.runtime.jobs), 1)

    def test_schedule_persists_and_can_be_disabled_or_removed(self):
        item = self.scheduler.add("lectura", 120, [{"op": "list", "path": "."}])
        restored = LocalScheduler(self.runtime, Path(self.tmp.name))
        self.assertEqual(restored.list()[0]["id"], item["id"])
        restored.set_enabled(item["id"], True)
        restored.set_enabled(item["id"], False)
        self.assertIsNone(restored.list()[0]["next_run"])
        self.assertEqual(restored.remove(item["id"])["removed"], item["id"])

    def test_invalid_interval_and_step_rejected(self):
        with self.assertRaises(SchedulerError):
            self.scheduler.add("rápido", 1, [{"op": "list"}])
        with self.assertRaises(ValueError):
            self.scheduler.add("inválido", 60, [{"op": "unknown"}])

    def test_audit_failure_does_not_claim_or_dispatch_due_schedules(self):
        item = self.scheduler.add("auditar antes", 60, [{"op": "list", "path": "."}])
        self.scheduler.set_enabled(item["id"], True)
        original_next_run = self.scheduler.items[item["id"]]["next_run"]

        def fail_audit(_event):
            raise RuntimeError("audit unavailable")

        self.runtime.audit.append = fail_audit
        with self.assertRaises(RuntimeError):
            self.scheduler.tick(now=original_next_run + 1)

        current = self.scheduler.items[item["id"]]
        self.assertEqual(current["next_run"], original_next_run)
        self.assertEqual(current["last_state"], "scheduled")
        self.assertEqual(self.runtime.jobs, [])

    def test_interrupted_dispatch_is_marked_and_not_replayed(self):
        item = self.scheduler.add("recuperar", 60, [{"op": "list", "path": "."}])
        self.scheduler.set_enabled(item["id"], True)
        self.scheduler.items[item["id"]]["last_state"] = "dispatching"
        self.scheduler._save()
        restored = LocalScheduler(self.runtime, Path(self.tmp.name))
        self.assertEqual(restored.items[item["id"]]["last_state"], "dispatch_interrupted")
        self.assertEqual(self.runtime.jobs, [])

    def test_schedule_cannot_be_removed_while_dispatching(self):
        item = self.scheduler.add("ocupada", 60, [{"op": "list", "path": "."}])
        self.scheduler.items[item["id"]]["last_state"] = "dispatching"
        with self.assertRaises(SchedulerError):
            self.scheduler.remove(item["id"])

    def test_corrupted_schedule_registry_is_preserved(self):
        original = b"{broken-schedules"
        self.scheduler.path.write_bytes(original)
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, Path(self.tmp.name))
        self.assertEqual(self.scheduler.path.read_bytes(), original)

    def test_oversized_schedule_registry_fails_closed(self):
        self.scheduler.path.write_bytes(b" " * (self.scheduler.MAX_FILE_BYTES + 1))
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, Path(self.tmp.name))
        self.assertEqual(self.scheduler.path.stat().st_size, self.scheduler.MAX_FILE_BYTES + 1)

    def test_schedule_registry_symlink_is_rejected(self):
        target = Path(self.tmp.name) / "outside-schedules.json"
        original = b"{}"
        target.write_bytes(original)
        registry = self.scheduler.path
        registry.unlink(missing_ok=True)
        try:
            registry.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, Path(self.tmp.name))
        self.assertEqual(target.read_bytes(), original)

    def test_scheduler_state_directory_symlink_is_rejected(self):
        target = Path(self.tmp.name) / "external-state"
        target.mkdir()
        link = Path(self.tmp.name) / "linked-state"
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, link)

    def test_existing_schedule_registry_permissions_are_restricted(self):
        self.scheduler.add("permisos", 60, [{"op": "list", "path": "."}])
        self.scheduler.path.chmod(0o644)
        LocalScheduler(self.runtime, Path(self.tmp.name))
        self.assertEqual(self.scheduler.path.stat().st_mode & 0o777, 0o600)

    def test_corrupted_persisted_schedule_is_rejected(self):
        self.scheduler.add("válida", 60, [{"op": "list", "path": "."}])
        raw = self.scheduler.path.read_text(encoding="utf-8")
        self.scheduler.path.write_text(raw.replace('"interval_seconds": 60', '"interval_seconds": 1'), encoding="utf-8")
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, Path(self.tmp.name))

    def test_enabled_requires_boolean_and_tick_rejects_non_finite_time(self):
        item = self.scheduler.add("validar", 60, [{"op": "list", "path": "."}])
        with self.assertRaises(SchedulerError):
            self.scheduler.set_enabled(item["id"], 1)
        with self.assertRaises(SchedulerError):
            self.scheduler.tick(now=float("nan"))

    def test_non_finite_persisted_schedule_time_is_rejected(self):
        item = self.scheduler.add("fecha", 60, [{"op": "list", "path": "."}])
        self.scheduler.items[item["id"]]["enabled"] = True
        self.scheduler.items[item["id"]]["next_run"] = float("inf")
        self.scheduler._save()
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, Path(self.tmp.name))

    def test_schedule_payload_size_is_bounded(self):
        with self.assertRaises(SchedulerError):
            self.scheduler.add("demasiado grande", 60, [
                {"op": "write", "path": "large.txt", "text": "x" * 600_000}
            ])

    def test_schedule_mutations_roll_back_when_persistence_fails(self):
        item = self.scheduler.add("persistencia", 60, [{"op": "list", "path": "."}])
        original_save = self.scheduler._save
        self.scheduler._save = lambda: (_ for _ in ()).throw(OSError("disk full"))
        try:
            with self.assertRaises(OSError):
                self.scheduler.set_enabled(item["id"], True)
            self.assertFalse(self.scheduler.items[item["id"]]["enabled"])
            self.assertIsNone(self.scheduler.items[item["id"]]["next_run"])
            with self.assertRaises(OSError):
                self.scheduler.remove(item["id"])
            self.assertIn(item["id"], self.scheduler.items)
        finally:
            self.scheduler._save = original_save

    def test_add_rolls_back_when_persistence_fails(self):
        original_save = self.scheduler._save
        self.scheduler._save = lambda: (_ for _ in ()).throw(OSError("disk full"))
        try:
            with self.assertRaises(OSError):
                self.scheduler.add("no persistir", 60, [{"op": "list", "path": "."}])
            self.assertEqual(self.scheduler.items, {})
        finally:
            self.scheduler._save = original_save

    def test_limits_schedule_count(self):
        for index in range(self.scheduler.MAX_SCHEDULES):
            self.scheduler.add("s%d" % index, 60, [{"op": "list", "path": "."}])
        with self.assertRaises(SchedulerError):
            self.scheduler.add("overflow", 60, [{"op": "list", "path": "."}])


    def test_scheduler_rejects_symlinked_parent_directory(self):
        external = Path(self.tmp.name) / "external-parent"
        external.mkdir()
        link = Path(self.tmp.name) / "linked-parent"
        try:
            link.symlink_to(external, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("El entorno no permite enlaces simbólicos")
        with self.assertRaises(SchedulerError):
            LocalScheduler(self.runtime, link / "state")

    def test_scheduler_state_directory_is_private(self):
        self.assertEqual(self.scheduler.state.stat().st_mode & 0o777, 0o700)
        self.scheduler.add("privado", 60, [{"op": "list", "path": "."}])
        self.assertEqual(self.scheduler.path.stat().st_mode & 0o777, 0o600)

if __name__ == "__main__":
    unittest.main()
