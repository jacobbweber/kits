# Component, Layer & Seam Taxonomy (`design-canvas`)

Read this reference during **Steps 1–3** to classify any architecture cleanly without forcing one language's structure onto another.

---

## 1. The Core Split: `Design` vs. `Engineering`

Use this sharp litmus test on every component node:

| Kind | Visual Style | Core Question It Answers | Concrete Examples Across Stacks |
| :--- | :--- | :--- | :--- |
| **`Design`** | Dashed border + accent badge | **WHAT shape, contract, boundary, or rule must exist so pieces fit safely?** | Interfaces (`IClient`), DTOs, config records/types, domain constants/enums, pure validation & business rules, DB table/entity schemas, state machine transitions, API request/response schemas. |
| **`Engineering`** | Solid border + secondary badge | **HOW does concrete runtime code, I/O, framework wiring, or UI fulfill those contracts?** | HTTP/SDK clients, token caches, EF `DbContext`/SQL migrations, fakes/simulators, DI/factory wiring, query & pagination services, background job handlers, controllers/endpoints, UI components/pages. |

> **Why this split reduces cognitive load:** Beginners often feel overwhelmed by 15 files in a PR because they look equally important. Filtering to **`Design Only`** reveals the 4–5 small contracts holding the entire feature together; flipping to **`Engineering Only`** shows the concrete plumbing snapped into those contracts.

---

## 2. Adapting Layer Containers to the Target Architecture

Never hardcode one architecture's layer names. Match the codebase's real structural style:

| Architecture Style | Top-to-Bottom Canvas Containers | Natural Puzzle-Piece Seams (`🧩`) |
| :--- | :--- | :--- |
| **A-Frame** *(.NET / Modular Monolith)* | `Web / Entry` → `Application (Crossbar)` → split bottom legs: `Core (Pure Logic)` \| `Infrastructure (I/O)` | Output DTOs (`Web ↔ App`), Config Records (`Core ↔ Infra`), Client Interfaces (`Live ↔ Fake`), DB Entities |
| **Clean / Hexagonal** *(Java / Go / TS)* | `Adapters In (HTTP/CLI)` → `Use Cases` → `Domain Core` → `Adapters Out (DB/API)` | Port Interfaces, Request/Response DTOs, Domain Value Objects |
| **Layered / MVC** *(Web Apps)* | `UI / Routes` → `Services` → `Data Access / External Clients` | API Schemas, Service Contracts, ORM Models |
| **Automation / Scripts** *(PowerShell / Python / IaC)* | `Entrypoint / Controller` → `Public Orchestrators` → `Pure Validation / Evaluators` \| `Private External Adapters` | Typed Input Params, Normalized Inventory Records, Adapter Seams (Dry-Run / Fake) |

---

## 3. Identifying True Puzzle-Piece Seams (`🧩`)
A component earns a **Seam Pill** between layer containers only when it satisfies at least one of these:
1. **Substitution Seam (UML Lollipop/Socket):** Lets two implementations swap cleanly (e.g., `LiveVaultClient` vs. `FakeVaultClient`, real DB vs. in-memory test double).
2. **Firewall Contract:** Stops internal persistence/SDK details from leaking across a trust or UI boundary (e.g., `SummaryDto` insulating UI from DB tables).
3. **Shared Data Shape:** A pure immutable record/schema produced by one layer and consumed by two or more downstream layers (e.g., `ManagementConfig`, `JobArgs`).

---

## 4. Writing High-Signal "What Breaks Without This?" Cards
Every node must include a **Productive Failure** breakage note obeying three rules:
- **Concrete, never vague:** Ban *"Code would be less maintainable."* State the real operational failure (*"Renaming one DB column breaks 6 UI screens and leaks internal columns over JSON"*).
- **Name the exact trigger:** *"When a cluster hostname changes..."*, *"When a Viewer signs in..."*, *"When a job crashes at step 3 and retries 60s later..."*.
- **Keep to 1–2 active sentences:** Fast to scan and impossible to forget.

---

## 5. Right-Sizing the Canvas (Node Budget)
- **Target:** `8–14` component cards per canvas (hard max `18`).
- If an increment or module has > 18 files, group tightly coupled mechanical helpers (e.g., `DbContext + Migration`, or `Entity A + Entity B`) into one logical card and list both file paths inside the inspector.
- Always map **1-to-1** between the **Left Repo Folder Scaffold** items and the **Center Canvas** cards so clicking either side highlights the exact counterpart.
