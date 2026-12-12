# Modular Agentic SDLC Skill Framework (`sdlc-skill-framework/`)

This package bundles the 8-stage Software Development Lifecycle (Stages 0–7), Day-2 Change Management (`sdlc-change`), a Read-Only Gray-Area Thinking Partner (`sdlc-coach`), an optional Smart Stage Router (`sdlc-next`), and two Manual-Only Visual Architecture Companions (`sdlc-design-canvas`, `sdlc-uml-components`) as **self-contained, progressive-disclosure Agent Skills (`SKILL.md`)**—with zero dependency on IDE-specific `.prompt.md` shims.

---

## Two Built-In Collaboration Gears + A Whiteboard Off-Ramp

Switch seamlessly between learning/co-designing, fast shipping, and pausing to think—using the **exact same suite**:

1. **`Guided Co-Design` *(Default — Teach-While-Building)*:**
   - Ideal when learning a stack, integrating into an existing enterprise app, or designing high-stakes workflows.
   - Breaks each stage into **2–4 small narrated stops**. At each stop, the AI proposes concrete pieces from your knowns, explains *what breaks* without each choice and draws its surrounding boundaries (no forced analogies), pauses for your gut-check, and writes clean, zero-bloat artifacts in **75–90% Simplified Technical English (STE)** once aligned.
2. **`Express` *(Fast Draft-First — just say "express")*:**
   - Ideal when you already know the pattern cold and want maximum speed.
   - Skips intermediate stops, writes the full-depth stage artifact(s) to disk immediately, and shows one concise **Checkpoint Review Card** (`Assumptions Applied` + `0–2 Open Forks Max`).
3. **`sdlc-coach` *(Read-Only Gray-Area Thinking Partner — Pause Anytime)*:**
   - Use **between or during** any stage when you do *not* want AI editing files yet—to untangle a concept via **Simulated Productive Failure + Negative-Space Framing**, sort an idea surge into 3 buckets (`Solve Now` / `Keep Door Open` / `Park Safely`), separate confirmed facts from premature assumptions, audit AI drift, or get a 3-bullet `"Where Was I?"` re-entry card after time away.

---

## Why Self-Contained Skills + Fresh Chat Windows Work So Well

1. **Zero Context-Window Bloat (Progressive Disclosure):** Only lightweight skill descriptions sit in memory until a stage activates, keeping full focus on the active discipline, its **Craft Heuristics**, and its bundled template.
2. **Zero Prompt-Glue Lock-In:** Every stage skill owns its own **Upstream Context Recovery** rules and templates. Stages never depend on `.prompt.md` shims to communicate—artifacts on disk (`vision.md` → `product.md` → `architecture.md` & ADRs → `docs/features/...` → `src/` → `tests/` → `docs/operations-runbook.md`) are the shared contract.
3. **Greenfield & Existing-App Aware:** Runs Stages 0–7 on brand-new projects, or starts cleanly at Feature ADRs + Feature Folders (`docs/features/F01-*/`) inside existing applications where you own the boundaries end-to-end.

> **Shared-Authority / Enterprise Brownfield Repo?** When you are still learning an existing codebase, product/security/platform leads own sign-off, unknowns need bounded **Spikes**, or work ships one PR-sized ticket at a time, use the optional companion `work-breakdown` kit (if available in your kits repository) instead of locking upfront Stage 0–4 specs.

---

## Directory Layout

> **Visual Architecture Reference:** Open [`sdlc-blueprint.html`](./sdlc-blueprint.html) in any browser for an interactive 6-layer × 9-stage blueprint, cross-cutting toolbelt map, and Day-2 Entry-Hat Ripple simulator (100% offline, zero external dependencies).

```text
sdlc-skill-framework/
├── README.md                                               # Setup, workflow & optional helper prompts (this file)
├── instructions.md                                         # Global rules (Co-Design vs. Express, Core Laws, 75–90% STE)
├── sdlc-blueprint.html                                     # Interactive 6-layer × 9-stage visual blueprint & mindmap
├── tests/
│   └── validate_framework.py                               # Zero-dependency Python validation & canvas regression suite
└── skills/                                                 # Self-contained Open Agent Skills (13 skills)
    ├── sdlc-shape/                                         # Stage 0: Product shaping & split-testing (+ vision & open-questions templates)
    ├── sdlc-product/                                       # Stage 1: Product specification (+ product.template.md)
    ├── sdlc-architecture/                                  # Stage 2: Architecture & ADRs (+ architecture, adr & tech-ref templates)
    ├── sdlc-backlog/                                       # Stage 3: Features & sequential Increments (+ features-and-stories.template.md)
    ├── sdlc-design/                                        # Stage 4: Design hardening pass (+ engineering-design.template.md)
    ├── sdlc-implement/                                     # Stage 5: Modular implementation (+ Code-Map walkthrough.template.md)
    ├── sdlc-verify/                                        # Stage 6: Automated unit & integration tests (+ testing-strategy.template.md)
    ├── sdlc-operate/                                       # Stage 7: Day-2 operations runbook (+ operations-runbook.template.md)
    ├── sdlc-change/                                        # Day-2: Entry-Hat triage & surgical ripple updates
    ├── sdlc-coach/                                         # Gray-area whiteboard coach (read-only by default)
    ├── sdlc-next/                                          # Optional smart router: detects repo state & runs next stage
    ├── sdlc-design-canvas/                                 # Manual-only visual Design vs. Eng canvas (+ validate_canvas.py)
    └── sdlc-uml-components/                                # Manual-only UML 2 Lollipop & Socket component diagram (SVG / PlantUML / MD)
```

---

## Installation Into Any Repository (Open Agent Skills Standard)

1. **Copy the skills:** Place `skills/*` into your workspace or user open skills directory (such as `.agents/skills/` or `~/.agents/skills/`, or whichever standard Agent Skills path your chosen AI tool reads).
2. **Merge shared collaboration rules (optional, recommended):** Append `instructions.md` into your workspace `AGENTS.md` (or your tool's equivalent project instructions file) without overwriting existing project guidelines. Each core `SKILL.md` also carries its own pause-and-verify guardrails so skills work standalone even without `instructions.md`.

*(All skills use the open `SKILL.md` frontmatter standard and declare `user-invocable: true`, so any compliant tool can invoke `/sdlc-shape`, `/sdlc-product`, `/sdlc-next`, `/sdlc-coach`, etc., or activate model-invocable skills from natural language.)*

---

## Multi-Session Workflow

1. **Fresh Chat 1 (Shape & Specify):** Run `sdlc-shape` on a raw greenfield hunch to lock `vision.md`, then run `sdlc-product` in a fresh chat to lock `product.md` (or jump straight to `sdlc-architecture` when adding a feature to an existing app).
2. **Pause Anytime in the Gray Area:** Invoke `sdlc-coach` to untangle a concept, sort a burst of ideas, audit premature assumptions, sanity-check AI output, or run `"where was I?"` after time away—with zero accidental file edits.
3. **Fresh Chat Per Stage:** Open a clean chat and invoke the next stage directly (`sdlc-architecture` → `sdlc-backlog` → `sdlc-design` → `sdlc-implement` → `sdlc-verify` → `sdlc-operate`), or run `sdlc-next` to auto-detect the next unfinished stage from disk.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Use these optional human-friendly prompts in any chat window (invoke by `/skill-name` or plain text; add `express` anytime for a single-shot draft):

| Stage / Skill | Copy-Paste Helper Prompt |
| :--- | :--- |
| **Stage 0 (`sdlc-shape`)** | `"Use sdlc-shape to push back on this rough idea, test whether it's really one product or needs splitting, set our size appetite, and shape vision.md: [rough brain dump]"` |
| **Stage 1 (`sdlc-product`)** | `"Use sdlc-product to read vision.md (if present) and walk me through personas, scope walls, happy path, KPIs, and domain risks to author product.md."` |
| **Stage 2 (`sdlc-architecture`)** | `"Use sdlc-architecture to read upstream docs, confirm the stack and logical boundaries, and author architecture.md and honest ADRs. Constraints: [optional stack/env notes]"` |
| **Stage 3 (`sdlc-backlog`)** | `"Use sdlc-backlog to slice our approved scope and architecture vertically into ordered Increments and Given/When/Then stories."` |
| **Stage 4 (`sdlc-design`)** | `"Use sdlc-design to run the Stage 4 Hardening Pass for [Increment F0X/inc-0Y or full app]—locking exact file paths, contracts, idempotency, and error handling before we write code."` |
| **Stage 5 (`sdlc-implement`)** | `"Use sdlc-implement to build clean, modular code strictly matching our locked Stage 4 Engineering Design."` |
| **Stage 6 (`sdlc-verify`)** | `"Use sdlc-verify to author testing-strategy.md and build/run isolated unit and integration tests until 100% pass."` |
| **Stage 7 (`sdlc-operate`)** | `"Use sdlc-operate to write docs/operations-runbook.md and update README.md for 2 AM Day-2 operations and safe recovery."` |
| **Day-2 (`sdlc-change`)** | `"Use sdlc-change to run an Entry-Hat impact triage on this change and ripple surgical updates downward: [describe feature/bug/shift]"` |
| **Coach (`sdlc-coach`)** | `"Use sdlc-coach in read-only whiteboard mode—do not edit files. Help me untangle / sort / sanity-check: [question, idea dump, or 'where was I?']"` |
| **Router (`sdlc-next`)** | `"Use sdlc-next to inspect the repo artifacts on disk, detect the next unfinished SDLC stage or Increment, and walk me through it."` |
| **Visual Canvas (`sdlc-design-canvas`)** *(Manual-Only)* | `"/sdlc-design-canvas html spec [docs/features/F0X/inc-0Y.md] — Project layers, Design vs. Engineering pieces, puzzle-piece seams, breakage notes, and flows."` |
| **UML 2 Seams (`sdlc-uml-components`)** *(Manual-Only)* | `"/sdlc-uml-components svg-html [docs/features/F0X/inc-0Y.md] — Generate a UML 2 Lollipop & Socket component diagram showing provided/required interfaces and substitution seams."` |
