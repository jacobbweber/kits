# UML 2.5 Lollipop, Socket & Gray-Area Notation (`sdlc-uml-components`)

Read this reference during **Steps 1–4** to enforce authentic UML 2.5 component semantics while surfacing the operational gray-area realities that classic diagrams hide.

---

## 1. Authentic UML 2.5 Core Symbols

| UML 2.5 Element | Visual Symbol | Plain-English Contract Meaning | Portable Example |
| :--- | :---: | :--- | :--- |
| **Component** | Rounded card with archetype icon + `«component»` + miniature UML 2 tab glyph | Modular, replaceable software unit with clear boundaries. | `«component» LiveProviderClient` |
| **Provided Interface *(Lollipop)*** | `───○` *(solid stem + hollow circle)* | **"I implement or expose this contract."** Any consumer expecting this shape can plug in. | `LiveProviderClient ───○ ISecretProviderClient` |
| **Required Interface *(Socket)*** | `───☾` *(solid stem + semicircular cup)* | **"I require this contract—I do not know or care which concrete provider fulfills it."** | `ClientFactory ───☾ ISecretProviderClient` |
| **Assembly Connector** | `───○☾───` *(lollipop cupped inside socket with clean gap)* | **Plug-and-play wiring** snapping a Provider's Lollipop into a Consumer's Socket. | `ClientFactory ──☾○── LiveProviderClient` |
| **Boundary Port** | Small square `[ ]` straddling a subsystem or component border | Named external interaction point isolating internal components from boundary protocols. | `[ GET /api/resources ]` on `Entry Surface` |
| **Delegation Connector** | `──▷ «delegate»` *(solid line + open arrow from outer port to internal part)* | **White-box forwarding:** an outer boundary port delegates incoming calls inward (or outgoing requirements outward). | `[ /api/resources ] ──▷ ResourceEndpoints` |
| **Direct Concrete Usage** | `- - -> «use»` *(dashed line + open V-arrow)* | Intentional dependency on a concrete class, pure static helper, or direct ORM context where no interface seam exists. | `CatalogService - - -> «use» PathRules` |
| **Seam Payload Chip** | Clickable pill riding directly on a connector (`«dto»`, `«record»`, `«config»`) | Immutable typed payload crossing a seam, firewalling internal entities from leaking across boundaries. | `«dto» ResourceSummaryDto` |

---

## 2. Four Non-Negotiable UML 2.5 Laws

1. **Never Invent Fake Interfaces Just to Draw Lollipops:**
   - If the architecture calls a pure static rule module or an ORM `DbContext` directly, draw a **dashed `- - -> «use»` dependency**—never a fabricated `IPathRules` lollipop.
   - Reserve **Lollipop & Socket (`○☾`)** strictly for genuine interfaces, service contracts, ports, and substitution seams (e.g., `ISecretProviderClient`, `IIntegrationClient`, `IApprovalGateway`, `ICatalogService`).
2. **Make Substitution Seams Unmistakable:**
   - Whenever multiple concrete components realize the **same Lollipop** (e.g., `LiveProviderClient ──○ IClient` and `FakeProviderClient ──○ IClient`), align them side by side targeting the **same shared Socket** so offline testing and local demo substitution are obvious at a glance.
3. **Enforce Dependency Direction Visibly:**
   - Pure `Core` components must never hold a Socket or `«use»` arrow pointing outward to `Infrastructure` or `Entry/Web`.
   - If an analyzed codebase violates dependency direction, render that offending connector in **high-contrast error red** with an explicit `⚠ Dependency Violation` badge instead of hiding it.
4. **Match Black-Box vs. White-Box Decomposition:**
   - Use **Assembly Connectors** between peer components.
   - Use **Boundary Ports (`[ ]`)** and **Delegation Connectors (`«delegate»`)** only where traffic enters or exits a composite subsystem perimeter (e.g., HTTP endpoints, auth gates, external databases, or SaaS APIs)—never clutter every internal box with redundant ports.

---

## 3. Visualizing the "Gray Area" Classic UML Hides

Classic UML 2 stops at static compile-time wiring. Modern engineering reviews fail in the operational seams *between* boxes. Layer these four operational cues cleanly without burying the Lollipop/Socket contracts:

### A. Trust & Security Perimeters (`Overlay: Trust & Secrets`)
- **Untrusted Ingress Zone:** Subtle warm-amber/rose dashed boundary enclosing external human browsers, CLI callers, or API clients *before* authentication and policy enforcement.
- **Auth / Trust Gate Enforcement:** Place an explicit `auth-gate` component or guarded boundary port where untrusted input converts into verified caller identity (e.g., OIDC cookie, JWT bearer, fallback route policy, user-subject extraction).
- **Secret-Scrub & Blocked-Path Walls:** Draw an explicit high-signal security barrier where secrets are either **blocked from access** (e.g., `Secret Data Paths Blocked`) or **scrubbed before leaving** (e.g., `Sanitized Errors Only — Zero Secret Leakage`).
- **Access Polarity Badges (`RO` vs. `RW`):** Tag every operational connector with a compact **`RO`** *(Read-Only)* or **`RW`** *(Read-Write / Mutating)* pill. In read-only increments, seeing all-`RO` badges proves zero external writes immediately.

### B. Transaction & Process Boundaries (`Overlay: Tx & Process`)
- **Database Transaction / Query Scope Halo:** Wrap database-facing components and the `database-schema` store in a subtle dashed emerald/cyan halo labeled `DB Query Scope (Read-Only)` or `ACID Transaction Scope`.
- **Out-of-Tx External I/O Halo:** Wrap external HTTP/SDK clients and external targets in a **strictly disjoint** halo labeled `External Network I/O (Outside DB Tx)`. Visually separating these halos enforces the cardinal reliability law: never hold an open database transaction across an external network call.
- **Process / Workload Boundary:** When an increment spans multiple deployable workloads (e.g., `Web Host` + `Background Worker`), enclose each workload in a subtle process frame so cross-process hops are unmistakable.
- **Sync vs. Async Wire Semantics:**
  - **Solid Wire:** Synchronous in-process call or sync request-response.
  - **Animated-Dashed Wire (`«async»`):** Durable asynchronous background job, queue hop, outbox poll, or pub/sub notification (respects `prefers-reduced-motion`).
  - **Dashed Open-Arrow (`«use»`):** Static compile-time / direct concrete helper or config reference.

### C. Typed Payload Chips on the Seam (`Overlay: Payload Chips`)
- Mount clickable rounded pills (`«dto»`, `«record»`, `«config»`, `«event»`) directly on the Assembly Connector or edge midpoint.
- Payload chips visually prove **firewall boundaries** (e.g., UI receives `«dto» ResourceSummaryDto`, never raw database entities or secret-bearing configs).

### D. Interactive Provider Snap-Swap (`svg-html` Mode)
- For every substitution seam with swappable implementations (e.g., `Live` vs. `Fake / Demo`), expose a top-bar **Provider Mode** toggle.
- Toggling swaps which provider's Lollipop (`—o`) visually engages inside the Socket (`—C`), dims the standby provider, and marks bypassed downstream live-network edges clearly (`Zero Network I/O`).

---

## 4. Writing High-Signal "What Breaks If Bypassed?" Notes

Every component, Lollipop/Socket seam, and security boundary must carry a concrete breakage note:
- **Ban vague clichés:** Never write *"tighter coupling"*, *"harder to maintain"*, or *"violates clean architecture."*
- **Name the concrete trigger and real failure:**
  - *Bad:* *"Bypassing `IClient` makes testing harder."*
  - *Good:* *"If `ClientFactory` instantiates `LiveProviderClient` directly, local Demo mode and CI tests hit live production APIs or crash without network credentials."*
  - *Good:* *"If `ResourceListUI` queries the live external cluster on page load instead of the local catalog DB, one external timeout breaks every user page view."*
- **Keep crisp:** 1–2 short active sentences (`≤ 25` words per sentence).

---

## 5. Right-Sizing & Readability Guardrails

- **Target Count:** `6–14` components per diagram (hard cap `18`). Scope one diagram to **one Increment** or **one Feature Context**.
- **The 30-Second Scan Rule:** A new engineer must identify the entry surface, trust gate, core seams, swappable providers, and read/write polarity within 30 seconds.
- **Zero Wire Spaghetti:** Arrange subsystems top-to-bottom (Entry → Coordination → Pure Core / Infrastructure Legs → External Targets) or clean left-to-right columns so arrows flow predictably without crossing.
- **Check Lollipop vs. Socket Polarity Twice:** The **circle (`○`)** ALWAYS attaches to the **Provider** (implementer); the **cup (`☾`)** ALWAYS attaches to the **Consumer** (caller).
