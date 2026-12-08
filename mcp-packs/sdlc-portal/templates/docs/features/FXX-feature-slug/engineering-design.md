# FXX Engineering Design: <Feature Title>

## Component Blueprint
<!-- Purpose: Visual A-Frame map showing how this feature's Coordinator, Core / Policy rules, Data Models, and Adapters connect. -->
```mermaid
flowchart TD
    subgraph APP["Coordinator"]
        coord["<CommandOrService>
Load -> Decide -> Act"]
    end
    subgraph CORE["Core / Policy & Data Models"]
        policy["<PureRuleFunction>
Validates & decides (0 I/O)"]
        dm["<PlainDataModel>
UTC & vendor-free fields"]
    end
    subgraph INFRA["Adapters"]
        read["<ReadAdapter>
Fetches external state"]
        act["<WriteAdapter>
Applies approved change"]
    end
    coord --> read
    coord --> policy
    coord --> act
    policy --> dm
    read -. "translates to" .-> dm
```

## 1. Core / Policy Rules
<!-- Purpose: (Inside-Out Step 1) Pure deterministic validations, formulas, and decision gates — ZERO I/O, ZERO vendor SDK types. -->
- `<RuleFunctionOrClass>`: <Exact inputs, validation order, violation codes, and decision output.>

## 2. Data Models
<!-- Purpose: (Inside-Out Step 2) Plain input, decision, and output records crossing between Adapter, Core, and Coordinator. -->
| Model / Record | Fields & Types | Notes |
| :--- | :--- | :--- |
| `<ModelName>` | `<Field: Type, ...>` | <UTC normalization, nullability, zero vendor properties> |

## 3. Adapters & External Contracts
<!-- Purpose: (Inside-Out Step 3) External API/SDK/DB calls, vendor-to-Data-Model mapping, and optional selective Interface + Fake. -->
- **External System Call:** `<Exact cmdlet / HTTP endpoint / SQL table>`
- **Selective Interface Needed?** `<No (direct local resource) | Yes (I...Client + Fake...Client for offline tests)>`
- **Translation & Quirks:** `<How vendor fields/errors translate into our plain Data Models>`

## 4. Coordinator & File Plan
<!-- Purpose: (Inside-Out Step 4) Chronological runtime wiring (Load -> Decide -> Act) and exact files to create/modify. -->
### Runtime Sequence
1. **Load (`Adapter`):** <Fetch current state as plain Data Model>
2. **Decide (`Core / Policy`):** <Run pure rule function; short-circuit on violations>
3. **Act (`Adapter`):** <Execute external write/delete and log outcome>

### Exact File Plan
- `<path/to/core-file>` — `Core / Policy` & `Data Model`
- `<path/to/adapter-file>` — `Adapter`
- `<path/to/coordinator-file>` — `Coordinator`
- `<path/to/test-file>` — Automated tests

## 5. Error Taxonomy & Verification Gate
<!-- Purpose: Map every expected failure to its owning layer and list the offline tests required to mark Stage 5 done. -->
| Failure Case | Owning Layer | Code / Behavior | Caller Sees |
| :--- | :--- | :--- | :--- |
| `<Invalid input / rule block>` | `Core / Policy` | `<[ErrorCode]>` | <Clear actionable message> |
| `<External system failure>` | `Adapter` | `<Sanitized error>` | <Safe diagnostic without leaked secrets> |

### Verification Checklist
- [ ] `Core / Policy` unit tests pass offline with zero mocks/fakes.
- [ ] `Coordinator` flow tests verify rule rejections block `Adapter` writes.
