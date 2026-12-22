---
name: codespace
description: Queries deterministic repository topology, blast radius, coupling, boundary compliance, and prioritized diagnostics via the CodeSpace 2050 stdio MCP server (`codespace_get_overview`, `codespace_list_modules`, `codespace_get_module`, `codespace_get_blast_radius`, `codespace_get_coupling_and_boundaries`, `codespace_get_diagnostics`, `codespace_check_diff_health`, `codespace_propose_ghost_diff`, `codespace_get_ghost_diffs`, `codespace_clear_ghost_diff`, `codespace_get_overlay`, `codespace_upsert_overlay_note`, `codespace_clear_overlay`). Activate before editing shared modules, when pre-flighting refactors or new boundary-crossing modules, before committing multi-file changes, or when annotating domain intent in the isolated AI Semantic Overlay.
---

# CodeSpace 2050 MCP Skill (`codespace`)

Use CodeSpace's zero-dependency deterministic graph engine as an **architectural compiler and shared spatial map** alongside your normal code editor. Deterministic static analysis owns **structure**; optional AI commentary and `Ghost Diff` proposals stay strictly isolated outside the target repository (`~/.codespace/`).

---

## 1. When to Call Each Tool (Workflow Order)

1. **Orient Once (`codespace_get_overview`):**
   - Call `codespace_get_overview` at the start of work on an unfamiliar repo to learn real cluster IDs, module counts, language mix, seam summary, and diagnostic counts.
   - Never guess or invent cluster IDs, module IDs, or file paths — inspect real IDs via `codespace_list_modules` or `codespace_get_module`.
2. **Check Risk Before Editing (`codespace_get_blast_radius`):**
   - Before modifying a shared contract, helper, or hub module, call `codespace_get_blast_radius` on that target to see direct callers (`hop1`), transitive callers (`hop2`), and untested high-caller risks.
3. **Pre-Flight Refactors & New Boundary Modules (`codespace_propose_ghost_diff`):**
   - Before rewriting files for a refactor or adding a module that crosses layers, submit the proposed `add_nodes`, `add_edges`, and `remove_edges`.
   - Read the deterministic Before → After verdict (`Compliance`, `L1 Cluster Cycles`, `L2 Cycles`, `newViolations`, `resolvedViolations`).
   - If the verdict is `reject_recommended`, revise the proposal (typically by introducing a narrow `contract` interface) and re-run `codespace_propose_ghost_diff` **before editing disk files**.
   - Check `codespace_get_ghost_diffs` to honor the human reviewer's `approved` / `rejected` status and `humanDecisionNote`.
4. **Verify After Editing (`codespace_check_diff_health`):**
   - Before committing non-trivial multi-file changes, call `codespace_check_diff_health` (rescans disk by default).
   - Fix every `BLOCK` finding (new L1 cluster cycles, L2 `arch/core-imports-adapter` leaks, syntax/import errors) and address or explain any `WARN` findings (`god_module`, `untested_hub`, `graph/unwired-module`).
5. **Explain Domain Intent Only (`codespace_upsert_overlay_note`):**
   - Record only business intent, invariants, or architectural rationale that static ASTs cannot infer.
   - Overlay notes auto-mark `STALE` when the underlying file's SHA-256 content hash changes; use `codespace_clear_overlay` with `stale_only: true` to prune outdated notes.

---

## 2. Hard Boundaries & Safety Rules

- **Never treat overlay notes as structural truth:** Only deterministic scanner results define dependencies, cycles, and diagnostics.
- **Keep target repos clean:** Both AI Semantic Overlay (`~/.codespace/overlays/`) and Live Ghost Diff (`~/.codespace/ghost-diffs/`) persist outside the target repository.
- **Fix root causes, not alerts:** Do not suppress or bypass `arch/cluster-cycle`, `arch/core-imports-adapter`, or `graph/circular-dependency` findings with brittle workarounds.
- **Prefer real paths and minimal diffs:** When a `codespace_propose_ghost_diff` call returns an unknown-endpoint error, call `codespace_list_modules` to inspect exact paths rather than retrying guesses.
- **Read-only inspection when asked:** When auditing an external repo, use only read-only tools (`overview`, `list_modules`, `get_module`, `get_blast_radius`, `get_coupling_and_boundaries`, `get_diagnostics`, `check_diff_health`).
