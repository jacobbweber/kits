# Templates: Solution Notes, Portable Exports & Atomic Skills

Use these **75–90% Simplified Technical English (STE)** skeletons during **Step 4 (Sanitize & Persist)**. Delete unused placeholder hints before saving.

---

## Template 1: Atomic Solution / Gotcha Note (`docs/solutions/<slug>.md`)
*(Target: 20–45 lines. One root cause per file.)*

```markdown
# Solution: [Short, Searchable Problem Title]

- **Domain / Component:** `[layer, library, or external API]`
- **Date Recorded:** `YYYY-MM-DD`
- **Applies When:** [Exact trigger condition where future sessions must read this]

## What Broke
[1–2 active sentences describing the exact symptom, status code, or failure mode.]

## Root Cause
[1–2 active sentences explaining WHY the failure happens—not just what line changed.]

## Verified Fix / Rule
- [Concrete, deterministic step or invariant to apply.]
- [Any edge case or order-of-operations constraint.]

## Verification Check
- **Automated Test / Command:** `[exact test name or command that proves this stays fixed]`
```

---

## Template 2: Sanitized Portable Export Block *(Work Repo → Personal Toolkit)*
*(Use when you are inside a work repository and want to carry a generic lesson back to a personal kit safely.)*

````markdown
### Portable Lesson Export (Sanitized)

> **Sanitization Verified:** Checked against all 8 categories (0 employer names, internal hosts, app names, tenant paths, emails, ticket IDs, credentials, or proprietary data).
> **Recommended Target in Personal Kit:** `[e.g., kits/ai-toolkit/skill-packages/<pkg>/SKILL.md OR new package <slug>]`
> **Routing Tier:** `Tier [2 | 3 | 4 | 5]`

```markdown
[Clean, standalone, ready-to-paste Markdown patch, reference note, or SKILL.md body in 75–90% STE]
```
````

---

## Template 3: New Atomic Skill Package Skeleton *(Tier 5 Only)*
*(Follows open Agent Skills spec + progressive disclosure. Create only for reusable 3+ step workflows.)*

### Directory Tree
```text
<skill-slug>/
├── README.md                  # What it solves, install steps, optional helper prompts
├── SKILL.md                   # <= 150 lines: YAML frontmatter + core workflow + quality gates
└── references/                # Optional deep rubrics, templates, or lookup tables
    └── <reference>.md
```

### `SKILL.md` Skeleton
```markdown
---
name: <skill-slug>
description: >-
  [1–2 crisp sentences stating WHAT this skill does and EXACTLY WHEN to trigger it.
  Keep under 1024 characters; avoid overlapping existing skill triggers.]
user-invocable: true
---

# [Skill Title] (`<skill-slug>`)

## Purpose
[1–2 sentences stating the concrete failure mode or manual friction this skill eliminates.]

## Inputs & Context Recovery
- [What files, diffs, or inputs to read first before proposing or acting.]

## Workflow
1. **[Step 1 — Read/Assess]:** [Action + exact boundary rule.]
2. **[Step 2 — Decide/Gate]:** [Decision rule or user confirmation checkpoint if mutating state.]
3. **[Step 3 — Execute]:** [Concrete output or mutation rules.]
4. **[Step 4 — Verify]:** [Deterministic check proving the output is valid.]

## Guardrails & Common Traps
- **[Trap 1]:** [What breaks + how to prevent it.]
- **[Trap 2]:** [What breaks + how to prevent it.]
```
