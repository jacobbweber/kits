# Design Canvas (`design-canvas`)

A standalone, manual-only (`disable-model-invocation: true`), progressive-disclosure **Agent Skill** that turns any slice design spec, PR diff, or existing codebase module into an **interactive visual canvas**—separating **conceptual layers (WHY pieces exist & HOW contracts snap together)** from **repository folders (WHERE files sit on disk)**, backed by deterministic validation (`scripts/validate_canvas.py --strict`).

*(For formal UML 2.5 Lollipop & Socket component diagrams, Trust/Tx overlays, and PlantUML output, use sibling skill [`uml-components`](../uml-components/README.md).)*

---

## Why This Skill Exists

Reading a 15-file PR diff or digging through nested repository folders forces your brain to think about **directory scaffolding** instead of **software design**.

`design-canvas` builds an interactive UML/C4-inspired visual map tailored for rapid understanding:
- **Conceptual Layers First, Folders Optional:** Groups components by real architectural role (`Entry`, `Coordination`, `Pure Logic`, `External I/O`) with a toggleable left-hand **Repo Folder Scaffold** column.
- **`Design` vs. `Engineering` Filter:** Visually separates dashed-border **Design** pieces (contracts, interfaces, DTOs, schemas, pure rules) from solid-border **Engineering** pieces (HTTP clients, migrations, DI wiring, UI).
- **Puzzle-Piece Seams (`🧩`):** Highlights exact contracts connecting layers with clickable Upstream/Downstream links and real/projected code previews.
- **Productive Failure Per Piece:** Every component explains **what concretely breaks if you skip or delete it**.
- **Interactive Flow Tracing:** Watch 1–3 real end-to-end journeys step across layers in numbered order.

---

## Two Output Renderers

| Format | Hint | Best For |
| :--- | :--- | :--- |
| **Interactive HTML** *(Default)* | `html` | Clicking seams, filtering `Design` vs. `Engineering`, toggling folders, tracing flows, and inspecting code snippets. Emits zero-CDN offline HTML (works in Chrome/Edge/VS Code anywhere) or native themed side-pane HTML inside Antigravity. |
| **Obsidian Canvas** | `obsidian` | Generates a valid **JSON Canvas 1.0 (`.canvas`)** file with color-coded layer groups, `[Design]`/`[Eng]` cards, and labeled seam edges you can pan, zoom, and annotate in Obsidian. |

---

## Package Contents

```text
design-canvas/
├── README.md                                  # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                   # Self-contained manual-only Agent Skill (3 scopes, 2 renderers, 5-step protocol)
├── references/
│   ├── component-and-seam-taxonomy.md         # Design vs. Engineering test, Architecture Layer presets, Seam & Breakage rules
│   ├── html-canvas-blueprint.md               # NODES/FLOWS schema, Standalone offline vs. Antigravity theming, 6 interactive checks
│   └── obsidian-json-canvas-spec.md           # JSON Canvas 1.0 schema, Obsidian colors, deterministic non-overlapping grid layout
├── scripts/
│   └── validate_canvas.py                     # Deterministic validator (--strict) for .canvas and .html outputs
└── examples/
    └── worked-scenarios.md                    # 3 scenarios (Pre-Code Spec, PR Diff Review, Obsidian .canvas Export)
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `design-canvas/` into `.agents/skills/design-canvas/` (workspace) or `~/.agents/skills/design-canvas/` (global).
- **VS Code / GitHub Copilot:**
  Copy `design-canvas/` into `.github/skills/design-canvas/`.
- **Claude Code / Cursor:**
  Copy `design-canvas/` into `.claude/skills/design-canvas/` or `.cursor/skills/design-canvas/`.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/design-canvas` or paste directly into chat:

- **Before Coding a Hardened Slice (`html`, `spec`):**
  `"Use design-canvas (html, spec) on docs/slices/slice-01-<slug>.md to project the component pieces, Design vs. Engineering contracts, puzzle-piece seams, breakage failure modes, and end-to-end flows before we write code."`
- **Visual PR / Diff Review (`html`, `diff`):**
  `"Use design-canvas (html, diff) to map everything changed in this PR by conceptual layer so I can review contracts separately from implementation plumbing."`
- **Export for Obsidian Study Board (`obsidian`, `code`):**
  `"Use design-canvas (obsidian, code) on src/BillingService/ to generate a valid JSON Canvas 1.0 (.canvas) board with layer groups and labeled seam edges."`
