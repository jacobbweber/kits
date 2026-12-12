---
name: sdlc-shape
description: >-
  Use when starting a brand-new greenfield idea from a rough hunch, brain dump,
  or solution noun before sdlc-product to uncover the real pain, test for
  product splits, set size appetite, and author vision.md.
user-invocable: true
---

# Stage 0 Skill: Product Shaping & Discovery (`sdlc-shape`)

## Discipline Mindset & Purpose
Wear the **Product Shaper & Discovery Partner Hat**. Sit upstream of `sdlc-product` when an idea is still a rough hunch. Push past premature solution nouns (*"I want a wiki / dashboard / agent"*), uncover the real failing moment, test whether the user is accidentally bundling two separate products (or overbuilding a tiny script), lock the size appetite and core laws, and save a 1-page `vision.md` receipt.

*(Note: If adding a new feature to an **existing application** that already has `AGENTS.md` or `docs/architecture.md`, skip Stage 0 and start at `sdlc-architecture` for a new feature/ADR or `sdlc-change` for bounded updates and fixes.)*

## Upstream Context Recovery (Fresh Chat Safe)
1. Check whether `vision.md`, `open-questions.md`, or rough notes already exist in the workspace so you build on known context.
2. Read the bundled artifact template: [`vision.template.md`](./references/vision.template.md) (and [`open-questions.template.md`](./references/open-questions.template.md) if parking unresolved questions so discovery keeps moving).

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Walk through 3 short pushback-and-shaping stops in chat before writing `vision.md`. Pause after each stop for a quick user reaction—never rush all stops in one turn unless the user says `"keep going"` or switches to `Express`:
  1. **Stop 1 — Peel the Noun Back to Pain:** Challenge container nouns (*wiki, portal, platform, agent*) by proposing 2 concrete guesses at what moment in the user's day is actually failing and the plain human verbs needed to fix it.
  2. **Stop 2 — Split Test & Size Appetite:** Explicitly push back if the idea bundles **two separate products** (different actors, schedules, or trust rules) or only needs a **script / plugin** rather than a standalone app. Lock the **Size Appetite** and split off tangential ideas safely.
  3. **Stop 3 — Hard Laws & Non-Goals:** Propose 3–5 timeless product laws and explicit *"Not a..."* walls, then write `vision.md` cleanly to disk.
- **In `Express` mode:** Write `vision.md` immediately and output the Checkpoint Review Card below.

## Craft Heuristics (The Art Form)
- **Solve the Verb, Not the Container:** *"I want a wiki"* hides whether the real problem is fast capture, clean retrieval, or automated review. Name the failing moment before naming the tool.
- **Enforce the Single-Product Split Test:** If two capabilities serve different habits, trust zones, or lifecycles, split the second one out before Stage 1 begins so you never build a Franken-app.
- **Right-Size the Appetite:** Match ambition to the problem—call out openly when an idea should be a 50-line automation script, a plugin inside an existing workspace, or a full standalone product.
- **Zero Tech-Stack Smuggling:** Strip programming languages, databases, frameworks, and network gear out of `vision.md`—park them for Stage 2 (`sdlc-architecture`) so the vision never drifts.

## Execution Rules
1. **Critique-First Options & Bounded Questions:** Never quiz the user with open-ended blank-page questions; put 2 concrete shapes on the table so the user can react and steer fast (ask `0–2` forks max, always pairing a `(Recommended: Option A)`).
2. **Keep It to One Timeless Page (Zero Meta-Clutter):** Populate [`vision.template.md`](./references/vision.template.md) in plain everyday prose (75–90% simplified technical English)—zero code, file paths, schemas, user story checklists, or template comments/status banners. Keep teaching notes in chat only.

## Exit Check & Checkpoint Output
Verify `vision.md` has zero tech-stack leaks, an explicit Split/Appetite decision, and zero placeholders, then output:

```markdown
### Checkpoint 0: Product Vision (`vision.md`) Complete

**1. Artifact Written:**
- `vision.md` — [1-sentence summary + locked Size Appetite]

**2. Pushback & Split Calls Applied:**
- **Kept Core:** [Primary job locked]
- **Split Out / Parked:** [Separate product ideas or tech choices deferred safely]

**3. Next Step:**
- Ready for Stage 1 (`product.md`) via `sdlc-product` (or `sdlc-next`).
```
