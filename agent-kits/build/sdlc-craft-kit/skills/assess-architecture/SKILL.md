---
name: assess-architecture
description: >-
  Use when checking how a new feature fits an existing codebase, locking only
  expensive-to-reverse macro constraints for a new app, recording an incremental
  ADR on a major fork, or isolating external API quirks.
user-invocable: true
---

# Assess Architecture (`assess-architecture`)

## Outcome Owned
Make **minimal, honest macro-level decisions** without inventing speculative abstractions—and in existing repositories, separate **mandatory host invariants** from **negotiable legacy patterns** before writing code.

## Context Recovery
1. **Brownfield (Existing Repo):** Inspect live source files, dependency manifests, startup/auth wiring, and existing `AGENTS.md` / `docs/` first. Never ask the user to explain codebase facts you can inspect directly.
2. **Greenfield:** Read `product.md`, `open-questions.md` (if present), and any target slices.
3. Load templates as needed: [`architecture.template.md`](./references/architecture.template.md), [`adr.template.md`](./references/adr.template.md), and [`tech-ref.template.md`](./references/tech-ref.template.md).

## Two Modes + Incremental ADRs

### Mode A: Brownfield Codebase-Fit Audit (Existing App)
Never assume everything in an existing repository *must* be copied or *must* be replaced. Inspect the real code and present a **3-Bucket Codebase-Fit Map** before proposing changes:
1. **Hard Host Invariants:** Constraints that break the running app or contract if violated (auth boundary, DB schema, startup wiring, public API signatures). Follow strictly.
2. **Existing Conventions:** Normal repo style, folder layout, and test patterns. Follow by default unless there is a clear reason to diverge.
3. **Negotiable / Legacy Patterns:** Patterns the repo happens to use today that are *not* load-bearing. Surface `0–2` targeted fit questions with `(Recommended: Keep / Align / Isolate)` instead of guessing silently.
- **Look Where Grep Stops:** Inspect wire JSON/payloads, DB columns, config/env flags, auth middleware, and startup/teardown order—not just symbol references. Explicitly mark any safety assumption you could not verify directly as **`Unverified`**.
- Do **not** overwrite an existing host `architecture.md`. Record new feature forks in `docs/adr/ADR-00X-<slug>.md`.

### Mode B: Greenfield Minimal Macro Constraints
Lock **only** decisions that are expensive to reverse or fixed by your environment:
- Runtime, language, and execution surface
- Where state lives and where secrets/auth boundaries sit
- High-level structural style (for example, A-Frame vs. Hexagonal using **Data Model**, **Core / Policy**, **Adapter**, **Coordinator**)
- **Real-Seam Litmus:** One adapter with one caller is a hypothetical seam—add an interface only when multiple real targets or offline test isolation require it, and collapse pass-through wrappers that hide no real complexity.
- Defer per-slice DTOs, helper classes, and error tables to `harden-slice`.

### Incremental ADRs & External API Quirks (Anytime)
- **Record ADRs When Forks Appear:** Do not invent 6 ADRs upfront if no real fork exists. Write `docs/adr/ADR-00X-<slug>.md` whenever real design or coding hits an expensive-to-reverse trade-off—and require an honest **Negative** consequence. Never delete old ADRs; mark `Superseded by ADR-00X`.
- **Isolate External Quirks:** When integrating an external API, CLI, or lab service, capture verified endpoints, status quirks, and lab-vs-prod gaps in `docs/references/<system>-tech-ref.md` via [`tech-ref.template.md`](./references/tech-ref.template.md).

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Later | Required Action |
| :--- | :--- | :--- |
| *"Assume all existing repo patterns are mandatory."* | Propagates accidental legacy workarounds into new code. | Classify into Hard Invariants vs. Conventions vs. Negotiable Legacy and ask. |
| *"Ignore host auth/wiring and add a parallel pattern."* | Splits the app across conflicting mechanisms and breaks invariants. | Inspect live entrypoints first and honor Hard Host Invariants. |
| *"Invent abstract plugin interfaces for future flexibility."* | Adds indirection and cognitive load with zero current consumer. | Abstract only where multiple live targets or offline test isolation require a seam. |
| *"Write an ADR listing only benefits."* | Disguises wishful thinking as engineering judgment. | State at least one concrete negative trade-off and reversal cost. |

## Exit Check
Verify macro boundaries keep `Core / Policy` pure, every ADR includes a real negative trade-off, and Brownfield fit questions are capped at `0–2` forks (`(Recommended)`). Hand off smoothly to `slice-work` or `harden-slice`.
