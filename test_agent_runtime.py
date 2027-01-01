import hashlib
import json
import os
import sys
import threading
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_runtime import AgentRuntime, AgentError, _compact_result
from uma_audit import AuditError


class AgentRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / "project"
        self.root.mkdir()
        self.state = base / "state"
        self.token = "test-token-that-is-long-enough-123456"
        self.runtime = AgentRuntime(self.root, self.state, self.token)

    def tearDown(self):
        self.tmp.cleanup()

    def wait_status(self, job_id, wanted):
        import time
        end = time.time() + 5
        while time.time() < end:
            job = self.runtime.get(job_id)
            if job["status"] == wanted:
                return job
            time.sleep(0.02)
        self.fail("estado no alcanzado: " + wanted + "; actual: " + self.runtime.get(job_id)["status"])

    def approve(self, job):
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        self.assertIsNotNone(pending)
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        return self.wait_status(job["id"], "completed")

    def test_audit_failure_does_not_leave_unlaunched_job_queued(self):
        audit_path = self.state / "agent-audit.jsonl"
        audit_path.write_text('{"tampered":true}\\n', encoding="utf-8")
        with self.assertRaises(AgentError):
            self.runtime.submit("no debe quedar en cola", [{"op": "list", "path": "."}])
        self.assertEqual(self.runtime.jobs, {})

    def test_approval_audit_failure_keeps_job_waiting_for_approval(self):
        job = self.runtime.submit("esperar aprobación", [
            {"op": "write", "path": "safe.txt", "text": "contenido"}
        ])
        job = self.wait_status(job["id"], "approval_required")
        audit_path = self.state / "agent-audit.jsonl"
        raw = audit_path.read_text(encoding="utf-8")
        audit_path.write_text(raw.replace("approval.required", "tampered.approval"), encoding="utf-8")
        pending = self.runtime.pending_approval(job["id"])
        with self.assertRaises(AgentError):
            self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        current = self.runtime.get(job["id"])
        self.assertEqual(current["status"], "approval_required")
        self.assertNotIn("approved", current)
        self.assertFalse((self.root / "safe.txt").exists())

    def test_restart_marks_queued_jobs_failed_instead_of_replaying(self):
        original_launch = self.runtime._launch
        self.runtime._launch = lambda _job_id: None
        try:
            job = self.runtime.submit("trabajo interrumpido", [{"op": "list", "path": "."}])
        finally:
            self.runtime._launch = original_launch
        self.assertEqual(job["status"], "queued")
        restarted = AgentRuntime(self.root, self.state, self.token)
        recovered = restarted.get(job["id"])
        self.assertEqual(recovered["status"], "failed")
        self.assertIn("reinicio", recovered["error"])

    def test_runtime_does_not_modify_project_when_state_equals_root(self):
        mode_before = self.root.stat().st_mode & 0o777
        with self.assertRaises(ValueError):
            AgentRuntime(self.root, self.root, self.token)
        self.assertEqual(self.root.stat().st_mode & 0o777, mode_before)

    def test_runtime_rejects_symlinked_state_parent(self):
        real_parent = self.root.parent / "real-state-parent"
        real_parent.mkdir()
        linked_parent = self.root.parent / "linked-state-parent"
        try:
            linked_parent.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            AgentRuntime(self.root, linked_parent / "state", self.token)
        self.assertFalse((real_parent / "state").exists())

    def test_runtime_rejects_state_ancestor_of_project(self):
        with self.assertRaises(ValueError):
            AgentRuntime(self.root, self.root.parent, self.token)
        self.assertTrue(self.root.is_dir())
        self.assertTrue(self.state.is_dir())

    def test_runtime_rejects_symlinked_state_parent_directory(self):
        real_parent = self.root.parent / "real-state-parent"
        real_parent.mkdir()
        linked_parent = self.root.parent / "linked-state-parent"
        try:
            linked_parent.symlink_to(real_parent, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            AgentRuntime(self.root, linked_parent / "uma-state", self.token)
        self.assertFalse((real_parent / "uma-state").exists())

    def test_runtime_rejects_symlinked_state_directory(self):
        outside = Path(self.tmp.name) / "outside-state"
        outside.mkdir()
        linked = Path(self.tmp.name) / "linked-state"
        try:
            linked.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            AgentRuntime(self.root, linked, self.token)
        self.assertEqual(list(outside.iterdir()), [])

    def test_secure_dir_fd_rejects_absolute_paths(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        with self.assertRaises(AgentError):
            self.runtime._secure_dir_fd(str(outside))
        self.assertEqual(list(outside.iterdir()), [])

    def test_project_reads_fail_closed_without_descriptor_relative_open(self):
        with patch("agent_runtime.os.open", None):
            with self.assertRaises(AgentError):
                self.runtime._read_project_bytes("missing.txt", 1024)

    def test_corrupted_jobs_registry_fails_closed(self):
        self.runtime.jobs_file.write_text("{not-json", encoding="utf-8")
        with self.assertRaises(AgentError):
            AgentRuntime(self.root, self.state, self.token)

    def test_corrupted_job_status_type_fails_closed(self):
        job_id = "a" * 24
        payload = {job_id: {
            "id": job_id, "title": "malformed", "status": [], "created": time.time(),
            "updated": time.time(), "steps": [{"op": "list", "path": "."}],
            "cursor": 0, "results": [], "logs": [], "cancel_requested": False
        }}
        self.runtime.jobs_file.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaises(AgentError):
            AgentRuntime(self.root, self.state, self.token)

    def test_job_result_compaction_has_a_hard_size_bound(self):
        compacted = _compact_result({"text": "x" * 100000, "stdout": "y" * 100000})
        self.assertLessEqual(len(json.dumps(compacted).encode("utf-8")), 4096)
        self.assertTrue(compacted["truncated"])

    def test_job_input_total_size_is_bounded(self):
        with self.assertRaises(AgentError):
            self.runtime.submit("trabajo enorme", [
                {"op": "write", "path": "huge.txt", "text": "x" * 1_000_000},
                {"op": "write", "path": "huge2.txt", "text": "y" * 1_000_000}
            ])
        self.assertEqual(self.runtime.jobs, {})

    def test_restart_persists_compacted_logs_and_results(self):
        job = self.runtime.submit("lectura acotada", [{"op": "list", "path": "."}])
        job = self.wait_status(job["id"], "completed")
        data = json.loads(self.runtime.jobs_file.read_text(encoding="utf-8"))
        data[job["id"]]["logs"] = [
            {"time": time.time(), "job_id": job["id"], "type": "test", "detail": "x" * 5000}
            for _ in range(60)
        ]
        self.runtime.jobs_file.write_text(json.dumps(data), encoding="utf-8")
        restarted = AgentRuntime(self.root, self.state, self.token)
        recovered = restarted.get(job["id"])
        self.assertEqual(len(recovered["logs"]), 50)
        self.assertLessEqual(len(recovered["logs"][0]["detail"]), 1024)
        persisted = json.loads(restarted.jobs_file.read_text(encoding="utf-8"))
        self.assertEqual(len(persisted[job["id"]]["logs"]), 50)
        self.assertLessEqual(len(persisted[job["id"]]["logs"][0]["detail"]), 1024)

    def test_authentication_constant_interface(self):
        self.assertTrue(self.runtime.authenticate(self.token))
        self.assertFalse(self.runtime.authenticate("wrong-token"))

    def test_read_job_runs_without_approval(self):
        (self.root / "hello.txt").write_text("hola", encoding="utf-8")
        job = self.runtime.submit("leer archivo", [{"op": "read", "path": "hello.txt"}])
        job = self.wait_status(job["id"], "completed")
        self.assertEqual(job["results"][0]["result"]["text"], "hola")

    def test_approval_fingerprint_is_unique_to_each_job(self):
        step = {"op": "write", "path": "unique.txt", "text": "same"}
        first = self.runtime.submit("primero", [step])
        second = self.runtime.submit("segundo", [step])
        self.wait_status(first["id"], "approval_required")
        self.wait_status(second["id"], "approval_required")
        first_pending = self.runtime.pending_approval(first["id"])
        second_pending = self.runtime.pending_approval(second["id"])
        self.assertNotEqual(first_pending["fingerprint"], second_pending["fingerprint"])
        self.assertEqual(first_pending["expires_in_seconds"], 300)

    def test_expired_approval_returns_job_to_human_review(self):
        job = self.runtime.submit("aprobación temporal", [
            {"op": "write", "path": "expired.txt", "text": "no ejecutar"}
        ])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        original_launch = self.runtime._launch
        self.runtime._launch = lambda _job_id: None
        try:
            self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        finally:
            self.runtime._launch = original_launch
        with self.runtime.lock:
            self.runtime.jobs[job["id"]]["approved"]["expires_at"] = time.time() - 1
            self.runtime._save()
        self.runtime._advance(job["id"])
        current = self.runtime.get(job["id"])
        self.assertEqual(current["status"], "approval_required")
        self.assertNotIn("approved", current)
        self.assertFalse((self.root / "expired.txt").exists())

    def test_write_rejects_malformed_expected_sha256(self):
        for value in ("bad", "a" * 63, "g" * 64, 123):
            with self.subTest(value=value):
                with self.assertRaises(AgentError):
                    self.runtime._validate_step({
                        "op": "write", "path": "file.txt", "text": "safe",
                        "expected_sha256": value
                    })

    def test_write_requires_exact_approval_and_backup_on_overwrite(self):
        job = self.runtime.submit("crear archivo", [{"op": "write", "path": "a.txt", "text": "uno"}])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        with self.assertRaises(AgentError):
            self.runtime.approve(job["id"], pending["index"], "0" * 64)
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        job = self.wait_status(job["id"], "completed")
        self.assertEqual((self.root / "a.txt").read_text(), "uno")

        current = hashlib.sha256((self.root / "a.txt").read_bytes()).hexdigest()
        job = self.runtime.submit("actualizar archivo", [
            {"op": "write", "path": "a.txt", "text": "dos", "expected_sha256": current}
        ])
        job = self.approve(job)
        self.assertEqual(job["status"], "completed")
        self.assertEqual((self.root / "a.txt").read_text(), "dos")
        self.assertEqual(len(list((self.state / "agent-backups").iterdir())), 1)

    def test_backup_store_rejects_symlinked_backup_directory(self):
        outside = Path(self.tmp.name) / "outside-backups"
        outside.mkdir()
        backups = self.state / "agent-backups"
        try:
            backups.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            self.runtime._store_backup("secret.txt", b"private")
        self.assertEqual(list(outside.iterdir()), [])
        self.assertTrue(backups.is_symlink())

    def test_secure_file_operations_create_nested_paths_and_keep_backup(self):
        result = self.runtime._execute({"op": "write", "path": "nested/deep/file.txt", "text": "primero"})
        self.assertEqual(result["backup"], False)
        self.assertEqual((self.root / "nested/deep/file.txt").read_text(encoding="utf-8"), "primero")
        digest = hashlib.sha256(b"primero").hexdigest()
        result = self.runtime._execute({"op": "write", "path": "nested/deep/file.txt",
                                        "text": "segundo", "expected_sha256": digest})
        self.assertTrue(result["backup"])
        self.assertEqual((self.root / "nested/deep/file.txt").read_text(encoding="utf-8"), "segundo")
        backups = list((self.state / "agent-backups").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), b"primero")
        deleted = self.runtime._execute({"op": "delete", "path": "nested/deep/file.txt"})
        self.assertFalse((self.root / "nested/deep/file.txt").exists())
        self.assertTrue((self.state / "agent-backups" / deleted["backup"]).is_file())

    def test_backup_history_tracks_project_path_operation_and_integrity(self):
        self.runtime._execute({"op": "write", "path": "src/main.py", "text": "primero"})
        digest = hashlib.sha256(b"primero").hexdigest()
        self.runtime._execute({"op": "write", "path": "src/main.py", "text": "segundo",
                               "expected_sha256": digest})
        history = self.runtime.workspace_backup_history("src/main.py")
        self.assertEqual(history["count"], 1)
        self.assertEqual(history["versions"][0]["path"], "src/main.py")
        self.assertEqual(history["versions"][0]["operation"], "overwrite")
        self.assertEqual(history["versions"][0]["integrity"], "ok")
        self.runtime._execute({"op": "delete", "path": "src/main.py"})
        history = self.runtime.workspace_backup_history("src/main.py")
        self.assertEqual(history["count"], 2)
        self.assertEqual({row["operation"] for row in history["versions"]}, {"overwrite", "delete"})
        self.assertTrue(all(row["integrity"] == "ok" for row in history["versions"]))

    def test_workspace_recovery_catalog_lists_deleted_paths(self):
        (self.root / "src").mkdir()
        backup = self.runtime._store_backup("deleted.py", b"before deletion", "src/deleted.py", "delete")
        catalog = self.runtime.workspace_recovery_catalog(limit=10, offset=0)
        self.assertEqual(catalog["count"], 1)
        self.assertEqual(catalog["versions"][0]["id"], backup.name)
        self.assertEqual(catalog["versions"][0]["path"], "src/deleted.py")
        self.assertEqual(catalog["versions"][0]["current_state"], "deleted")
        self.assertEqual(catalog["versions"][0]["integrity"], "ok")

    def test_workspace_retention_preview_is_read_only_and_bounded(self):
        self.runtime._store_backup("one.py", b"version one", "src/one.py", "overwrite")
        preview = self.runtime.workspace_retention_preview(keep_latest_per_path=1, older_than_days=1)
        self.assertTrue(preview["dry_run"])
        self.assertFalse(preview["deletion_enabled"])
        self.assertEqual(preview["candidate_count"], 0)
        self.assertEqual(preview["protected_count"], 1)
        with self.assertRaises(AgentError):
            self.runtime.workspace_retention_preview(keep_latest_per_path=0)

    def test_backup_history_rejects_unsafe_path_and_bad_limit(self):
        with self.assertRaises(AgentError):
            self.runtime.workspace_backup_history("../outside")
        with self.assertRaises(AgentError):
            self.runtime.workspace_backup_history("file.txt", 51)

    def test_secure_write_and_delete_reject_symlink_targets_and_parents(self):
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("no tocar", encoding="utf-8")
        try:
            os.symlink(outside, self.root / "linked.txt")
            os.symlink(outside.parent, self.root / "linked-dir")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            self.runtime._execute({"op": "write", "path": "linked.txt", "text": "attack"})
        with self.assertRaises(AgentError):
            self.runtime._execute({"op": "delete", "path": "linked.txt"})
        with self.assertRaises(AgentError):
            self.runtime._execute({"op": "write", "path": "linked-dir/escaped.txt", "text": "attack"})
        self.assertEqual(outside.read_text(encoding="utf-8"), "no tocar")
        self.assertFalse((Path(self.tmp.name) / "escaped.txt").exists())

    def test_write_hash_supports_multibyte_utf8_content(self):
        content = "á" * 600000
        result = self.runtime._execute({"op": "write", "path": "unicode.txt", "text": content})
        expected = hashlib.sha256(content.encode("utf-8")).hexdigest()
        self.assertEqual(result["sha256"], expected)
        self.assertEqual((self.root / "unicode.txt").stat().st_size, len(content.encode("utf-8")))

    def test_exec_requires_approval_and_uses_argv(self):
        job = self.runtime.submit("prueba", [{
            "op": "exec", "argv": [sys.executable, "-c", "print('UMA_OK')"], "timeout": 10
        }])
        job = self.approve(job)
        self.assertEqual(job["status"], "completed")
        result = job["results"][0]["result"]
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("UMA_OK", result["stdout"])

    def test_path_traversal_and_secret_paths_blocked(self):
        for path in ("../outside", ".env", ".git/config", "id_rsa", "a" * 1025):
            with self.assertRaises(AgentError):
                self.runtime.path(path)

    def test_symlink_inside_project_is_rejected(self):
        target = self.root / "real"
        target.mkdir()
        (target / "safe.txt").write_text("safe", encoding="utf-8")
        try:
            os.symlink(target, self.root / "alias")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            self.runtime.path("alias/safe.txt")

    def test_listing_hides_protected_names(self):
        (self.root / ".env").write_text("hidden")
        (self.root / ".git").mkdir()
        (self.root / "visible.txt").write_text("visible")
        outside = Path(self.tmp.name) / "outside-secret.txt"
        outside.write_text("not for listing", encoding="utf-8")
        try:
            os.symlink(outside, self.root / "linked-secret.txt")
        except (OSError, NotImplementedError):
            pass
        job = self.runtime.submit("listar seguro", [{"op": "list", "path": "."}])
        job = self.wait_status(job["id"], "completed")
        names = job["results"][0]["result"]
        self.assertIn("visible.txt", names)
        self.assertNotIn(".env", names)
        self.assertNotIn(".git/", names)
        self.assertNotIn("linked-secret.txt", names)

    def test_symlink_escape_blocked(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        try:
            os.symlink(outside, self.root / "escape")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(AgentError):
            self.runtime.path("escape/secret.txt")

    def test_delete_requires_approval_and_creates_backup(self):
        (self.root / "remove.txt").write_text("preservar")
        job = self.runtime.submit("borrar archivo", [{"op": "delete", "path": "remove.txt"}])
        job = self.approve(job)
        self.assertEqual(job["status"], "completed")
        self.assertFalse((self.root / "remove.txt").exists())
        self.assertEqual(len(list((self.state / "agent-backups").iterdir())), 1)

    def test_limits_and_invalid_shell_string(self):
        with self.assertRaises(AgentError):
            self.runtime.submit("vacío", [])
        with self.assertRaises(AgentError):
            self.runtime.submit("shell no permitido", [{"op": "exec", "argv": "echo hola"}])
        with self.assertRaises(AgentError):
            self.runtime.submit("pasos excesivos", [{"op": "list"}] * 33)

    def test_workspace_list_and_read_are_bounded_and_protected(self):
        (self.root / "src").mkdir()
        (self.root / "src" / "main.py").write_text("print('ok')", encoding="utf-8")
        (self.root / ".env").write_text("SECRET", encoding="utf-8")
        listing = self.runtime.workspace_list("src")
        self.assertEqual(listing["path"], "src")
        self.assertEqual(listing["entries"][0]["name"], "main.py")
        data = self.runtime.workspace_read("src/main.py")
        self.assertEqual(data["content"], "print('ok')")
        with self.assertRaises(AgentError):
            self.runtime.workspace_read("../outside")
        with self.assertRaises(AgentError):
            self.runtime.workspace_read(".env")
        (self.root / "large.txt").write_text("x" * 262145, encoding="utf-8")
        with self.assertRaises(AgentError):
            self.runtime.workspace_read("large.txt")
        (self.root / "binary.bin").write_bytes(b"\x00binary")
        with self.assertRaises(AgentError):
            self.runtime.workspace_read("binary.bin")

    def test_large_workspace_and_job_reads_are_bounded_before_loading(self):
        workspace_large = self.root / "workspace-large.txt"
        workspace_large.write_bytes(b"x" * 262145)
        job_large = self.root / "job-large.txt"
        job_large.write_bytes(b"x" * 1_000_001)
        with patch.object(Path, "read_bytes", side_effect=AssertionError("unbounded read attempted")):
            with self.assertRaises(AgentError):
                self.runtime.workspace_read("workspace-large.txt")
            with self.assertRaises(AgentError):
                self.runtime._execute({"op": "read", "path": "job-large.txt"})

    def test_write_and_delete_reject_oversized_existing_files(self):
        huge = self.root / "huge-existing.txt"
        with huge.open("wb") as stream:
            stream.truncate(16 * 1024 * 1024 + 1)
        with self.assertRaises(AgentError):
            self.runtime._execute({"op": "write", "path": "huge-existing.txt", "text": "new", "expected_sha256": "0" * 64})
        with self.assertRaises(AgentError):
            self.runtime._execute({"op": "delete", "path": "huge-existing.txt"})

    def test_agent_workspace_and_list_outputs_are_capped(self):
        for index in range(505):
            (self.root / ("entry-%03d.txt" % index)).write_text("x", encoding="utf-8")
        self.assertEqual(len(self.runtime.workspace_list(".")["entries"]), 300)
        self.assertEqual(len(self.runtime._execute({"op": "list", "path": "."})), 500)

    def test_events_are_persisted(self):
        job = self.runtime.submit("listar", [{"op": "list", "path": "."}])
        self.wait_status(job["id"], "completed")
        result = self.runtime.events(0, 20)
        self.assertTrue(any(e["job_id"] == job["id"] and e["type"] == "job.created" for e in result["events"]))
        self.assertTrue((self.state / "agent-events.jsonl").exists())


    def test_failed_job_can_resume_from_failed_step(self):
        job = self.runtime.submit("leer después", [{"op": "read", "path": "later.txt"}])
        job = self.wait_status(job["id"], "failed")
        (self.root / "later.txt").write_text("ya existe", encoding="utf-8")
        resumed = self.runtime.resume(job["id"])
        self.assertIn(resumed["status"], ("queued", "running", "completed"))
        final = self.wait_status(job["id"], "completed")
        self.assertEqual(final["results"][-1]["result"]["text"], "ya existe")
        self.assertTrue(any(row["type"] == "job.resumed" for row in final["logs"]))

    def test_exec_cleans_up_background_child_after_parent_exits(self):
        script = (
            "import subprocess,sys; "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); "
            "open('child.pid','w').write(str(p.pid))"
        )
        job = self.runtime.submit("limpiar proceso hijo", [{
            "op": "exec", "argv": [sys.executable, "-c", script], "timeout": 10
        }])
        job = self.approve(job)
        self.assertEqual(job["status"], "completed")
        child_pid = int((self.root / "child.pid").read_text())
        for _ in range(60):
            try:
                os.kill(child_pid, 0)
                stat_path = Path("/proc") / str(child_pid) / "stat"
                if stat_path.exists() and stat_path.read_text().split()[2] == "Z":
                    break
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            self.fail("El proceso hijo de exec siguió activo después de terminar el trabajo")

    def test_concurrent_state_saves_keep_registry_atomic(self):
        errors = []

        def save():
            try:
                self.runtime._save()
            except Exception as exc:
                errors.append(exc)

        workers = [threading.Thread(target=save) for _ in range(24)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=5)
        self.assertFalse(any(worker.is_alive() for worker in workers))
        self.assertEqual(errors, [])
        persisted = json.loads(self.runtime.jobs_file.read_text(encoding="utf-8"))
        self.assertEqual(persisted, self.runtime.jobs)

    def test_running_exec_can_be_cancelled(self):
        job = self.runtime.submit("proceso largo", [{
            "op": "exec", "argv": [sys.executable, "-c", "import time; time.sleep(30)"], "timeout": 60
        }])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        self.wait_status(job["id"], "running")
        self.runtime.cancel(job["id"])
        final = self.wait_status(job["id"], "cancelled")
        self.assertEqual(final["status"], "cancelled")
        self.assertTrue(any(row["type"] == "job.cancelled" for row in final["logs"]))

    def test_queue_stats_and_job_logs_are_available(self):
        job = self.runtime.submit("cola", [{"op": "list", "path": "."}])
        final = self.wait_status(job["id"], "completed")
        stats = self.runtime.queue_stats()
        self.assertEqual(stats["max_workers"], 2)
        self.assertEqual(stats["max_active"], 100)
        self.assertTrue(any(row["type"] == "step.started" for row in final["logs"]))


    def test_kill_switch_does_not_follow_predictable_temp_symlink(self):
        outside = Path(self.tmp.name) / "outside-kill-switch.json"
        outside.write_text("must remain unchanged", encoding="utf-8")
        link = self.state / "KILL_SWITCH.tmp"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        result = self.runtime.engage_kill_switch()
        self.assertTrue(result["persisted"])
        self.assertTrue(link.is_symlink())
        self.assertEqual(outside.read_text(encoding="utf-8"), "must remain unchanged")
        self.assertTrue(self.runtime.kill_switch_file.is_file())
        self.runtime.release_kill_switch()

    def test_kill_switch_cancels_running_process_and_blocks_new_jobs(self):
        job = self.runtime.submit("proceso que se detiene", [{
            "op": "exec", "argv": [sys.executable, "-c", "import time; time.sleep(30)"], "timeout": 60
        }])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        self.wait_status(job["id"], "running")
        result = self.runtime.engage_kill_switch()
        self.assertTrue(result["active"])
        final = self.wait_status(job["id"], "cancelled")
        self.assertEqual(final["status"], "cancelled")
        with self.assertRaises(AgentError):
            self.runtime.submit("bloqueado", [{"op": "list", "path": "."}])
        released = self.runtime.release_kill_switch()
        self.assertFalse(released["active"])
        next_job = self.runtime.submit("después del stop", [{"op": "list", "path": "."}])
        self.assertEqual(self.wait_status(next_job["id"], "completed")["status"], "completed")

    def test_kill_switch_still_terminates_process_when_audit_is_tampered(self):
        job = self.runtime.submit("proceso y auditoría dañada", [{
            "op": "exec", "argv": [sys.executable, "-c", "import time; time.sleep(30)"], "timeout": 60
        }])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        self.wait_status(job["id"], "running")
        audit_path = self.state / "agent-audit.jsonl"
        raw = audit_path.read_text(encoding="utf-8")
        audit_path.write_text(raw.replace("step.started", "tampered.step"), encoding="utf-8")
        result = self.runtime.engage_kill_switch()
        self.assertTrue(result["active"])
        self.assertFalse(result["audit_recorded"])
        self.assertEqual(self.wait_status(job["id"], "cancelled")["status"], "cancelled")
        with self.assertRaises(AuditError):
            self.runtime.release_kill_switch()

    def test_exec_output_limit_fails_without_retaining_unbounded_output(self):
        job = self.runtime.submit("salida excesiva", [{
            "op": "exec", "argv": [sys.executable, "-c", "print('x' * 2100000)"], "timeout": 10
        }])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        final = self.wait_status(job["id"], "failed")
        self.assertIn("límite combinado de salida", final["error"])


    def test_restore_requires_local_approval_and_preserves_current_version(self):
        original = b"previous version"
        current = b"current version"
        backup = self.runtime._store_backup("restore.txt", original, "restore.txt", "overwrite")
        target = self.root / "restore.txt"
        target.write_bytes(current)
        expected = hashlib.sha256(current).hexdigest()
        step = {"op": "restore", "path": "restore.txt", "backup_id": backup.name,
                "expected_sha256": expected}
        self.runtime._validate_step(step)
        job = self.runtime.submit("restaurar versión", [step])
        job = self.wait_status(job["id"], "approval_required")
        self.assertEqual(target.read_bytes(), current)
        pending = self.runtime.pending_approval(job["id"])
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        final = self.wait_status(job["id"], "completed")
        self.assertEqual(target.read_bytes(), original)
        result = final["results"][0]["result"]
        self.assertEqual(result["restored_backup_id"], backup.name)
        self.assertTrue(result["previous_file_backed_up"])
        history = self.runtime.workspace_backup_history("restore.txt")
        self.assertTrue(any(row["sha256"] == hashlib.sha256(current).hexdigest()
                            and row["integrity"] == "ok" for row in history["versions"]))

    def test_restore_rejects_stale_expected_hash_and_does_not_overwrite(self):
        backup = self.runtime._store_backup("stale.txt", b"old", "stale.txt", "overwrite")
        target = self.root / "stale.txt"
        target.write_bytes(b"new")
        job = self.runtime.submit("restauración obsoleta", [{
            "op": "restore", "path": "stale.txt", "backup_id": backup.name,
            "expected_sha256": hashlib.sha256(b"not-current").hexdigest()
        }])
        job = self.wait_status(job["id"], "approval_required")
        pending = self.runtime.pending_approval(job["id"])
        self.runtime.approve(job["id"], pending["index"], pending["fingerprint"])
        failed = self.wait_status(job["id"], "failed")
        self.assertIn("cambió", failed["error"])
        self.assertEqual(target.read_bytes(), b"new")

    def test_restore_recreates_deleted_file_only_with_empty_expected_hash(self):
        backup = self.runtime._store_backup("deleted.txt", b"recovered", "deleted.txt", "delete")
        job = self.runtime.submit("recuperar archivo eliminado", [{
            "op": "restore", "path": "deleted.txt", "backup_id": backup.name,
            "expected_sha256": ""
        }])
        final = self.approve(job)
        self.assertEqual((self.root / "deleted.txt").read_bytes(), b"recovered")
        self.assertEqual(final["status"], "completed")

    def test_restore_rejects_invalid_backup_id_and_hash(self):
        for step in (
            {"op": "restore", "path": "file.txt", "backup_id": "../secret"},
            {"op": "restore", "path": "file.txt", "backup_id": "100-0123456789abcdef-x", "expected_sha256": "bad"}
        ):
            with self.subTest(step=step):
                with self.assertRaises(AgentError):
                    self.runtime._validate_step(step)


if __name__ == "__main__":
    unittest.main()
