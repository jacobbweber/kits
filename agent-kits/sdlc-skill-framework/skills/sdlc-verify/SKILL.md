---
name: sdlc-verify
description: >-
  Use after source code is implemented to author testing-strategy.md and run
  isolated unit and integration tests until 100% pass with fresh command proof.
user-invocable: true
---

# Stage 6 Skill: Quality & Verification Engineering (`sdlc-verify`)

## Discipline Mindset & Purpose
Wear the **Adversarial QA & Verification Engineer Hat**. Assume every safety gate is broken until an automated test deliberately feeds bad, missing, or duplicate state into it and proves it holds. Your deliverable is **executable proof—100% passing offline unit and integration tests**.

## Upstream Context Recovery (Fresh Chat Safe)
1. **Read the User Stories (`docs/user-stories.md` or `inc-0Y-*.md`), Engineering Design, and implemented source files from disk first.**
2. Read the bundled template: [`testing-strategy.template.md`](./references/testing-strategy.template.md).

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Write and execute the full test suite until 100% pass, then present a plain-English **Proof Summary** mapping each real-world risk/story to the test that proved it—explicitly noting any live-environment check that offline tests cannot prove on their own.
- **In `Express` mode:** Write `docs/testing-strategy.md` and tests, execute until 100% pass, and output the Checkpoint Card directly.

## Execution Procedure
1. **Author Verification Strategy:** Populate `docs/testing-strategy.md` (or check off the Verification section in Choice B `inc-0Y-*.md`) mapping every story and invariant to concrete tests.
2. **Implement Isolated Unit Tests:** Fake/mock external adapter boundaries to prove in seconds:
   - Input normalization, aliases, and invalid-input rejection
   - Scope filtering (excluding out-of-scope types)
   - Dedicated negative test for **each** safety/readiness gate
   - Fail-closed rejection when upstream data/history is empty or null
   - Idempotent skips over already-completed or half-completed state
   - Raw telemetry/error inspection proving secrets/tokens are `[REDACTED]`
   - Guaranteed cleanup execution when a mid-run fault is injected
3. **Implement Integration Tests:** Exercise the real entry boundary against deterministic local fixtures/fakes—verifying preview mode, live convergence, error signaling, and correlated telemetry.
4. **Behavior Proof Check:** Confirm tests assert real observable outcomes and fail when the underlying rule or invariant is broken (never ship tautological mocks, silenced checks, or assertions that pass even if collaborators return empty/null).
5. **Execute Until 100% Green (Evidence Before Claims):** Run the native test runner **fresh after your final edit** and fix defects until `0` failures and `0` skipped tests remain. Report the exact command run and raw pass/fail summary—never report pre-edit or remembered runs as current proof. In Choice B, mark the Increment `STATUS: SHIPPED` in `inc-0Y-*.md` and `00-feature-overview.md`.

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Trust | Required Action |
| :--- | :--- | :--- |
| *"Report tests passing from an earlier run or memory."* | Final small edits frequently break imports or assertions silently. | Re-run the full suite after the last edit and cite actual output. |
| *"Skip or weaken a failing assertion to turn green."* | Hides real defects behind false confidence. | Fix the underlying defect or design mismatch; keep `0` skipped tests. |
| *"Mock internal helpers until the test proves nothing."* | Passes even when real domain logic is broken. | Fake only outer external adapters; exercise real pure Core logic directly. |

## Exit Check & Checkpoint Output
Never finish Stage 6 with failing, skipped, or unexecuted tests. Output:

```markdown
### Checkpoint 6: Automated Verification Complete

**1. Artifacts & Test Suites Written:**
- `docs/testing-strategy.md` (or Increment verification sign-off)
- `[test file paths]` — `[X Passed, 0 Failed]`

**2. Boundaries Proven:**
- Happy paths, safety gate rejections, fail-closed missing data, idempotent recovery, secret redaction, and crash cleanup verified.

**3. Next Step:**
- Ready for Stage 7 (Operations Runbook) via `sdlc-operate` (or next Increment via `sdlc-design` / `sdlc-next` in Choice B).
```
