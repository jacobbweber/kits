---
name: skill-refiner
description: >-
  Compounds studio mastery after retries and playtests by routing durable Unreal Engine, Blender,
  gameplay feel, and lookdev lessons into their smallest permanent home (patching SKILL.md under
  200 lines, adding mechanical checks to audit-project.ps1, or logging taste rules in VISION.md).
  Activate whenever any tool/engine step took multiple retries or after triaging a Playtest Card.
---

# Skill Refiner (`skill-refiner`)

Prevents the studio from repeating solved bugs or losing Creative Director feel preferences across sessions, while keeping rule/skill files compact and bloat-free.

---

## 1. Trigger Conditions

Activate automatically at either checkpoint:
1. **Friction Trigger (`>1` Retry):** Any UE 5.8 MCP call, Blueprint DSL graph, asset import, save operation, or Blender script failed and required debugging.
2. **Playtest Trigger:** A Playtest Card in `docs/board/review/` surfaced either a recurring feel/physics oversight or a durable Creative Director preference.

---

## 2. Smallest Permanent Home Routing

Never dump chronological logs into `STATE.md` or giant notes files. Route each insight cleanly:

| Lesson Type | Permanent Target | Update Protocol |
| :--- | :--- | :--- |
| **Mechanically checkable invariant** *(line budgets, missing files, stale paths)* | [audit-project.ps1](../../../tools/audit-project.ps1) | Add an automated check so violations fail fast. |
| **Subsystem / MCP / DSL / Blender gotcha** *(exact pin name, scale factor, save sequence)* | `.agents/skills/<domain>/SKILL.md` | Patch in-place; prune stale text so file remains `<= 200` lines. |
| **Cross-cutting game architecture or asset invariant** *(applies to every slice)* | `.agents/rules/*.md` | Add `1–2` failure-first lines only if genuinely universal. |
| **3Cs / Lookdev heuristic** *(collision rule, camera behavior, lighting balance)* | `gameplay-3cs-and-feel` or `art-direction-lookdev` | Encode as a concrete checklist check, never vague prose. |
| **Creative Director taste preference** *(camera framing, pace, visual mood, UI density)* | [VISION.md](../../../docs/studio/VISION.md) (`## 5. Learned Playtest Taste Rules`) | Add a 1-line taste rule anchored to the playtest finding. |

---

## 3. Anti-Rot & Verification Gate

1. **Read First:** Read the target file completely before editing so overlapping bullets are consolidated rather than appended twice.
2. **Strict Line Caps:** `AGENTS.md <= 120` lines; every `.agents/skills/*/SKILL.md <= 200` lines (offload bulky reference tables into `.agents/skills/<name>/references/` if needed).
3. **Keep Skills Genre-Agnostic:** When capturing technical engine lessons, phrase them generally unless strictly project-specific.
4. **Run Audit:** Execute `pwsh -File tools/audit-project.ps1` after every refinement edit and confirm `[PASS]`.
