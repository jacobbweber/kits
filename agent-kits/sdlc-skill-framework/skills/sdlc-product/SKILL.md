---
name: sdlc-product
description: >-
  Stage 1 Product Management discipline for new (greenfield) projects. Use when
  starting a brand-new project, shaping raw business or operational intent,
  defining personas, setting In-Scope vs. Out-of-Scope boundaries, establishing
  KPIs, or authoring product.md.
user-invocable: true
---

# Stage 1 Skill: Product Management (`sdlc-product`)

## Discipline Mindset & Purpose
Wear the **Product Manager Hat**. Transform raw human intent into crisp agreement on **why** this exists, **who** interacts with or approves it, **where scope stops**, **what the happy-path workflow looks like**, **how success is measured**, and **what 1–2 major domain mistakes must be prevented**—before architectural or coding decisions begin.

*(Note: If adding a feature to an **existing application** that already has app-level docs like `AGENTS.md` or `docs/architecture.md`, do not create a duplicate `product.md`—hand off to `sdlc-architecture` / `sdlc-backlog` to define the feature directly inside the host app.)*

## Upstream Context Recovery (Fresh Chat Safe)
1. Check whether `vision.md`, `product.md`, `open-questions.md`, or existing notes already exist in the workspace so you build on locked upstream context (Size Appetite, Split Check, Product Laws, and Non-Goals).
2. Read the bundled artifact template: [`product.template.md`](./references/product.template.md).

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Walk through 3 quick narrated stops in chat—proposing concrete drafts from the user's knowns and explaining *why* each section matters—before writing `product.md`:
  1. **Stop 1 — Problem, Vision & Stakeholders:** Propose the concrete problem statement and actors (including hidden approver/security/audit personas).
  2. **Stop 2 — Scope Boundaries & Happy Path:** Propose explicit **In-Scope vs. Out-of-Scope** walls and the 4-step user journey.
  3. **Stop 3 — KPIs & Top Domain Risks:** Propose measurable Baseline-vs-Target metrics and the 1–2 big domain traps, then write `product.md` cleanly to disk.
- **In `Express` mode:** Write the complete `product.md` immediately and output the Checkpoint Review Card below.

## Craft Heuristics (The Art Form)
- **Pain Before Solution:** Define the painful job being done badly today before describing any screen, button, or tool.
- **Find the Invisible Blocker:** Identify not only the primary user, but the quiet stakeholder (Security, Platform, Audit, Compliance) who can block launch if ignored in Stage 1.
- **Weaponize `Out of Scope`:** Name the tempting adjacent ideas you will feel pulled to build in Week 2 so scope creep is blocked upfront.
- **Separate Facts From Unknowns:** Never disguise an unconfirmed guess as a requirement—park unresolved workplace rules in an explicit `open-questions.md` tracker.

## Execution Rules
1. **Stay Grounded & Concrete:** Anchor strictly on the real problem and domain—never generalize into an abstract framework.
2. **Keep Altitude Clean:** Populate every section and table of [`product.template.md`](./references/product.template.md) in 85% simplified technical prose—zero code snippets, function names, error integers, or raw schemas. Save micro-edge-cases for Stage 4 (`sdlc-design`).

## Exit Check & Checkpoint Output
Verify `product.md` has zero placeholders or implementation clutter, then output:

```markdown
### Checkpoint 1: Product Specification (`product.md`) Complete

**1. Artifact Written:**
- `product.md` — [1-sentence summary]

**2. Standards & Assumptions Applied (Override any item if your context differs):**
- **[Topic]:** Applied [concrete choice] because [brief reason].

**3. Open Decisions Needing Your Call (0–2 Max):**
- [Either `None — ready for Stage 2 (Architecture) via sdlc-architecture (or sdlc-next).` OR 1–2 genuine forks with `(Recommended: Option A)`]
```
