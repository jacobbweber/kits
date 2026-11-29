---
name: sdlc-next
description: >-
  Optional smart stage router for the SDLC suite. Use when starting or resuming
  a fresh chat session to inspect existing workspace artifacts (greenfield or
  existing application), detect the next unfinished SDLC stage or Increment, and
  hand off cleanly to that stage's skill.
user-invocable: true
---

# Smart Router Skill: SDLC Stage Detector (`sdlc-next`)

## Purpose
Inspect the workspace on disk (fresh-chat safe) to determine whether this is a **Greenfield** project or a **Feature inside an Existing Application**, identify the next unfinished stage or Increment, and execute **only** that stage's skill.

*(Note: Every `sdlc-*` stage skill is 100% standalone and can always be invoked directly by name without `sdlc-next`.)*

## Detection & Routing Order

Inspect the current workspace directory (check for `vision.md`, `product.md`, `architecture.md`, `AGENTS.md`, `docs/`, `src/`, and `tests/`) and match the **first** applicable rule:

1. **Greenfield, no `vision.md` and no `product.md` yet** → Read and run [`sdlc-shape`](../sdlc-shape/SKILL.md) (Stage 0).
2. **Greenfield, `vision.md` exists (missing `product.md`)** → Read and run [`sdlc-product`](../sdlc-product/SKILL.md) (Stage 1).
3. **`product.md` exists (missing `architecture.md` / ADRs) OR Existing Application starting a new feature without Feature ADRs** → Read and run [`sdlc-architecture`](../sdlc-architecture/SKILL.md) (Stage 2).
4. **Architecture & ADRs exist, missing Backlog** (`docs/features.md` + `docs/user-stories.md` in Choice A, OR `docs/features/F0X-*/00-feature-overview.md` + `inc-01..` story files in Choice B) → Read and run [`sdlc-backlog`](../sdlc-backlog/SKILL.md) (Stage 3).
5. **Backlog exists, missing Stage 4 Engineering Design** (`docs/engineering-design.md` in Choice A, OR the next `inc-0Y-*.md` whose Stage 4 Design section is still `Pending` in Choice B) → Read and run [`sdlc-design`](../sdlc-design/SKILL.md) (Stage 4).
6. **Approved Engineering Design exists, source implementation incomplete** → Read and run [`sdlc-implement`](../sdlc-implement/SKILL.md) (Stage 5).
7. **Source implementation exists, missing `docs/testing-strategy.md` or passing automated tests** → Read and run [`sdlc-verify`](../sdlc-verify/SKILL.md) (Stage 6).
8. **Automated tests pass, missing `docs/operations-runbook.md` or updated `README.md`** → Read and run [`sdlc-operate`](../sdlc-operate/SKILL.md) (Stage 7).
9. **All stages shipped and user brings a new enhancement, constraint, or bug** → Read and run [`sdlc-change`](../sdlc-change/SKILL.md) (Day-2).

## Execution Rule
1. Read all locked upstream artifacts from disk first so this chat window inherits full project context.
2. Announce the detected **Stage + Skill** and active collaboration mode (`Guided Co-Design` by default, or `Express` if the user passed `express`) in one crisp sentence, then follow the target `SKILL.md` procedure directly.
