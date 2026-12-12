---
name: sdlc-design-canvas
description: >-
  Use manually to project a Stage 4 design, implemented increment, or PR diff
  onto an interactive HTML or Obsidian JSON Canvas 1.0 learning canvas separating
  conceptual layers from repo folders. Not for UML 2 diagrams.
disable-model-invocation: true
user-invocable: true
---

# SDLC Visual Companion: Design & Engineering Canvas (`sdlc-design-canvas`)

## Core Purpose
Cut cognitive load during Stage 4 (`sdlc-design`), Stage 5 (`sdlc-implement`), and PR reviews. Project one SDLC increment or diff onto an interactive **mental-model learning canvas** that separates conceptual layers (**WHY**) from a toggleable repo folder scaffold (**WHERE**). Filter **Design** contracts vs. **Engineering** plumbing, trace end-to-end flows, and inspect **What Breaks Without It?** notes beside code snippets.

---

## Distinct Role vs. `sdlc-uml-components`

| Visual Companion | Owns | Do Not Use For |
| :--- | :--- | :--- |
| **`sdlc-design-canvas`** *(This Skill)* | Mental-model comprehension: Conceptual Layers vs. toggleable **Repo Folder Scaffold**, `Design` vs. `Engineering` filter, **End-to-End Flow Tracer**, Productive Failure notes, projected/real code snippets (`html`, `obsidian`). | Formal UML 2 Lollipop/Socket notation, Trust/Secret walls, DB-Tx halos, or PlantUML exports. |
| **`sdlc-uml-components`** *(Sibling Skill)* | Formal UML 2.5 Component Diagrams: Provided (`—o`) / Required (`—C`) / Assembly connectors, Ports, Trust & Tx overlays, Live-vs-Fake snap-swap (`svg-html`, `plantuml`, `markdown`). | Repo folder trees, Design-vs-Engineering filters, or step-by-step flow narratives. |

---

## Hard Engineering Locks
- **Manual-Only & Strictly Read-Only on App Code:** Never edit application source files or locked SDLC specs. Read upstream artifacts and write only the requested visual canvas file (`.html` or `.canvas`).
- **Separate WHY From WHERE:** Group the center canvas strictly by **conceptual architectural layers**—never by disk directory paths. Keep the **Repo Folder Scaffold** in a toggleable left panel synced 1-to-1 with the canvas.
- **Concrete Grounding Only:** Map every node to an observed file/symbol or an explicitly tagged `projected` piece from Stage 4 design docs (`docs/engineering-design.md` or `docs/features/F0X/inc-0Y-*.md`).
- **Zero External CDNs & 100% Portable:** Use zero external scripts, stylesheets, or web fonts. Support standalone offline Light/Dark viewing and host side-pane theming from one unified CSS token sheet.
- **Deterministic Validation Gate:** Resolve `scripts/validate_canvas.py` relative to this skill's own installed directory (`<skill-dir>/scripts/validate_canvas.py`) and run `python <skill-dir>/scripts/validate_canvas.py <output-file> --strict` (or `python3`) before finishing; fix every error until exit code `0`.

---

## Upstream Context Recovery (Fresh Chat Safe)
1. Read locked upstream SDLC artifacts from disk first: `architecture.md`, workspace agent instructions (e.g., `AGENTS.md`), relevant ADRs (`docs/adr/`), and the target Stage 4 design (`docs/engineering-design.md` or `docs/features/F0X/inc-0Y-*.md`) or PR diff/code scope.
2. Load bundled references progressively as needed:
   - [`references/component-and-seam-taxonomy.md`](./references/component-and-seam-taxonomy.md) — `Design` vs. `Engineering` rubric, 4 architecture layouts, seam criteria, and failure-note rules *(Steps 1–3)*.
   - [`references/html-canvas-blueprint.md`](./references/html-canvas-blueprint.md) — Zero-CDN dual-theme CSS, embedded JSON schema, focused SVG connector overlay, and safe HTML escaping *(Step 5 `html`)*.
   - [`references/obsidian-json-canvas-spec.md`](./references/obsidian-json-canvas-spec.md) — Strict JSON Canvas 1.0 schema, z-index ordering, and non-overlapping coordinate math for `6–18` nodes *(Step 5 `obsidian`)*.
   - `python <skill-dir>/scripts/validate_canvas.py --help` — Deterministic integrity validator located inside this skill's `scripts/` directory *(Step 5; use `python3` if `python` is unavailable)*.

---

## Scope & Renderer Options

| Axis | Options | Default |
| :--- | :--- | :--- |
| **Input Scope** | `spec` *(Stage 4 pre-code)* · `diff` *(PR/commit changes)* · `code` *(implemented increment)* | Auto-detect from target |
| **Output Format** | `html` *(zero-CDN interactive explorer)* · `obsidian` *(strict JSON Canvas 1.0 `.canvas`)* | `html` |

---

## Five-Step Protocol

1. **Map Native Conceptual Layers:** Match the host app's real architectural containers (A-Frame, Clean/Hexagonal, Layered/MVC, or Automation/Scripts). Never mirror disk directory trees in the center canvas.
2. **Extract `6–16` Pieces (Hard Max `18`) & Tag `Design` vs. `Engineering`:**
   - **`Design` *(Dashed Border)*:** Interfaces, DTOs, config records, domain constants, pure rules, entity/schema contracts (*WHAT must exist*).
   - **`Engineering` *(Solid Border)*:** HTTP/SDK clients, token caches, DB context/migrations, fakes, DI wiring, query/job services, endpoints, UI screens (*HOW it runs*).
   - Tag each piece's input status (`projected`, `added`, `modified`, or `existing`) and sync every piece 1-to-1 into the Left Repo Folder Scaffold.
3. **Wire Puzzle-Piece Seams, Failure Notes & Code Previews:**
   - Record symmetric `plugsFrom` and `plugsTo` node IDs, **Why It Exists**, **What Breaks Without It?** (one concrete trigger and observable failure), and an `8–22` line real or projected code snippet.
   - Promote the `2–4` key inter-layer contracts into clickable `🧩` seam pills between rows.
4. **Build `1–3` End-to-End Flow Traces:** Define ordered node ID sequences with a matching 1-line narrative per step proving how a real request or background job crosses seams.
5. **Render & Deterministically Verify:**
   - **`html`:** Follow [`references/html-canvas-blueprint.md`](./references/html-canvas-blueprint.md). Embed the model inside `<script id="canvas-data" type="application/json">`, escape all rendered text, and include the toggleable focused SVG connector overlay.
   - **`obsidian`:** Follow [`references/obsidian-json-canvas-spec.md`](./references/obsidian-json-canvas-spec.md). Emit all `group` nodes before child `text` cards using deterministic non-overlapping coordinates.
   - Run `python <skill-dir>/scripts/validate_canvas.py <output-path> --strict` (or `python3`, resolving `<skill-dir>` from this skill's installed path) and resolve all reported errors until exit code `0`.

---

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Comprehension or Reliability | Required Action |
| :--- | :--- | :--- |
| *"Group center canvas boxes by repo folders."* | Collapses WHY into WHERE and hides architectural layering. | Group center by conceptual layers; keep disk paths in the toggleable Left Folder Scaffold. |
| *"Load Tailwind or icon fonts from a CDN."* | Fails offline and behind corporate firewalls. | Embed zero-CDN vanilla CSS using the unified offline + host token sheet. |
| *"Skip `validate_canvas.py` because the output looks valid."* | Dangling IDs, z-index inversions, or overlapping Obsidian groups fail silently. | Always run `python <skill-dir>/scripts/validate_canvas.py <output> --strict` to exit code `0`. |
| *"Write 'harder to maintain' for breakage notes."* | Gives readers zero actionable failure intuition. | Name the exact silent bug, outage, secret leak, or blank screen and its trigger. |
| *"Add UML Lollipops/Sockets or Trust/Tx halos here."* | Blurs visual companion roles and spikes cognitive load. | Route formal UML 2 interface, trust, and transaction diagrams to `sdlc-uml-components`. |
