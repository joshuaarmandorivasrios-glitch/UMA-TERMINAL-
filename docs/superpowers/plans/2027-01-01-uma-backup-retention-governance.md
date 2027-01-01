# UMA Backup Lifecycle Governance — Implementation Plan

> **For agentic workers:** Execute this plan task-by-task with test-first verification. Every task must preserve the local-only approval boundary and must not perform destructive cleanup.

**Goal:** Make UMA's Workspace backup history safe to inspect across supported platforms and provide a deterministic, project-scoped retention preview without deleting any backup.

**Architecture:** Keep backup metadata and policy evaluation in `BackupHistory`. Expose the preview as read-only operations through Agent Runtime, authenticated Agent Bridge, same-origin Console API and MCP. Operations Studio displays the preview but cannot approve or delete. Actual pruning remains disabled until a separately approved design and local approval workflow exist.

**Tech Stack:** Python standard library, unittest, existing Agent Bridge/Console/MCP, React + TypeScript/Vite, GitHub Actions.

**Spec:** This document is the approved scope for the integrated backup-governance block.

## Global Constraints

- UMA remains an independent local runtime; no cloud service is required for backup operations.
- Preserve project fingerprint isolation and SHA-256 verification.
- Reject unsafe paths, symlinks, non-regular files and malformed index entries.
- Retention preview is read-only. No file or index entry is deleted, moved, renamed or pruned.
- Keep at least the newest N versions per project-relative path, regardless of age or integrity.
- Only associated, verified blobs older than the configured age threshold may appear as preview candidates.
- Legacy/unassociated, missing, non-regular, corrupt and unsafe blobs are excluded from candidates.
- Defaults: preserve 5 newest versions per path; preview only versions older than 30 days.
- Bound input ranges and candidate output. Never expose absolute host paths or raw blob contents.
- Require Agent Bridge authentication and same-origin project fingerprint validation for console access.
- Do not merge, rebase or cherry-pick `main` into the feature branch as part of this block.

## Review Focus

- Concurrent UMA processes recording history must not lose index updates.
- Platforms without `os.fchmod` must not crash while acquiring a process lock.
- A symlink or non-regular lock file must fail closed.
- Latest versions must remain protected even when old or corrupt.
- Corrupt/missing/legacy/unassociated backups must never be offered as retention candidates.
- Project A must never preview Project B's backup candidates.
- Invalid limits, age values and malformed requests must fail closed.
- Read-only UI/MCP/API routes must not gain approval or deletion capabilities.

---

### Task 1: Cross-platform process lock hardening

**Files:**
- Modify: `uma_backup_history.py`
- Test: `test_uma_backup_history.py`

**Interfaces:**
- Preserve `BackupHistory._process_lock()`.
- POSIX uses `fcntl.flock`; Windows uses `msvcrt.locking`.
- Apply descriptor permission changes only when `os.fchmod` is callable; do not call a missing platform API.

- [x] Add a test that acquires the process lock when `os.fchmod` is unavailable.
- [x] Verify the test fails against the current implementation.
- [x] Implement the guarded permission adjustment without weakening POSIX mode 0600.
- [x] Run the complete backup-history test module (Python 3.9/3.11/3.14 CI).

### Task 2: Deterministic retention preview

**Files:**
- Modify: `uma_backup_history.py`
- Test: `test_uma_backup_history.py`

**Interface:**
`BackupHistory.retention_preview(keep_latest_per_path=5, older_than_days=30, now=None) -> dict`

The result contains policy settings, dry-run/deletion flags, candidate and protected counts, candidate byte totals, bounded candidate metadata, and exclusion counts. It returns no blob bytes and does not mutate the index or storage.

- [x] Add tests for newest-N preservation, age threshold, SHA verification, legacy exclusion, missing/corrupt exclusion, project isolation, bounded output and invalid inputs.
- [x] Verify new tests fail before implementation.
- [x] Implement the preview using one locked index snapshot and SHA-256 checks.
- [x] Run the complete Python test suite (Agent Bridge matrix Python 3.9/3.11/3.14).

### Task 3: Local API and MCP read-only exposure

**Files:**
- Modify: `agent_runtime.py`
- Modify: `agent_bridge.py`
- Modify: `uma_console.py`
- Modify: `uma_mcp.py`
- Tests: `test_agent_runtime.py`, `test_agent_bridge.py`, `test_uma_console.py`, `test_uma_mcp.py`

**Interfaces:**
- Agent Runtime: `workspace_retention_preview(keep_latest_per_path=5, older_than_days=30)`.
- Agent Bridge: `GET /v1/workspace/retention/preview`.
- Console: `GET /api/workspace/retention/preview?project_id=...`.
- MCP: `uma_workspace_retention_preview` (read-only).

- [x] Add authenticated/bounded route tests and project fingerprint mismatch tests.
- [x] Add MCP schema and validation tests.
- [x] Implement the route chain without adding any POST/delete/approval endpoint.
- [x] Run all Python tests.

### Task 4: Operations Studio retention view

**Files:**
- Modify: `apps/web/src/App.tsx`
- Modify: `apps/web/src/styles.css`
- Tests/build: existing Operations Studio workflow.

- [x] Add a read-only preview action with explicit policy controls and summary.
- [x] Show protected versions, candidate count/bytes and excluded corrupt/missing/legacy counts.
- [x] Show a persistent notice that no cleanup is executed and no delete control exists.
- [x] Ensure project changes clear stale preview state.
- [x] Run TypeScript/Vite checks (Operations Studio Checks #355).

### Task 5: Documentation, review and CI

**Files:**
- Modify: `docs/ROADMAP_10_BLOQUES.md`
- Modify: `docs/UMA_ADVANCED_TERMINAL_BLOCK.md`
- Modify: `KNOWN_LIMITATIONS.md`
- Modify: this plan with final evidence.

- [x] Document exact retention semantics and explicitly state that deletion is disabled.
- [x] Correct stale CI references using verified Agent Bridge #612 and Operations Studio #355.
- [x] Build Android Debug APK #127 and upload artifact (21,689,196 bytes); Agent Bridge #612 and Operations Studio #355 passed.
- [ ] Finish emulator PTY smoke test for run #127 (still in progress at last verification).
- [x] Review the branch divergence and keep `main` untouched; no merge/rebase/cherry-pick.
- [ ] Report the verified cumulative progress score and graph after Android build/smoke status is known. Physical Samsung validation remains separate until the user installs and tests the APK.
