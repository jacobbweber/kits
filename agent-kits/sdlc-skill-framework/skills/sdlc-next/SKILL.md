---
name: sdlc-next
description: >-
  Use when starting or resuming a fresh chat session in a greenfield or existing
  application workspace to detect the next unfinished SDLC stage or Increment on
  disk and route directly to that stage skill.
user-invocable: true
---

# Smart Router Skill: SDLC Stage Detector (`sdlc-next`)

## Purpose
Inspect the workspace on disk (fresh-chat safe) to determine whether this is a **Greenfield** project or a **Feature inside an Existing Application**, identify the next unfinished stage or Increment, and execute **only** that stage's skill.

*(Note: Every `sdlc-*` stage skill is standalone and can always be invoked directly by name without `sdlc-next`.)*

## Detection & Routing Order

Inspect the current workspace directory (check for `vision.md`, `product.md`, `open-questions.md`, `architecture.md`, `AGENTS.md`, `docs/`, `src/`, and `tests/`) and match the **first** applicable rule:

0. **Detect Workspace Type First:**
   - **Existing Application (Brownfield)** if source code (`src/`, `app/`, etc.) or host architecture docs (`AGENTS.md`, existing `docs/architecture.md`) exist without a greenfield `vision.md` / `product.md` flow. Do **not** route an existing app back to Stage 0 (`sdlc-shape`) or create duplicate root `vision.md` / `product.md`.
   - **Greenfield** if starting from scratch without existing application architecture/source.
1. **Greenfield, no `vision.md` and no `product.md` yet** → Read and run `sdlc-shape` (Stage 0).
2. **Greenfield, `vision.md` exists (missing `product.md`)** → Read and run `sdlc-product` (Stage 1).
3. **`product.md` exists (missing `architecture.md` / ADRs) OR Existing Application starting a new feature without Feature ADRs/backlog yet** → Read and run `sdlc-architecture` (Stage 2).
4. **Architecture & ADRs exist, missing Backlog** (`docs/features.md` + `docs/user-stories.md` in Choice A, OR `docs/features/F0X-*/00-feature-overview.md` + `inc-01..` story files in Choice B; or all prior features `SHIPPED` and user is starting a new `F0X`) → Read and run `sdlc-backlog` (Stage 3).
5. **In-flight Increment or Locked Design Needs Build/Verification (Choice B `4 ⇄ 5 ⇄ 6` Loop):**
   - Check Choice B increments (`docs/features/F0X-*/inc-0Y-*.md`) first: if any increment has `## Stage 4: Engineering Design` populated (not `Pending`) and is **not** marked `STATUS: SHIPPED`:
     - If source implementation for that increment is incomplete → Read and run `sdlc-implement` (Stage 5).
     - If source implementation exists and tests / verification sign-off are incomplete → Read and run `sdlc-verify` (Stage 6).
   - Check Choice A: if `docs/engineering-design.md` exists and source implementation is incomplete → Read and run `sdlc-implement` (Stage 5); if source implementation exists and `docs/testing-strategy.md` or passing tests are missing → Read and run `sdlc-verify` (Stage 6).
6. **Backlog exists, no in-flight increment above, and Stage 4 Engineering Design is missing** (`docs/engineering-design.md` missing in Choice A, OR the next Choice B `inc-0Y-*.md` still shows `## Stage 4: Engineering Design (Pending)`) → Read and run `sdlc-design` (Stage 4).
7. **All planned Increments / tests pass, missing `docs/operations-runbook.md` or updated `README.md`** → Read and run `sdlc-operate` (Stage 7).
8. **All stages shipped and user brings a new feature (`F0X`), constraint shift, or bug** → Read and run `sdlc-change` (Day-2) — or `sdlc-architecture` / `sdlc-backlog` when adding a distinct new Choice B feature folder.

## Execution Rule
1. Read all locked upstream artifacts from disk first (including `open-questions.md` if present) so this chat window inherits full project context.
2. Locate the target `sdlc-*` skill in your active skills directory, announce the detected **Stage + Skill** and active collaboration mode (`Guided Co-Design` by default, or `Express` if the user passed `express`) in one crisp sentence, then follow the target `SKILL.md` procedure directly.
