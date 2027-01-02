# Host Tool Inventory and Profile Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade UMA's local tool inventory into a bounded, privacy-safe runtime audit that reports versions, tool categories, development-profile readiness, and host limitations without installing or changing anything.

**Architecture:** Keep discovery in `uma_tool_inventory.py`; reuse the static `uma_devtools.TOOLS` and `PROFILES` catalog and run version probes with argument arrays, no shell, short timeouts, and sanitized output. Expose the same bounded data through the existing loopback-only `/api/tools` route and render it in the existing Tools panel. No Agent Bridge, remote service, package mutation, or privileged operation is introduced.

**Tech Stack:** Python standard library, existing UMA console API, React/TypeScript/Vite, GitHub Actions.

**Spec:** Existing `docs/PACKAGE_MANAGERS.md`, `docs/DEVTOOLS_PROFILES.md`, and `uma_tool_inventory.py`.

## File map

- `uma_tool_inventory.py`: safe host inventory, short version probes, platform/runtime metadata, profile readiness, path redaction.
- `test_uma_tool_inventory.py`: unit tests for profile state, timeout handling, privacy, and Windows path basenames.
- `test_uma_console.py`: API contract and no-host-path regression coverage.
- `apps/web/src/App.tsx`: richer tool/profile view with explicit host/runtime and read-only status.
- `apps/web/src/styles.css`: responsive compact profile cards and tool status details.
- `docs/DEVTOOLS_PROFILES.md`, `docs/PACKAGE_MANAGERS.md`, `docs/LOCAL_CONSOLE_API_V1.md`, `docs/ROADMAP_10_BLOQUES.md`, `KNOWN_LIMITATIONS.md`: exact API, safety boundaries, and limitations.
- `docs/UMA_PROGRESS_SCORE.md`: update only after CI verification.

## Tasks

- [x] Add failing tests for version reporting, profile readiness, bounded/sanitized output, and Windows path handling.
- [x] Confirm the new tests fail for the intended missing behavior.
- [x] Implement the inventory projection without leaking paths or enabling mutations.
- [x] Add loopback API assertions and preserve the existing endpoint contract.
- [x] Upgrade the Tools panel to show versions, categories, profiles, missing required/optional tools, and host capability warnings.
- [x] Run Agent Bridge/Python matrix and Operations Studio checks; Android build and upload completed. The new APK emulator smoke step remains in progress.
- [x] Update docs and cumulative score using verified CI evidence. only with verified evidence.
- [x] Keep `main` untouched and report physical Samsung validation separately.

## Safety invariants

- The browser receives no absolute executable paths, environment variables, usernames, secrets, or arbitrary command output.
- Version probes use known catalog executables, fixed arguments, no shell, and a hard timeout.
- Missing/unreadable versions do not imply a tool is absent when the executable exists.
- The endpoint is read-only; it never invokes package manager install/remove/update/upgrade.
- No package installation, update, deletion, privilege elevation, external project, merge, rebase, or deployment is performed.
