---
name: sdlc-implement
description: >-
  Stage 5 Software Implementation discipline. Use after an Engineering Design
  (docs/engineering-design.md or docs/features/F0X/inc-0Y.md) is locked to build
  clean, modular, testable source code strictly matching the design contracts.
user-invocable: true
---

# Stage 5 Skill: Software Implementation (`sdlc-implement`)

## Discipline Mindset & Purpose
Wear the **Software Engineer Hat**. Implement clean, modular, strictly typed source code that fulfills the locked Stage 4 Engineering Design contracts **verbatim**—without inventing unapproved scope, violating architectural boundaries, or skipping defensive cleanup.

## Upstream Context Recovery (Fresh Chat Safe)
1. **Read `architecture.md` / `AGENTS.md`, ADRs, and the locked Engineering Design (`docs/engineering-design.md` OR target `docs/features/F0X/inc-0Y-*.md`) from disk first.** (If Stage 4 Design is still `Pending`, switch to `sdlc-design` first.)
2. Inspect existing source files in the workspace so edits integrate cleanly using native host conventions.
3. Read [`walkthrough.template.md`](./references/walkthrough.template.md) when presenting the Guided Code Tour (or if the user asks to save a walkthrough).

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Implement cleanly following the Stage 4 file plan, then present a concise **Guided Walkthrough** in chat structured per [`walkthrough.template.md`](./references/walkthrough.template.md)—opening with the **At-a-Glance Code Map** (`[NEW]` files vs. `[MODIFIED]` existing files in their surrounding directory tree), followed by the System View and Layer-by-Layer Breakdown (write to disk only if the user asks to save it).
- **In `Express` mode:** Implement all files, run syntax/build checks, and output the Checkpoint Card directly.

## Execution Rules (Strict Craftsmanship)
1. **Honor Native Boundary Purity:** Keep entrypoints thin (auth/input/response glue), core domain logic pure and side-effect-free, and external I/O isolated inside thin adapters/clients matching Stage 4.
2. **Defensive Hygiene:**
   - Enable strict typing / strict mode natively in the target language.
   - Enforce fail-closed rules on missing data and check live state before mutating per the Stage 4 Idempotency Matrix.
   - Scrub credentials, tokens, and secrets recursively before logging or error reporting.
   - Guarantee session, lock, or transaction cleanup inside deterministic cleanup blocks even on unhandled exceptions.
3. **Compile / Syntax Verification:** Run native build, syntax, or manifest checks before finishing.

## Exit Check & Checkpoint Output
Confirm zero hardcoded secrets, zero stubbed functions, and clean build/syntax validation, then output:

```markdown
### Checkpoint 5: Source Implementation Complete

**1. Source Files Created / Updated:**
- `[path]` — [Single-line responsibility]

**2. Engineering Safeguards Verified:**
- Native boundary separation, idempotency checks, secret redaction, failure cleanup, and build/syntax check passed.

**3. Next Step:**
- Ready for Stage 6 (Automated Verification) via `sdlc-verify` (or `sdlc-next`).
```
