---
name: harden-slice
description: >-
  Use when a tiny vertical slice is chosen and before writing code to lock its
  Data Model, pure Core / Policy, Adapter seams, Coordinator sequence,
  idempotency, error handling, and secret-scrubbed telemetry.
user-invocable: true
---

# Harden Slice (`harden-slice`)

## Outcome Owned
Remove implementation guesswork for **one tiny slice** by locking exact contracts across **Data Model**, **Core / Policy**, **Adapter**, and **Coordinator**—plus crash recovery and failure handling—before writing source files.

## Context Recovery
1. Read `product.md` (if present), `open-questions.md` (if present), existing host docs / `docs/adr/*`, `docs/references/*`, and the single target slice file (`docs/slices/slice-0Y-*.md` or `docs/features/*/slice-0Y-*.md`).
2. **Verify Installed Versions First:** Inspect `*.csproj`, `package.json`, `pyproject.toml`, or actual installed CLI/SDK versions before designing `Adapter` calls—never design against remembered or deprecated APIs.
3. Inspect existing nearby source files so new paths and types match native conventions.
4. Read [`design.template.md`](./references/design.template.md).

## Hardening Protocol (Strictly Scoped to One Slice)
1. **Oversized-Slice Guard:** If designing this slice requires more than `5–6` new source files or touches multiple unrelated flows, pause and recommend splitting via `slice-work` rather than cramming everything into one design.
2. **Map the 4 Fixed Roles for This Slice:**
   - **Data Model:** Exact inputs, outputs, defaults, coercion/normalization rules, and computed-vs-stored calls (never persist derived URLs or config values that drift).
   - **Core / Policy:** Pure validation rules, noise filters (harmless input ignored vs. real blockers), and state decisions with **zero direct I/O**.
   - **Adapter:** Thin external/DB/API boundaries isolating side effects so pure rules can be verified offline with deterministic fakes.
   - **Coordinator:** Exact execution order across `Adapter` reads -> `Core / Policy` checks -> `Adapter` writes.
3. **Trace One Packet + Mid-Flight Crash + Test Seam:**
   - Trace one real request/run end-to-end across all 4 roles to catch missing fields or casing mismatches before coding.
   - Ask: *"What happens if this crashes halfway through and retries 60 seconds later?"* Lock the pre-write state check (`Idempotency Matrix`), fail-closed rules on missing upstream data, deterministic cleanup on error, error taxonomy, and secret-scrubbed telemetry.
   - Lock the **Primary Test Seam** (the outer `Adapter` boundary faked offline) and name the **Top 2–3 Watch-Out Failure Modes** that verification must prove.
4. **Fluid Pacing:** Walk through the 4 roles briefly in chat (proposing concrete defaults and showing what breaks without each guard) unless the user says `"keep going"` or `"express"`. Populate `## Tactical Design` inside the target slice file (and update slice status to `Designed`), or write `docs/design-<slug>.md` for standalone work.

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Later | Required Action |
| :--- | :--- | :--- |
| *"Leave DTO fields or error codes vague until coding."* | Forces coding and tests to guess differently and drift apart. | Lock exact field names, defaults, and failure outcomes now. |
| *"Skip crash/retry rules for v1."* | Duplicate runs or mid-run failures corrupt external state silently. | Define the pre-mutation state check for every write operation. |
| *"Call external APIs directly inside validation rules."* | Makes pure domain logic impossible to test offline without live credentials. | Keep `Core / Policy` pure; route external calls through `Coordinator` + `Adapter`. |

## Exit Check
Confirm two developers could implement compatible code and tests from this slice design alone without guessing fields, error behavior, or adapter seams; flag `0–2` forks max (`(Recommended)`) and hand off to `build-and-verify`.
