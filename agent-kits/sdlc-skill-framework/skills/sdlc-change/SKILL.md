---
name: sdlc-change
description: >-
  Use on an existing repository when a new feature request, scope shift,
  architecture or security change, constraint update, or defect arrives so updates
  ripple cleanly from the highest impacted stage.
user-invocable: true
---

# Day-2 Skill: Change Management & Ripple Triage (`sdlc-change`)

## Discipline Mindset & Purpose
Prevent both "cowboy code edits" (causing docs to rot into lies) and unnecessary full-repo rewrites. Apply the **Entry-Hat Ripple Rule**: locate the **highest SDLC stage whose locked decisions are invalidated**, leave every artifact *above* it untouched, and ripple surgical updates downward through docs, code, tests, and runbooks.

## Upstream Context Recovery (Fresh Chat Safe)
Read existing workspace artifacts (`vision.md`, `product.md`, and `open-questions.md` if present, `architecture.md` / `AGENTS.md`, ADRs, backlog, and engineering designs) from disk first to understand locked contracts.

## Collaboration Flow
- **In `Guided Co-Design` mode *(default)*:** Present the **Entry-Hat Impact Triage** first in chat—explaining in plain English *which* stage the change enters at, *which* upstream docs stay untouched, *what backward-compatibility risk exists*, and proposing the exact surgical ripple plan—then pause for go-ahead before editing files.
- **In `Express` mode:** For bounded, clear changes, apply the surgical doc + code + regression-test + runbook updates directly and report the summary card (still pausing if a major product/architectural fork requires a human call).

## Entry-Hat Triage Rules
- Alters core product purpose, triggers a multi-product split, or shifts size appetite → **Enter at Stage 0** (`vision.md`)
- Alters business scope, personas, or KPIs → **Enter at Stage 1** (`product.md` or Feature overview)
- Alters stack, boundaries, auth/secrets, or core trade-offs → **Enter at Stage 2** (`architecture.md` + mark old ADR `Superseded by ADR-00X` and append new ADR; **never** delete old ADRs!)
- Adds/alters observable capability within existing architecture → **Enter at Stage 3** (`features` / `stories` / new `Increment`)
- Alters thresholds, schemas, parameters, or error categories only → **Enter at Stage 4** (`engineering-design.md` or target `inc-0Y.md`)
- Pure defect violating existing spec → **Enter at Stage 5 & 6** (add failing regression test proving the bug, fix code, confirm 100% green)

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Trust | Required Action |
| :--- | :--- | :--- |
| *"Patch the code directly and update docs later."* | Specs, ADRs, and runbooks rot into false statements. | Apply Entry-Hat triage and update impacted docs + code together. |
| *"Delete or overwrite an outdated ADR."* | Erases the historical reason the system was shaped that way. | Mark the old ADR `Superseded by ADR-00X` and append the new ADR. |
| *"Rewrite every upstream file for a Stage 4 tweak."* | Causes unnecessary churn and loses locked intent. | Leave all artifacts above the Entry Stage untouched. |

## Checkpoint Output

```markdown
### Day-2 Change Ripple Complete

**1. Entry Stage Identified:** Stage [X] ([Discipline]) — Upstream artifacts above Stage [X] left untouched.
**2. Artifacts & Code Updated:**
- `[file]` — [Surgical delta applied]
**3. Regression & New Tests:** `[X Passed, 0 Failed]`
```
