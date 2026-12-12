---
name: sdlc-implement
description: >-
  Use after a Stage 4 Engineering Design is locked to build modular, typed
  source code matching the design contracts and verify the build compiles.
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
3. **Compile / Syntax Verification (Evidence Required):** Run native build, syntax, or manifest checks after your final edit and report the exact command and output—never claim a build passed from memory.

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Later | Required Action |
| :--- | :--- | :--- |
| *"Leave a `TODO` stub or skip cleanup for Stage 6."* | Stubs leak into production or hide missing edge paths. | Implement full error handling and deterministic cleanup now. |
| *"Call an external client directly from Core rules."* | Makes core logic untestable offline and couples business rules to I/O. | Keep Core pure; route I/O through Coordinator and Adapter boundaries. |
| *"Skip the build check because the edit looks tiny."* | Syntax errors or missing imports break Stage 6 before tests even run. | Run the native build/syntax command fresh after editing. |

## Exit Check & Checkpoint Output
Confirm zero hardcoded secrets, zero stubbed functions, and fresh build/syntax validation (in Choice B update the increment status to `Implemented`), then output:

```markdown
### Checkpoint 5: Source Implementation Complete

**1. Source Files Created / Updated:**
- `[path]` — [Single-line responsibility]

**2. Engineering Safeguards Verified:**
- Native boundary separation, idempotency checks, secret redaction, failure cleanup, and build/syntax check passed.

**3. Next Step:**
- Ready for Stage 6 (Automated Verification) via `sdlc-verify` (or `sdlc-next`).
```
