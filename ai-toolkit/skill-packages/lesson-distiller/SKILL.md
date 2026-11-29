---
name: lesson-distiller
description: >-
  Post-session retrospective and procedural memory distillation skill. Use at the
  end of a debugging, design, or coding session—or after correcting an AI habit—to
  mine repeatable lessons, route each to its smallest right home (test/linter,
  solution note, existing skill patch, lean AGENTS.md rule, or new atomic skill),
  sanitize work lessons for personal toolkits, or prune bloated rule files without
  causing context rot.
user-invocable: true
---

# Lesson Distiller: Retrospective Procedural Memory (`lesson-distiller`)

## Core Purpose
Turn hard-won debugging insights, workflow breakthroughs, and AI corrections into **lean, durable procedural memory**—while protecting your repository from rule bloat, context rot, and accidental corporate data leakage.

---

## Two Operating Modes

1. **`Distill` *(Default — End of Session / Post-Breakthrough)*:** Mine the current conversation, recent git diffs, error logs, or a user brain-dump to extract 1–5 high-signal repeatable lessons and route each to its **Smallest Right Home**.
2. **`Prune & Consolidate` *(Triggered by `prune`, `audit rules`, or a bloated `AGENTS.md`)*:** Inspect existing `AGENTS.md`, `instructions.md`, `docs/solutions/`, and `skills/` to merge duplicates, drop stale rules, move prose rules into tests/linters, and graduate recurring patterns into standalone skills.

---

## Hard Safety Locks
- **Critique-First Gate:** Never edit, create, or delete files silently. Present the Candidate Table first and pause for the user's pick (e.g., *"Keep #1 & #3, export #2 portable, drop #4"*).
- **Zero Corporate Leakage:** Before exporting any lesson as `Portable` (moving a generic lesson out of a work repository), scrub all proprietary names, domains, URLs, credentials, emails, and ticket IDs using the Sanitization Gate.
- **75–90% Simplified Technical English (STE):** Write every persisted rule, note, and skill using short active-voice sentences and plain verbs while keeping exact technical identifiers, flags, and status codes intact.

---

## Five-Step Execution Protocol

### 1. Mine or Audit *(Read-Only)*
- **In `Distill` mode:** Scan the chat history, recent diffs, test failures, or user notes. Ignore one-off typos and play-by-play narration. Look strictly for **transferable root causes**, **non-obvious API/tool quirks**, **repeated user corrections**, and **repeatable multi-step workflows**.
- **In `Prune` mode:** Inspect `AGENTS.md` / `instructions.md` line counts, `docs/solutions/`, and `skills/*/SKILL.md` for bloat (`> 150 lines`), duplicated or conflicting rules, prose rules a linter/test can enforce, and outdated workarounds.

### 2. Filter & Route *(6-Tier Smallest Right Home Ladder)*
Assign every candidate the **lowest (narrowest) tier** that actually prevents recurrence. For full criteria, read [`references/routing-and-hygiene-rubric.md`](./references/routing-and-hygiene-rubric.md).

| Tier | Destination ("Smallest Right Home") | When It Belongs Here | Anti-Bloat Guardrail |
| :---: | :--- | :--- | :--- |
| **0** | **Drop *(Do Not Persist)*** | One-off typo, transient outage, or behavior models already handle well. | If removing it will not cause repeat failure, drop it. |
| **1** | **Deterministic Guardrail *(Test / Linter / Script)*** | Catchable mechanically (formatting, schema rule, status code check). | Never write English prose for what a test or linter catches 100%. |
| **2** | **Reference / Solution Note (`docs/solutions/` or `docs/references/`)** | Non-obvious external API quirk or solved root cause for one domain. | Zero tokens loaded until that domain is touched. |
| **3** | **Patch Existing Skill (`skills/<name>/SKILL.md`)** | Tightens an existing stage, adds a craft heuristic, or fixes a blind spot. | Minimal 1–3 line diff; keep `SKILL.md` under `150` lines. |
| **4** | **Thin Guardrail (`AGENTS.md` / `instructions.md`)** | Universal cross-cutting repo rule applying to almost every task. | Keep `AGENTS.md` under `150` lines; link out instead of pasting essays. |
| **5** | **New Atomic Skill Package (`skills/<slug>/SKILL.md`)** | Repeatable **multi-step workflow** (3+ steps with decisions/gates) reused across tasks. | Self-contained folder with clear YAML trigger, `references/`, and `README.md`. |

Classify each candidate's **Scope** (honoring an explicit `repo` or `portable` user hint if provided):
- **`Repo-Local`:** Specific to this codebase, schema, or internal tooling.
- **`Portable`:** Generic workflow or engineering craft safe to reuse across personal/work toolkits after sanitization.

### 3. Critique-First Gate *(Pause Before Writing)*
Present a compact Candidate Table—never quiz from a blank page:

```markdown
### Lesson Distillation Candidates

| # | What Broke / Trigger | Distilled Rule or Workflow | Smallest Right Home | Scope |
| :---: | :--- | :--- | :--- | :--- |
| 1 | [Concrete failure or friction] | [Crisp transferable rule/pattern] | Tier [1–5]: `[exact path]` | `Repo-Local` / `Portable` |

- **Filtered Out (Tier 0 Noise):** [1-line list of discarded one-offs so nothing feels mysteriously skipped.]
- **Pick Your Actions:** Reply with numbers to apply (e.g., *"Apply #1 and #2, export #3 as portable snippet, drop #4"*).
```

### 4. Sanitize & Persist *(Approved Items Only)*
Read [`references/solution-and-skill-templates.md`](./references/solution-and-skill-templates.md) when creating a Solution Note, Portable Export Block, or New Atomic Skill Package:
- **Repo-Local Approved Items:** Apply minimal surgical edits to the target test, `docs/solutions/<slug>.md`, existing `SKILL.md`, `AGENTS.md`, or new skill folder.
- **Portable Items:** Run the 8-point **Sanitization Checklist** in [`references/routing-and-hygiene-rubric.md`](./references/routing-and-hygiene-rubric.md) first (zero employer names, internal domains/IPs, app names, employee emails, ticket IDs, or secrets). Either write directly into the target personal toolkit (updating its catalog `README.md`) or emit a self-contained **Sanitized Portable Export Block** ready to copy across machines.

### 5. Verify Hygiene
Before closing, verify every modified or created artifact:
- `SKILL.md` YAML frontmatter is valid (`name` matches folder, `description` ≤ 1024 chars, `user-invocable: true`) and file length stays `≤ 150` lines.
- `AGENTS.md` / `instructions.md` stays lean (`≤ 150` lines) with zero conflicting rules.
- All relative Markdown links resolve and any new package is registered in the catalog `README.md`.
- Zero proprietary names, hostnames, credentials, or raw tokens appear in `Portable` outputs.

*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for four complete end-to-end demonstrations.)*
