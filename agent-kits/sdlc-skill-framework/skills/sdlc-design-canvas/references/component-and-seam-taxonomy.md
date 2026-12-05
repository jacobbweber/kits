# Component, Layer & Seam Taxonomy (`sdlc-design-canvas`)

Read this reference during **Steps 1–3** to classify any architecture cleanly, maintain sharp separation from `sdlc-uml-components`, and write concrete Productive Failure notes.

---

## 1. Boundary vs. `sdlc-uml-components`

Use the right visual companion for the cognitive job at hand:

| Dimension | `sdlc-design-canvas` *(Mental-Model Learning)* | `sdlc-uml-components` *(Formal Architecture Contracts)* |
| :--- | :--- | :--- |
| **Primary Question** | *"What pieces make up this increment, why does each exist, how do they map to repo files, and how does a request move through them?"* | *"Which components provide vs. require formal interfaces, where are trust/secret/transaction boundaries, and how do providers swap?"* |
| **Repo Folder Mapping** | Yes — toggleable Left **Repo Folder Scaffold** linked 1-to-1 to conceptual cards. | Never — strictly folder-free logical subsystems. |
| **Primary Filter / Lens** | `Design` *(dashed)* vs. `Engineering` *(solid)* + **End-to-End Flow Tracer**. | `Live` vs. `Fake/Demo` Snap-Swap + `Trust`, `Tx/Proc`, `Payload`, `RO/RW` overlays. |
| **Code Depth** | `8–22` line real or projected code snippet per piece. | Exact interface/DTO/method contract signatures only. |
| **Output Formats** | Zero-CDN interactive `html` · Obsidian JSON Canvas 1.0 (`.canvas`). | Zero-CDN `svg-html` · PlantUML (`.puml`) · Markdown (`.md`). |

---

## 2. The Core Split: `Design` vs. `Engineering`

| Kind | Visual Style | Core Question | Concrete Examples Across Stacks |
| :--- | :--- | :--- | :--- |
| **`Design`** | Dashed border + cyan/chart-1 accent | **WHAT shape, contract, boundary, or pure rule must exist so pieces fit safely?** | Interfaces (`IClient`), DTOs, config records/schemas, domain constants/enums, pure validation & formatting rules, DB entity/table models, state machines, API request/response schemas. |
| **`Engineering`** | Solid border + green/chart-2 accent | **HOW does concrete runtime code, I/O, framework wiring, or UI fulfill those contracts?** | HTTP/SDK clients, token caches, ORM `DbContext` + SQL migrations, offline fakes/simulators, DI/factory wiring, server-paged query services, background job handlers, HTTP endpoints, UI pages. |

### Gray-Zone Tie-Breakers
- **ORM Entities vs. `DbContext`/Migrations:** Entity classes define the persisted data contract (`Design`). `DbContext` Fluent mappings, indexes, and DDL migrations execute database plumbing (`Engineering`).
- **Pure Rule Helpers vs. Application Services:** Zero-I/O deterministic functions (`PricingRules`, path formatters, URL builders) are `Design`. Services coordinating ORM queries, HTTP clients, and Core calls are `Engineering`.
- **Fake / Demo Clients:** A fake client is runnable test/demo plumbing (`Engineering`) that plugs into an interface seam (`Design`).

---

## 3. Adapting Layer Containers to Native Architecture

Never invent fake layers or copy another stack's names. Pick the closest native container layout:

| Architecture Style | Canvas Row Structure (`rows` in HTML / Bands in Obsidian) | Natural Puzzle-Piece Seams (`🧩`) |
| :--- | :--- | :--- |
| **A-Frame** *(.NET / Modular Monolith)* | Row 0 (`full`): `Web / Entry` → Row 1 (`full`): `Application / Crossbar` → Row 2 (`split`): `Core (Pure Logic)` \| `Infrastructure (External I/O)` | Output DTOs (`Web ↔ App`), Config Records (`Core ↔ Infra`), Client Interfaces (`Live ↔ Fake`), Entity Models |
| **Clean / Hexagonal** *(Java / Go / TS / Python)* | Row 0 (`full`): `Adapters In (HTTP / CLI / UI)` → Row 1 (`full`): `Use Cases / Application` → Row 2 (`full`): `Domain Core (Pure)` → Row 3 (`full`): `Adapters Out (DB / External APIs)` | Inbound/Outbound Port Interfaces, Request/Response DTOs, Domain Value Objects |
| **Layered / MVC** *(Web Apps)* | Row 0 (`full`): `UI / Routes / Controllers` → Row 1 (`full`): `Services / Business Logic` → Row 2 (`full`): `Data Access / External Clients` | API Request/Response Schemas, Service Contracts, ORM Models |
| **Automation / Scripts / CLI** *(PowerShell / Python / IaC)* | Row 0 (`full`): `Entrypoint / CLI / Controller` → Row 1 (`full`): `Public Orchestrators` → Row 2 (`split`): `Pure Evaluators & Contracts` \| `Private Adapters & Targets` | Typed Input Params, Normalized Records, Adapter Seams (Live / Dry-Run / Fake) |

---

## 4. Identifying True Puzzle-Piece Seams (`🧩`)
Promote `2–4` nodes into inter-layer **Seam Pills** sitting between rows when the node serves as:
1. **Substitution Seam:** Lets two implementations snap cleanly into one slot (e.g., Live HTTP client vs. Offline Fake/Demo client).
2. **Firewall Contract:** Stops internal DB entities, ORM types, or raw SDK payloads from leaking into UI or external APIs.
3. **Shared Immutable Shape:** A typed config record or domain contract defined once and consumed across two or more layers.

---

## 5. Input Scope & Node Status Badges

Tag each node's `status` honestly based on the input scope:

| Input Scope | Allowed Node `status` Values | Display Label |
| :--- | :--- | :--- |
| **`spec`** *(Stage 4 pre-code design)* | `projected` | `Projected` |
| **`diff`** *(PR or commit review)* | `added`, `modified`, `existing` | `Added` · `Modified` · `Existing` |
| **`code`** *(implemented increment)* | `existing` | `Existing` |

---

## 6. High-Signal "What Breaks Without This?" Rules (Productive Failure)
Every node's `breaks` field must trigger instant engineering intuition:
- **Ban vague clichés:** Never write *"harder to maintain"*, *"tighter coupling"*, *"bad practice"*, or *"violates clean architecture."*
- **State trigger + concrete failure:** Name the exact event (*"When a cluster hostname changes..."*, *"When a Viewer opens the page..."*, *"When two sync jobs overlap..."*) and the real failure (*"500 stored links break"*, *"Viewers see a blank screen"*, *"duplicate rows corrupt membership"*).
- **Keep crisp:** `1–2` active sentences (`≤ 25` words per sentence).

---

## 7. Right-Sizing & Graph Symmetry Rules
- **Card Count:** Target `8–14` component cards per increment (min `6`, hard max `18`). Combine tightly coupled mechanical pairs (e.g., `DbContext + EF Migration`, or two companion entity classes in one file) into one logical card when needed.
- **1-to-1 Folder Sync:** Every card in `nodes` must map to an entry in `folderGroups` so clicking any file in the Left Repo Folder Scaffold selects its exact conceptual card.
- **Bidirectional Wiring Symmetry:** Whenever node `A` lists `B` in `plugsTo`, node `B` must list `A` in `plugsFrom` (and vice versa). Both `validate_canvas.py --strict` and the interactive Inspector rely on symmetric wiring.
