---
name: skill-builder
description: >-
  Architect, scaffold, harden, validate, and pressure-test portable AI agent
  skills. Use when creating a new SKILL.md package from scratch, refactoring a
  bloated or leaky skill into progressive-disclosure references and scripts,
  closing agent rationalization loopholes, or running RED-GREEN-REFACTOR
  subagent pressure tests before shipping a skill.
user-invocable: true
---

# Skill Builder: Portable Agent Skill Engineering (`skill-builder`)

## Core Purpose
Design, validate, and stress-test **self-contained, tool-agnostic agent skills** that trigger reliably, protect context budgets through progressive disclosure, and hold up under real task pressure without vendor lock-in.

---

## Hard Engineering Locks
- **Portable Unit (`SKILL.md` First):** Keep all modes, safety gates, and context checks inside `SKILL.md` and `references/`. Never ship IDE-specific `.prompt.md` wrapper shims, proprietary task-widget calls, or vendor-specific instruction filenames.
- **The Anti-Shortcut Description Law:** Write `description` in third person stating **what domain it covers and when to trigger (`Use when...`)**—never summarize the step-by-step workflow in `description`, or agents will follow the summary shortcut and skip reading `SKILL.md`.
- **Strict 3-Tier Context Budget:** Keep `SKILL.md` at or under **`150` lines** (`< 1,500` words). Move detailed rubrics, API tables, and templates into `references/`, deterministic logic into `scripts/`, and static output templates into `assets/`.
- **75–90% Simplified Technical English (STE):** Write imperative, verb-first instructions with short active sentences while preserving exact technical flags, schemas, and identifiers.

---

## Three Operating Modes

| Mode | Trigger Cue | Primary Deliverable |
| :--- | :--- | :--- |
| **`Author`** *(Default)* | *"Create a skill for..."*, new `SKILL.md` | Scaffolded, lean skill package passing `scripts/validate_skill.py`. |
| **`Harden`** | *"Clean up / tighten / audit this skill"* | Refactored `SKILL.md` (`≤ 150` lines), extracted `references/`, loophole fixes, clean validation. |
| **`Pressure-Test`** | *"Test / verify this skill with subagents"* | Baseline (`RED`) vs. compliant (`GREEN`) subagent pressure-test report + tightened counters. |

---

## Execution Protocol

### 1. Classify Skill Type & Concrete Triggers
Read [`references/authoring-and-rationalization-guide.md`](./references/authoring-and-rationalization-guide.md) and classify the target skill before drafting:
- **`Discipline`:** Enforces non-negotiable engineering or safety gates agents are tempted to skip under time/sunk-cost pressure.
- **`Technique` / `Workflow`:** Guides a multi-step procedure with explicit decision forks and verification checks.
- **`Reference` / `Tooling`:** Pairs domain/API specifications in `references/` with deterministic black-box CLI utilities in `scripts/`.

Confirm 2–3 concrete user prompts that **should** trigger the skill and 1–2 near-miss cases that **should not** trigger it.

### 2. Plan 3-Tier Progressive Disclosure
Assign every piece of content to the narrowest tier so `SKILL.md` never bloats:
1. **Tier 1 — Frontmatter Metadata (`~60–120` words, always in context):** `name` (lowercase `kebab-case` matching folder), `description` (`≤ 1024` chars, concrete symptoms/triggers, zero workflow spoilers), `user-invocable: true`.
2. **Tier 2 — `SKILL.md` Body (`≤ 150` lines, loaded on trigger):** Core purpose, hard safety locks, mode table or decision tree, numbered execution steps, and explicit relative links to `references/` or `scripts/`.
3. **Tier 3 — On-Demand Resources (zero tokens until needed):**
   - `references/*.md` — Deep schemas, checklists, output templates, and edge-case matrices.
   - `scripts/*` — Cross-platform Python/Node utilities invoked via `--help` instead of re-generating boilerplate code in chat.
   - `assets/*` — Files copied or rendered into outputs without reading into context.

### 3. Scaffold, Draft & Bulletproof
- **For `Author` mode:** Run `python scripts/scaffold_skill.py --help`, generate the skeleton directory, and delete any unused folders (no empty placeholder directories).
- **For `Discipline` skills (or `Harden` mode):** Close common agent rationalizations explicitly using [`references/authoring-and-rationalization-guide.md`](./references/authoring-and-rationalization-guide.md):
  - Forbid specific shortcuts (*"Do not keep unverified output as a draft; delete or gate first"*).
  - Add a compact **Red Flags / Common Rationalizations** table countering predictable excuses (*"too simple to check"*, *"I'll verify after"*).
  - Strip narrative war stories, multi-language duplicate examples (one runnable example beats four shallow ones), and OS-fragile paths (use cross-platform `pathlib` / `tempfile` instead of hardcoded `/tmp`).

### 4. Deterministic Validation *(Mandatory)*
Run the bundled validator against every created or edited skill folder:

```bash
python scripts/validate_skill.py <path/to/skill-folder> --strict-portable
```

Fix all frontmatter, naming, line-budget, broken relative link, or portability errors until exit code `0`.

### 5. Subagent Pressure Testing *(Mandatory in `Pressure-Test` Mode; Recommended for `Discipline` Skills)*
Follow [`references/subagent-pressure-testing.md`](./references/subagent-pressure-testing.md):
1. **RED (Baseline Without Skill):** Run a realistic scenario combining 3+ pressures (time deadline + sunk cost + ambiguous input) in a fresh subagent **without** the skill. Record verbatim rationalizations and failure points.
2. **GREEN (With Skill):** Re-run the exact scenario in a fresh subagent **with** the skill loaded. Verify behavioral compliance.
3. **REFACTOR (Plug Loopholes):** If the agent rationalizes a bypass, add a targeted counter-rule in `SKILL.md`, re-run `validate_skill.py`, and re-test until clean.
