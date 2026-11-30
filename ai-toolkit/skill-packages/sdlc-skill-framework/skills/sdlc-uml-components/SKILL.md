---
name: sdlc-uml-components
description: >-
  Modernized UML 2.5 Component Diagram generator combining authentic Lollipop
  (Provided) and Socket (Required) contract notation with inline archetype
  iconography, trust and transaction overlays, typed seam payloads, and
  interactive Live-vs-Fake provider snap-swap. Use when mapping components,
  ports, provided or required interfaces, assembly connectors, substitution
  seams, or gray-area operational boundaries for an SDLC architecture or
  increment in SVG/HTML, PlantUML, or Markdown.
disable-model-invocation: true
user-invocable: true
---

# SDLC Visual Companion: Modern UML 2 Component Diagram (`sdlc-uml-components`)

## Core Purpose
Generate an authentic **UML 2.5 Component Diagram ("Lollipop & Socket")** upgraded with modern visual clarity. Pair exact **Provided (`—o`)**, **Required (`—C`)**, **Assembly (`—o(—`)**, and **Port** contracts with inline SVG archetype icons, **gray-area operational overlays** (trust walls, secret barriers, transaction halos, sync vs. async wires, seam payload chips), and interactive **Live-vs-Fake provider snap-swap**.

---

## Hard Engineering Locks
- **Manual-Only & Strictly Read-Only on App Code:** Never edit application source code or locked SDLC documents. Read upstream artifacts and write only the requested UML 2 diagram file.
- **Authentic UML 2.5 Semantics Only:** Never draw random arrow soup. Every interface contract must separate **Provider (`—o` Lollipop)** from **Consumer (`—C` Socket)** at an **Assembly Connector (`—o(—`)**. Never invent fake interfaces for intentional direct calls—use dashed `- - -> «use»` arrows honestly.
- **Visible Dependency Direction:** Pure domain core components must never point outward to infrastructure or entry surfaces. Flag any architectural dependency violation in red.
- **Folder-Free Logical Subsystems:** Group `«component»` nodes by logical subsystem or layer—never by repository directory paths.
- **Concrete Grounding Only:** Ground every component, interface, payload, trust wall, and transaction boundary in observed code or locked Stage 2/4 specifications.
- **Zero External CDNs & 100% Portable:** Embed all SVG icons inline via `<defs><symbol>` and use zero external scripts or stylesheets. Support standalone offline Light/Dark viewing and host-themed side-pane rendering from the same file.

---

## Upstream Context Recovery (Fresh Chat Safe)
1. Read locked SDLC artifacts from disk first: `architecture.md`, workspace agent instructions (e.g., `AGENTS.md`), relevant ADRs (`docs/adr/`), and the target Stage 4 design (`docs/engineering-design.md` or `docs/features/F0X/inc-0Y-*.md`) or source scope.
2. Load bundled references progressively as needed:
   - [`references/uml2-lollipop-socket-notation.md`](./references/uml2-lollipop-socket-notation.md) — UML 2.5 symbols, laws, gray-area overlays, and breakage-note rules *(Steps 1–4)*.
   - [`references/svg-icon-and-layout-spec.md`](./references/svg-icon-and-layout-spec.md) — Inline SVG archetype icon `<symbol>` library, exact Lollipop/Socket arc geometry, snap-swap animation, and orthogonal routing *(Step 5 `svg-html`)*.
   - [`references/uml2-render-templates.md`](./references/uml2-render-templates.md) — Data schemas, zero-CDN dual theming, PlantUML templates, and Markdown matrices *(Step 5 all renderers)*.

---

## Three Output Renderers

| Format | Hint | Best For |
| :--- | :--- | :--- |
| **`svg-html`** *(Default)* | `html` or `svg` | Interactive zero-CDN standalone HTML with inline SVG archetype icons, geometric Lollipop/Socket seams, clickable `«dto»` payload chips, toggleable Trust/Tx overlays, Live-vs-Fake snap-swap, and a Contract Inspector. |
| **`plantuml`** | `puml` or `plantuml` | Authentic UML 2.5 PlantUML (`skinparam componentStyle uml2`, `interface` + `--`/`--(`, `portin`/`portout`, trust frames, `RO`/`RW` labels) for IDE previews and Git docs. |
| **`markdown`** | `md` or `markdown` | Git-native Provided/Required Contract Matrix, Gray-Area Operational Matrix, and Mermaid structural overview for PRs and repos without PlantUML. |

---

## Five-Step Modeling Protocol

1. **Map Logical Components, Archetypes & Boundary Ports:**
   - Extract `6–14` concrete `«component»` units (hard max `18`) grouped into logical `«subsystem»` bands—never repo folders.
   - Assign each component a distinct archetype icon (`ui-surface`, `http-port`, `auth-gate`, `pure-core`, `service-coordinator`, `database-schema`, `secret-store`, `async-worker`, `external-client`, `fake-simulator`, `factory-router`, or `actor`) instead of uniform gray boxes or stick figures.
   - Place Boundary Ports (`[ ]`) on external ingress or egress edges (e.g., `/api/...`, `PostgreSQL`, `External API`).

2. **Wire Lollipops, Sockets & Seam Payload Chips:**
   - Map every real interface seam explicitly: **Provider (`—o` Lollipop)** snapping into **Consumer (`—C` Socket)** via an **Assembly Connector (`—o(—`)**.
   - Place clickable typed **Payload Chips** (`«dto»`, `«record»`, `«config»`, `«event»`) directly on each seam connector.
   - Represent intentional minimal-abstraction concrete dependencies (such as pure static rules or direct ORM contexts) honestly as dashed `- - -> «use»` arrows.

3. **Overlay Gray-Area Operational Realities:**
   - **Trust & Security Perimeters:** Draw subtle boundary walls showing untrusted ingress, auth/policy gates, secret-scrub or blocked-path barriers, and `RO` (Read-Only) vs. `RW` (Write) badges on operational connectors.
   - **Transaction & Process Boundaries:** Add distinct halos separating database query/transaction scopes from out-of-transaction external I/O and separate worker processes. Use **solid wires** for sync calls and **animated-dashed wires** for durable async background jobs.

4. **Capture Substitution Seams & Failure Consequences:**
   - Align swappable providers (e.g., Live vs. Fake/Demo) side by side targeting the same Socket seam.
   - Record exact method/record signatures, runtime guardrails (such as blocking demo fakes outside Development), and one concrete **"What Breaks If Bypassed?"** note per seam and component.

5. **Render & Self-Verify:**
   - Follow [`references/uml2-render-templates.md`](./references/uml2-render-templates.md) and [`references/svg-icon-and-layout-spec.md`](./references/svg-icon-and-layout-spec.md) for the chosen renderer.
   - Verify before finishing: zero broken SVG/PlantUML identifiers, exact Lollipop/Socket and `«use»` arrow directions (pure Core never points outward), conservative text-width padding with zero wire collisions, HTML-escaped code blocks, accurate signatures matching source/spec, and readable Light + Dark themes.

---

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Trust | Required Action |
| :--- | :--- | :--- |
| *"Invent `IRules` so every arrow becomes a lollipop."* | Lies about the real codebase and adds speculative noise. | Use dashed `- - -> «use»` for genuine concrete calls. |
| *"Use plain uniform boxes instead of archetype icons."* | Flattens visual hierarchy; hides databases, gates, and fakes. | Use the inline `<symbol>` icons in `svg-icon-and-layout-spec.md`. |
| *"Load Tailwind or icon packs from a CDN for speed."* | Fails offline, breaks behind corporate firewalls, and leaks deps. | Embed zero-CDN inline SVG `<defs>` and vanilla CSS variables. |
| *"Skip trust walls and transaction halos to keep it simple."* | Hides secret-leak risks and DB-tx-over-HTTP outages. | Render them as clean toggleable overlays (`Trust`, `Tx/Proc`). |
| *"Write 'harder to maintain' for breakage notes."* | Gives engineers zero actionable failure signal. | Name the exact outage, secret leak, stale URL, or scope leak. |
