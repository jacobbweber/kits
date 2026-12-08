---
name: sdlc-portal
description: Scaffolds, drafts, reviews, captures spike facts, and verifies stage-gate readiness for software projects governed by the Guided SDLC Doc Portal (`open_sdlc_portal`, `sdlc_scaffold_project`, `sdlc_post_guidance_card`, `sdlc_stage_gate_check`). Activate whenever initializing project docs, proposing 3 starter drafts for blank sections, capturing external API/cmdlet spike findings, auditing SDLC docs for gaps or boundary leaks, or checking Stage 5 implementation readiness.
---

# Guided SDLC Doc Portal Skill (`sdlc-portal`)

Operate repositories governed by the **5-Stage Guided SDLC Doc Portal** so humans can steer, adopt, append, and tweak bite-sized `##` sections visually in the Antigravity Side-Pane / Full-Page Portal while plain Git-tracked Markdown files remain the single source of truth.

---

## 1. Non-Negotiable Document & Header Contract

The Portal slices each Markdown file into focused views by its exact `##` headings. **Never rename, delete, or reorder these governed `##` headings** when scaffolding or updating project docs:

1. **`AGENTS.md` (Repository Guardrails):**
   - `## Project Summary & Stack`
   - `## Architecture & Dependency Rules`
   - `## Doc & Source Map`
   - `## Working Style for Coding Agents`
2. **`docs/product.md` (Stage 1 — Product `What`):**
   - `## Goal & Target Users`
   - `## Problem Statement`
   - `## Scope Boundaries (In Scope vs. Out of Scope)`
   - `## Success Measures`
3. **`docs/architecture.md` (Stage 2 — System Architecture):**
   - `## Macro Architecture & Layer Rules` *(includes `flowchart TD` Mermaid diagram + 4-block table)*
   - `## Project Folder & Boundary Map`
   - `## Abstraction & Testing Strategy`
   - `## Error Handling & Observability`
   - `## Verified External System Facts`
4. **`docs/features/00-backlog.md` (Stage 2 — Risk-Ordered Backlog):**
   - `## Feature Slice Order (Risk-Ordered)` *(includes `flowchart LR` risk pipeline + table)*
   - `## Core Use Cases`
   - `## Locked Global Product Rules`
5. **`docs/features/FXX-<slug>/feature-overview.md` (Stage 3 — Feature `What`):**
   - `## User Story & Intent`
   - `## Acceptance Criteria (Given / When / Then)`
   - `## Feature Scope & Guardrails`
   - `## Open Questions & Locked Decisions`
   - *Rule:* Keep Stages 1–3 **100% architecture-agnostic** (zero file paths, class names, SQL column names, or vendor SDK/cmdlet syntax).
6. **`docs/features/FXX-<slug>/engineering-design.md` (Stage 4 — Feature `How`):**
   - `## Component Blueprint` *(includes `flowchart TD` A-Frame/Hexagonal Mermaid diagram)*
   - `## 1. Core / Policy Rules` *(Inside-Out Step 1: pure deterministic logic, 0 I/O)*
   - `## 2. Data Models` *(Inside-Out Step 2: plain vendor-free contracts)*
   - `## 3. Adapters & External Contracts` *(Inside-Out Step 3: external calls + selective Interface decision)*
   - `## 4. Coordinator & File Plan` *(Inside-Out Step 4: chronological `Load -> Decide -> Act` + exact files)*
   - `## 5. Error Taxonomy & Verification Gate`

---

## 2. Driving the MCP App & 3-Option AI Cards (`sdlc-portal` MCP Tools)

Whenever `sdlc-portal` MCP tools (`open_sdlc_portal`, `sdlc_scaffold_project`, `sdlc_post_guidance_card`, `sdlc_stage_gate_check`) are available, prefer driving the live Portal directly instead of dumping huge walls of Markdown into chat:

1. **Initialize a Repo (`sdlc_scaffold_project`):**
   - Call `sdlc_scaffold_project(project_path="/abs/path/to/repo", project_name="...", first_feature_slug="...")` to create missing governed `.md` files and `docs/.sdlc-reviews.json` without overwriting existing files, then call `open_sdlc_portal(project_path="/abs/path/to/repo")` so the Side Pane opens live.
2. **Post 3-Option Guidance Cards (`sdlc_post_guidance_card`):**
   - Every card **MUST include `options` of length 3** with exactly one `"recommended": true` default prefixed `(Recommended)`:
     - **`card_type="draft"` (`mode="replace"`):** When the user shares a rough idea for a blank or early section, post 3 differently scoped proposals (`(Recommended) Option A — Minimal v1`, `Option B — Standard`, `Option C — Strict`) so the user actively selects scope via 1-click **Adopt** or **Tweak**.
     - **`card_type="review"` (`mode="replace"`):** When auditing docs for vague words (*"gracefully"*, *"fast"*, *"etc."*), unresolved `[OPEN]` questions, Stage 1–3 implementation leaks, or Stage 4 boundary leaks (I/O in `Core / Policy`, raw vendor types in `Data Models`, unnecessary 1-to-1 local interfaces), post a 3-option fix card per finding.
     - **`card_type="spike_fact"` (`mode="append"`):** Immediately after running a terminal, API, SDK, or cmdlet spike, post an `append`-mode card targeting `docs/architecture.md` -> `Verified External System Facts` so clicking **Append** adds the verified quirk cleanly without overwriting existing bullets.
   - After posting cards, call `open_sdlc_portal(project_path=..., doc_path=..., section_heading=...)` to focus the open Side Pane directly on the section, and keep your chat summary concise (`<= 8` lines).

---

## 3. Pre-Stage-5 Implementation Gate (`sdlc_stage_gate_check`)

Before generating or modifying Stage 5 implementation code for feature `FXX`:

1. Call `sdlc_stage_gate_check(project_path="/abs/path/to/repo")` (or inspect the 4 checks directly on disk):
   - **Check 1 (Completeness):** `0` empty governed `##` sections.
   - **Check 2 (Decision Lock):** `0` unresolved `[OPEN]` tags.
   - **Check 3 (Stage 1–3 Purity):** `0` leaked file extensions (`.ps1`, `.cs`, `.py`, `.ts`), code folders (`private/`, `public/`), or vendor SDK/cmdlet syntax inside `product.md`, `00-backlog.md`, or `feature-overview.md`.
   - **Check 4 (Review Inbox Cleared):** `0` open `card_type="review"` blockers in `docs/.sdlc-reviews.json`.
2. If any check fails, post 3-option `review` or `draft` cards for the remaining items and let the human adopt or tweak them in the Portal first.
3. Once all 4 checks pass, implement **strictly** the files listed in `## 4. Coordinator & File Plan` and run every test in `## 5. Error Taxonomy & Verification Gate`.
