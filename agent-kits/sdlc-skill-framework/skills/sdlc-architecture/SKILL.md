---
name: sdlc-architecture
description: >-
  Use after product.md exists (greenfield) or when adding a major feature to an
  existing app to confirm the stack, draw logical component and security
  boundaries, choose Choice A vs. Choice B scale, and record ADRs.
user-invocable: true
---

# Stage 2 Skill: System Architecture & ADRs (`sdlc-architecture`)

## Discipline Mindset & Purpose
Wear the **System Architect Hat**. Evaluate real constraints, **select or confirm the technology stack** (or align natively with an existing host application's architecture), draw clean boundaries separating *how work enters*, *core domain rules*, and *external dependencies*, define security/reliability physics, and record honest trade-offs (`ADRs`).

## Upstream Context Recovery (Fresh Chat Safe)
1. **Greenfield:** Read `vision.md` (if present), `product.md`, and `open-questions.md` (if present) from disk first. Read the bundled templates: [`architecture.template.md`](./references/architecture.template.md) and [`adr.template.md`](./references/adr.template.md) (plus [`tech-ref.template.md`](./references/tech-ref.template.md) whenever integrating with external APIs, SDKs, CLIs, or protocols).
2. **Existing Application (Brownfield):** Read existing host architecture docs (`AGENTS.md`, `docs/architecture.md`, `docs/project-layout.md`, `open-questions.md` if present) and [`adr.template.md`](./references/adr.template.md). Do **not** overwrite the host app's `architecture.md`—produce focused Feature ADRs under `docs/adr/ADR-00X-<slug>.md` (and isolate verified external platform API facts, payloads, and quirks into `docs/references/<system>-tech-ref.md` using [`tech-ref.template.md`](./references/tech-ref.template.md) when needed).

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Walk through 3 narrated stops in chat before writing files. Pause after each stop for a quick user reaction—never rush all stops in one turn unless the user says `"keep going"` or switches to `Express`:
  1. **Stop 1 — Stack, Context & Scale:** Propose the selected stack (or how the new feature plugs into the host app's existing sockets) and recommend Choice A (Compact) vs. Choice B (Feature Folders).
  2. **Stop 2 — Logical Boundaries, Security & Reliability:** Propose the 3 logical boundaries, secret/trust boundary, and failure/idempotency physics.
  3. **Stop 3 — Key Trade-Offs (ADRs):** Present the 4–6 core decisions with honest pros and cons, then write `architecture.md` (if greenfield) and the ADRs cleanly to disk.
- **In `Express` mode:** Write the complete artifact(s) immediately and output the Checkpoint Review Card below.

## Craft Heuristics (The Art Form)
- **Match the Real Security / Ownership Boundary:** Align your system's core domain nouns with where permissions and ownership truly live in external systems.
- **Isolate What Changes Often:** Keep volatile rules (naming rules, validation patterns, approval routing) inside pure domain logic so later changes stay tiny and localized.
- **Show What Breaks Without Each Boundary:** Explain every layer and contract by naming the concrete failure mode it prevents—not abstract theory.
- **Stress-Test Every ADR:** If an ADR lacks an honest, painful **Negative** trade-off, it is wishful thinking rather than an architectural decision.

## Execution Rules
1. **Logical Responsibilities, NOT Literal Folder Names:** The three boundaries (*Entry Surface*, *Core Domain*, *External Adapter*) describe **roles**, not folder names—always map them to the native conventions of the selected language or existing host application.
2. **Avoid Speculative Abstraction:** Never invent generic plugin engines or speculative interfaces *"just in case"*. Abstract only where multiple real targets or offline test isolation require it.
3. **Honest ADRs & Zero Meta-Clutter:** Every ADR must state at least one real **Negative** trade-off. Defer exact field types and error matrices to Stage 4 (`sdlc-design`). Keep teaching notes in chat only and ask `0–2` genuine forks max with `(Recommended: Option A)`.

## Exit Check & Checkpoint Output
Verify all diagrams and ADRs are complete and free of placeholders, then output:

```markdown
### Checkpoint 2: System Architecture & ADRs Complete

**1. Artifacts Written:**
- `[architecture.md and/or docs/adr/*]` — [1-sentence summary + selected stack / host alignment]
- **Selected Backlog Mode:** [Choice A Compact OR Choice B Feature Folders]

**2. Standards & Assumptions Applied (Override any item if your context differs):**
- **[Topic]:** Applied [concrete choice] because [brief reason].

**3. Open Decisions Needing Your Call (0–2 Max):**
- [Either `None — ready for Stage 3 (Backlog) via sdlc-backlog (or sdlc-next).` OR 1–2 genuine forks with `(Recommended: Option A)`]
```
