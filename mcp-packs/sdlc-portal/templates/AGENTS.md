# AGENTS.md — Repository Guardrails

## Project Summary & Stack
<!-- Purpose: 2-4 bullets stating what this repo builds, language/runtime version, and test runner. -->
- **Project:** `<ProjectName>`
- **Language / Runtime:** `<e.g., PowerShell 7.4+ | .NET 10 / C# 14 | Python 3.12+>`
- **Test Framework:** `<e.g., Pester 5 | xUnit | pytest>`

## Architecture & Dependency Rules
<!-- Purpose: Hard dependency rules AI agents must never violate when editing code. -->
- **Macro Pattern:** `<e.g., Macro A-Frame + Selective Adapter Interfaces>`
- **`Core / Policy`:** Pure deterministic rules, validations, and calculations operating on plain `Data Models`. **Zero I/O, zero vendor SDK types, zero live wall-clock calls, zero infrastructure interfaces.**
- **`Adapter`:** Thin, stateless wrappers around external APIs, databases, files, or SDKs. Translates vendor types into plain `Data Models`. **Zero business decisions.**
- **`Coordinator`:** Thin workflow handlers (`Load via Adapter -> Decide via Core / Policy -> Act via Adapter`). Move growing business `if/else` checks down into `Core / Policy`.

## Doc & Source Map
<!-- Purpose: Single lookup table telling humans and AI where every artifact belongs. -->
| Artifact | Path |
| :--- | :--- |
| Product vision, scope & success metrics | `docs/product.md` |
| System architecture, boundaries & vendor facts | `docs/architecture.md` |
| Risk-ordered feature backlog & global rules | `docs/features/00-backlog.md` |
| Per-feature acceptance spec (Stage 3 — What) | `docs/features/F0X-<slug>/feature-overview.md` |
| Per-feature technical design (Stage 4 — How) | `docs/features/F0X-<slug>/engineering-design.md` |
| Source code (`Coordinator`, `Core`, `Adapters`) | `<src/ or module folders>` |
| Automated unit & flow tests | `<tests/>` |

## Working Style for Coding Agents
<!-- Purpose: Pace, slice size, and verification expectations before claiming completion. -->
- Never invent code before Stage 3 (`feature-overview.md`) and Stage 4 (`engineering-design.md`) are locked for the active slice.
- Deliver small, verifiable vertical slices one feature/increment at a time.
- Run automated tests and confirm passing output before claiming a task is complete.
