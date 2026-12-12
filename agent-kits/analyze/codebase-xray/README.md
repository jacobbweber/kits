# Codebase X-Ray (`codebase-xray`)

A strictly **read-only brownfield software archaeology skill** that maps an unfamiliar or legacy repository before you touch a single line of code—combining **3-Layer Code Reading**, **C4 top-down mapping**, **Doc-vs-Code drift detection**, **End-to-End Packet Tracing**, and **Michael Feathers' Seams + Green/Yellow/Red Risk Zoning**.

---

## Why This Skill Exists

When you drop an AI coding agent straight into an existing enterprise repository, it behaves like a **"confident tourist"**: trusting outdated docs, copying retired patterns, or patching one file while breaking invisible tribal contracts.

`codebase-xray` enforces an **Explore-First, Zero-Edit** pass:
- **Code beats prose:** Verifies manifests, startup wiring, routes, migrations, and git history against `README.md` / `docs/` and calls out every contradiction.
- **Top-down C4 clarity:** Maps Context → Containers → Components before diving into code files.
- **Surrounding shape first:** Traces one real packet end-to-end and highlights exact existing reference files and test seams to copy safely.

---

## Three Scan Modes

| Mode | Hint | What You Get |
| :--- | :--- | :--- |
| **`overview`** *(Default)* | `overview` | 5-minute C4 mental map + **Doc-vs-Code Drift Table** + external dependencies + **Tribal Unknowns**. |
| **`trace`** | `trace <flow>` | Step-by-step trace of ONE real action across every layer with exact file paths, symbols, and hidden traps. |
| **`seam`** | `seam <target>` | Closest living reference feature to mirror, **Michael Feathers Seams** for offline testing, and **Green/Yellow/Red** risk zones. |

*(Add `save`—e.g., `overview save`—only when you want the agent to persist a durable `docs/ARCHAEOLOGY.md` for future sessions.)*

---

## Package Contents

```text
codebase-xray/
├── README.md                                  # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                   # Self-contained Agent Skill (Read-only lock, 3 modes, 4-step protocol)
├── references/
│   ├── archaeology-playbook.md                # 3-layer reading, C4 order, Doc-vs-Code drift probes, Feathers Seams & Risk Zoning
│   └── xray-report-templates.md               # Clean 75–90% STE templates for Overview, Trace, and Seam reports
└── examples/
    └── worked-scenarios.md                    # 3 brownfield scenarios (Drift Audit, Async Trace, Legacy Script Seams)
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `codebase-xray/` into `.agents/skills/codebase-xray/` (workspace) or `~/.agents/skills/codebase-xray/` (global).
- **VS Code / GitHub Copilot:**
  Copy `codebase-xray/` into `.github/skills/codebase-xray/`.
- **Claude Code / Cursor:**
  Copy `codebase-xray/` into `.claude/skills/codebase-xray/` or `.cursor/skills/codebase-xray/`.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/codebase-xray` (where slash skill invocation is supported) or paste directly into chat:

- **Day-1 Repo Onboarding (`overview`):**
  `"Use codebase-xray (overview) in read-only mode to map this repository's real C4 architecture and call out any drift between the docs and live code."`
- **Save Durable Repo Map (`overview save`):**
  `"Use codebase-xray (overview save) to audit live runtime wiring vs. docs and write the verified map to docs/ARCHAEOLOGY.md."`
- **Learn by Tracing One Flow (`trace`):**
  `"Use codebase-xray (trace) to trace a single request end-to-end with exact file paths and symbols: [describe user action, endpoint, or background job]."`
- **Before Adding a Feature or Refactoring (`seam`):**
  `"Use codebase-xray (seam) for [planned change]—show me the closest living feature pattern to mirror, offline test seams, and Green/Yellow/Red risk zones."`
