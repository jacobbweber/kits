# Macro Architecture: [System Name]

| Metadata | Value |
| :--- | :--- |
| **System** | `[project-slug]` |
| **Structural Style** | [e.g., A-Frame | Hexagonal | Layered] |
| **Runtime & Language** | [Language, Runtime, Execution Host] |
| **State & Secret Boundary** | [Where state persists and where secrets/auth live] |

---

## 1. System Context & Fixed Constraints
[1 short paragraph stating where the system runs, external systems it touches, and environment rules that cannot change.]

## 2. Structural Roles (4 Fixed Responsibilities)

Map these logical responsibilities to the native folders of your chosen language (or existing host app):

1. **Data Model:** Plain typed inputs, outputs, and domain state shapes crossing boundaries.
2. **Core / Policy:** Pure business rules and validation invariants with **zero direct external I/O**.
3. **Adapter:** Thin boundaries wrapping external APIs, databases, files, or SDKs so pure rules test offline.
4. **Coordinator:** Entry sequencing—fetches state via `Adapter`, calls pure `Core / Policy`, and executes approved writes or telemetry via `Adapter`.

```mermaid
flowchart TB
    Surface["Entry Surface (CLI / HTTP / Trigger)"] --> Coord["Coordinator"]
    Coord --> Core["Core / Policy (Pure Rules - Zero I/O)"]
    Coord --> Adapter["Adapter (External API / DB / Files)"]
    Coord --> Obs["Adapter (Structured Telemetry / Audit)"]
```

## 3. Trust, Auth & Secret Boundary
- **Auth & Permissions:** [Where caller identity and least-privilege rules are checked.]
- **Secret Handling:** [Where secrets live and how logs scrub sensitive fields before writing.]

## 4. Reliability Physics (System-Wide Rules)
- **Fail-Closed Default:** [How the system stops safely when required upstream state cannot be verified.]
- **Idempotency / Retry Rule:** [How duplicate or interrupted runs inspect current state before mutating.]
