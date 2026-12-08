# Architecture: <ProjectName>

## Macro Architecture & Layer Rules
```mermaid
flowchart TD
    subgraph HOST["Host / Entrypoint"]
        ui["CLI / Web / Worker Host"]
    end
    subgraph APP["Coordinator"]
        coord["Use-Case / Command Coordinator
Sequences Load -> Decide -> Act"]
    end
    subgraph CORE["Core / Policy & Data Models"]
        rules["Pure Domain Rules (0 I/O)"]
        models["Plain Data Models"]
    end
    subgraph INFRA["Adapters"]
        ext["External API / DB / File Adapters"]
    end
    ui --> coord
    coord --> rules
    coord --> ext
    rules --> models
    ext -. "maps vendor -> plain" .-> models
```

<!-- Purpose: Lock the project-level dependency rule using the 4 fixed building blocks (Data Model, Core / Policy, Adapter, Coordinator). -->
| Building Block | Owns | Explicitly Refuses to Own |
| :--- | :--- | :--- |
| **`Data Model`** | Plain typed records/objects crossing boundaries | Vendor SDK objects, raw HTTP JSON, execution logic |
| **`Core / Policy`** | Pure validations, state/lifecycle rules, calculations | HTTP, SQL, filesystem, SDK calls, live `DateTime.Now` |
| **`Adapter`** | External APIs, SDKs, databases, files, secret reads | Business rules, thresholds, workflow branching |
| **`Coordinator`** | Sequencing `Adapter (Load) -> Core (Decide) -> Adapter (Act)` | Inline business math or raw vendor HTTP/SQL calls |

## Project Folder & Boundary Map
<!-- Purpose: Map the 4 fixed building blocks onto exact directories/projects in this repository. -->
```text
<repo-root>/
├── <coordinator-folder>/    # Coordinator (+ thin UI/CLI hosts above it)
├── <core-folder>/           # Core / Policy + shared Data Models
├── <adapters-folder>/       # External Adapters (+ selective Interfaces/Fakes)
└── <tests-folder>/          # Offline unit & coordinator flow tests
```

## Abstraction & Testing Strategy
<!-- Purpose: State where interfaces/fakes are used vs. direct concrete calls so AI never over-abstracts. -->
- **`Core / Policy` Tests:** Direct unit tests passing plain `Data Models` in and asserting decisions out (**zero mocks or fakes**).
- **Selective `Port / Interface` Policy:** Add an interface + `FakeAdapter` **only** on slow, destructive, or external third-party `Adapters`. Use local files or test databases directly without repository wrappers.

## Error Handling & Observability
<!-- Purpose: Define cross-cutting error, retry, and structured logging rules once for all features. -->
- <How policy rejections vs. external adapter failures are surfaced and logged.>
- <Structured log format and secret-scrubbing rules.>

## Verified External System Facts
<!-- Purpose: Record proven vendor API/SDK/OS quirks discovered during spikes so Adapters are built on facts, not guesses. -->
- <Verified vendor endpoint, authentication behavior, field name, or caching quirk.>
