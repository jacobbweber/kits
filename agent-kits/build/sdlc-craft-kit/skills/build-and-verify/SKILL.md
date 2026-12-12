---
name: build-and-verify
description: >-
  Use when implementing a hardened slice, writing and running behavior-proof
  tests, auditing diffs with fresh eyes, debugging a defect repro-first, or
  authoring a 2:00 AM operations runbook.
user-invocable: true
---

# Build & Verify (`build-and-verify`)

## Outcome Owned
Ship working, verified code and Day-2 reliability through **four on-demand engineering modes**: build the slice, prove real behavior with fresh test evidence + fresh-eyes review, debug repro-first, or write a 2:00 AM runbook.

## Context Recovery
1. Read `AGENTS.md`, relevant `docs/adr/*`, and the locked slice design (`docs/slices/slice-0Y-*.md` or `docs/design-*.md`).
2. Load [`testing-strategy.template.md`](./references/testing-strategy.template.md) when writing a test plan, or [`operations-runbook.template.md`](./references/operations-runbook.template.md) when preparing Day-2 operations.

## Four On-Demand Modes

### Mode 1: Build Slice
- Implement strictly to the locked `Data Model`, pure `Core / Policy`, thin `Adapter`, and `Coordinator` contracts—never invent unapproved scope or call external I/O directly from `Core / Policy`.
- **Optional Red-First TDD:** Whenever a fast test seam exists, write the failing test first and watch it fail before implementing production logic.
- Enforce strict typing, fail-closed missing-data checks, recursive secret redaction before logging, and deterministic cleanup on errors.
- Run native build/syntax checks fresh after the final edit and report the exact command and result. Update slice status to `Built`.

### Mode 2: Prove Behavior (Tests + Anti-Cheat + Fresh-Eyes Review)
1. **Isolated Behavior Tests:** Fake only outer `Adapter` edges; exercise real `Core / Policy` and `Coordinator` logic across happy paths, every safety rejection, fail-closed null/empty inputs, idempotent retries, secret `[REDACTED]` checks, and crash cleanup.
2. **Behavior Proof Check:** Ask: *would this test still pass if the core function returned empty, null, or default?* If yes—or if it only checks `toBeDefined`, `not.toThrow`, or `wasCalled`—rewrite it to assert a concrete observable output. Keep `0` skipped tests and `0` silenced checks (`@ts-ignore` / suppressed lints).
3. **Evidence Before Claims:** Re-run the full test command **fresh after the final edit** and report exact command + pass/fail/skip counts.
4. **Blinded Fresh-Eyes Sanity Check:** Before marking `Verified`, strip author reasoning and claims—pass **ONLY** `locked slice design + git diff + test output` to a fresh context (or isolated audit pass) looking for flaws, unstated assumptions, and contract violations. Report **Contract/Spec Gaps** strictly separate from **Code Quality/Security Findings**, then mark the slice `Verified` with the recorded proof.
5. **Safe Working-Tree Rule:** Never run destructive git cleanup (`git clean`, `git reset --hard`, or deleting untracked files) without explicit user confirmation.

### Mode 3: Debug / Day-2 Surgical Change
- **Repro First:** Never patch from a guess. Write a failing test or runnable command reproducing the defect first, isolate root cause, fix, and verify the suite returns to 100% pass.
- **2-Failed-Fixes Stop Rule:** If `2` fixes sharing the same assumption fail, STOP patching—write down the hidden assumption, question the premise (or check for an architectural boundary issue), and align with the user before attempting fix #3.
- **Ripple Only Where Invalidated:** If a change alters product scope, macro constraints, or slice contracts, update only the highest impacted artifact and everything below it (mark superseded ADRs `Superseded by ADR-00Y`—never delete them).

### Mode 4: Operate (2:00 AM Runbook — On Demand)
- Author `docs/operations-runbook.md` ([`operations-runbook.template.md`](./references/operations-runbook.template.md)) and update root `README.md` strictly for a responder at 2:00 AM who has never read the source code (setup prerequisites, preview-before-live SOP, observability queries, safe-retry recovery table).
- Verify every markdown link in `README.md` and `docs/` resolves to an existing file on disk before finishing.

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Trust | Required Action |
| :--- | :--- | :--- |
| *"Report tests passing from memory or an earlier run."* | Final small edits frequently break imports or assertions silently. | Re-run tests fresh after the last edit and report exact output. |
| *"Skip or weaken a failing assertion to turn green."* | Masks real bugs behind false confidence. | Fix the code or design mismatch; keep `0` skipped tests. |
| *"Patch a bug immediately from a grep guess."* | Fixes symptoms while leaving the real root cause intact. | Capture a failing reproduction first, then fix and re-run. |
| *"Update code and leave docs or ADRs out of date."* | Future sessions trust stale specs and reintroduce bugs. | Ripple surgical doc updates or mark superseded ADRs immediately. |
