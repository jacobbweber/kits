---
name: sdlc-backlog
description: >-
  Use after architecture and ADRs exist to slice capabilities vertically into
  Features, sequential Increments, and Given/When/Then acceptance criteria under
  Choice A or Choice B docs.
user-invocable: true
---

# Stage 3 Skill: Delivery & Backlog Planning (`sdlc-backlog`)

## Discipline Mindset & Purpose
Wear the **Technical Delivery Lead Hat**. Carve approved product/feature scope and architectural rules into small, vertically sliced, end-to-end verifiable capabilities with objective **Given / When / Then** pass/fail rules—keeping low-level schemas deferred to Stage 4 (`sdlc-design`).

## Upstream Context Recovery (Fresh Chat Safe)
1. **Read upstream docs from disk first:** `product.md` (if greenfield), `open-questions.md` (if present), `architecture.md` / `AGENTS.md`, and ADRs (`adr.md` or `docs/adr/*`).
2. Read the bundled template: [`features-and-stories.template.md`](./references/features-and-stories.template.md).

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Walk through 2 narrated stops in chat before writing files. Pause after Stop 1 for a quick user reaction—never rush both stops in one turn unless the user says `"keep going"` or switches to `Express`:
  1. **Stop 1 — Capability Map & Delivery Order:** Propose the Features (Choice A) OR the Feature Overview + ordered **Increments** (`inc-01..inc-0N`, placing safe read-only/foundational increments ahead of high-risk writes so the Increment sequence *is* the roadmap!). Explain *why* this slicing minimizes risk and avoids bloated roadmaps.
  2. **Stop 2 — Verifiable Stories & Safety Rules:** Walk through the core `Given / When / Then` happy-path and rejection criteria (catching missing edge behaviors early), then write the clean backlog files to disk.
- **In `Express` mode:** Write the complete backlog artifacts immediately and output the Checkpoint Review Card below.

## Craft Heuristics (The Art Form)
- **Order by Certainty and Risk:** Place read-only foundations first, core writes second, and policy-blocked or irreversible actions (`Retire`, `Delete`) last so unanswered meetings never stall early progress.
- **One Slice = One Observable Behavior:** If an increment title needs *"and"* twice, split it. Small single-purpose slices protect working memory and keep AI implementation on rails.
- **Flag Blockers Per Slice Explicitly:** Note which open stakeholder questions touch each increment so Stage 4 Design can consciously choose live wiring vs. clean boundaries.
- **Write Failure Rules Alongside Happy Paths:** Pair every story with its concrete rejection, duplicate, or missing-data `Given / When / Then` rule.

## Execution Rules
1. **Slice Vertically by Observable Capability:** Never slice horizontally by technical layers (*"Create DB table first"*). Every story or increment must deliver observable behavior tied to a persona.
2. **Match Documentation Scale Cleanly:**
   - **Choice A (Compact — ≤ 6 features):** Write `docs/features.md` AND `docs/user-stories.md`.
   - **Choice B (Feature Folders — multi-feature apps or features inside existing apps):** Write `docs/features/F0X-<slug>/00-feature-overview.md` (Part C) AND one Stage 3 story file per Increment (`inc-01-<slug>.md`, `inc-02-<slug>.md`, ... using Part D) containing Increment Goal, Rules, User Stories + `Given / When / Then` criteria, and a `## Stage 4: Engineering Design (Pending)` section ready for `sdlc-design` to populate one Increment at a time.
3. **Keep Teaching in Chat & Ask `0–2` Forks Max:** Never write tutorials or `TODO` stubs inside backlog files; park unresolved non-blocking unknowns in `open-questions.md` with a safe working assumption.

## Exit Check & Checkpoint Output
Confirm every story has both happy-path and fail-safe acceptance criteria and maps cleanly to upstream scope/ADRs, then output:

```markdown
### Checkpoint 3: Feature & Story Backlog Complete

**1. Artifacts Written:**
- `[docs/features.md & docs/user-stories.md OR docs/features/F0X/00-feature-overview.md + inc-01..0N]` — [Counts & recommended first Increment]

**2. Standards & Assumptions Applied (Override any item if your context differs):**
- **[Topic]:** Applied [concrete choice] because [brief reason].

**3. Open Decisions Needing Your Call (0–2 Max):**
- [Either `None — ready for Stage 4 (Design Hardening Pass) via sdlc-design (or sdlc-next).` OR 1–2 genuine forks with `(Recommended: Option A)`]
```
