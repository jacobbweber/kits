# UML Components (`uml-components`)

A standalone, manual-only (`disable-model-invocation: true`), progressive-disclosure **Agent Skill** that generates authentic **UML 2.5 Component Diagrams ("Lollipop & Socket")** upgraded with inline SVG archetype icons, trust/transaction overlays, typed seam payloads, and interactive Live-vs-Fake provider snap-swap.

*(For conceptual mental-model layers, repo folder scaffolding, and step-by-step flow tracing, use sibling skill [`design-canvas`](../design-canvas/README.md).)*

---

## Why This Skill Exists

Standard boxes-and-arrows diagrams flatten real architectural contracts—hiding which component **provides** an interface versus **consumes** it, where trust/secret boundaries sit, and which parts run inside a database transaction versus an external network call.

`uml-components` enforces authentic UML 2.5 semantics grounded in observed code or design specs:
- **Lollipop & Socket Contracts:** Separates **Provider (`—o`)**, **Consumer (`—C`)**, **Assembly (`—o(—`)**, and **Boundary Ports (`[ ]`)**, while keeping honest direct calls as dashed `- - -> «use»` arrows.
- **Visible Dependency Direction:** Flags any inward-outward dependency violation where pure domain core points outward to infrastructure or entry surfaces.
- **Gray-Area Operational Overlays:** Renders toggleable **Trust & Security** perimeters (`RO` / `RW`, secret barriers) and **Transaction / Process** halos (sync vs. async durable worker wires).
- **Live-vs-Fake Substitution Seams:** Aligns swappable implementations against the same Socket seam with concrete **"What Breaks If Bypassed?"** notes.

---

## Three Output Renderers

| Format | Hint | Best For |
| :--- | :--- | :--- |
| **Interactive SVG/HTML** *(Default)* | `svg-html` *(or `html`, `svg`)* | Zero-CDN standalone HTML with inline `<symbol>` archetype icons, geometric Lollipop/Socket seams, clickable `«dto»` payload chips, toggleable Trust/Tx overlays, and Live-vs-Fake snap-swap. |
| **PlantUML** | `plantuml` *(or `puml`)* | Authentic UML 2.5 PlantUML (`skinparam componentStyle uml2`, `interface`, `portin`/`portout`, trust frames, `RO`/`RW` labels) for IDE previews and Git docs. |
| **Markdown** | `markdown` *(or `md`)* | Git-native Provided/Required Contract Matrix, Gray-Area Operational Matrix, and Mermaid structural overview for PRs and repos without PlantUML. |

---

## Package Contents

```text
uml-components/
├── README.md                                  # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                   # Self-contained manual-only Agent Skill (3 renderers, 5-step protocol)
└── references/
    ├── svg-icon-and-layout-spec.md            # Inline SVG archetype icons, Lollipop/Socket geometry, orthogonal routing
    ├── uml2-lollipop-socket-notation.md       # UML 2.5 symbols, dependency laws, gray-area overlays, breakage rules
    └── uml2-render-templates.md               # Zero-CDN HTML/SVG schema, PlantUML templates & Markdown matrices
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `uml-components/` into `.agents/skills/uml-components/` (workspace) or `~/.agents/skills/uml-components/` (global).
- **VS Code / GitHub Copilot:**
  Copy `uml-components/` into `.github/skills/uml-components/`.
- **Claude Code / Cursor:**
  Copy `uml-components/` into `.claude/skills/uml-components/` or `.cursor/skills/uml-components/`.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/uml-components` or paste directly into chat:

- **Interactive SVG/HTML Component Seam Map (`svg-html`):**
  `"Use uml-components (svg-html) on docs/slices/slice-01-<slug>.md to generate a UML 2.5 Lollipop & Socket diagram showing provided/required interfaces, trust walls, transaction halos, and Live-vs-Fake seams."`
- **PlantUML Export for Git Docs (`plantuml`):**
  `"Use uml-components (plantuml) on src/ to emit a UML 2.5 PlantUML diagram with boundary ports, RO/RW labels, and honest <<use>> dependencies."`
- **PR Contract Matrix (`markdown`):**
  `"Use uml-components (markdown) on this module to produce a Provided/Required Contract Matrix and Gray-Area Operational Matrix."`
