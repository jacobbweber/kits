## Tactical Design: [Slice Title]

### 0. Primary Test Seam & Watch-Out Failure Modes
- **Primary Test Seam:** [Exact outer `Adapter` boundary swapped with an offline fake during verification.]
- **Watch-Out Failure Modes:**
  1. [Top subtle bug or failure condition tests must prove cannot happen.]
  2. [Second subtle edge or crash-recovery trap.]

### 1. File Plan (Native Paths)
| File Path | Role (`Data Model` / `Core / Policy` / `Adapter` / `Coordinator`) | Action (`New` / `Modify`) | Single Responsibility |
| :--- | :--- | :--- | :--- |
| `[src/...]` | `[Data Model]` | `[New]` | `[Typed input/output contracts]` |
| `[src/...]` | `[Core / Policy]` | `[New]` | `[Pure rules and invariants]` |
| `[src/...]` | `[Adapter]` | `[New]` | `[Thin external boundary]` |
| `[src/...]` | `[Coordinator]` | `[New]` | `[Orchestration and cleanup]` |

### 2. Data Model & Input Edge Cases
- **Inputs & Normalization:** [Exact parameters, defaults, trimming/casing coercion, invalid-input rejection.]
- **Outputs / DTOs:** [Exact return fields and status codes.]
- **Computed vs. Stored:** [Values computed at runtime vs. persisted so stored state never goes stale.]

### 3. Core / Policy (Pure Rules — Zero I/O)
- **Domain Invariants:** [Exact pass/fail conditions evaluated on in-memory data.]
- **Noise Filters:** [Benign metadata safely ignored vs. true blockers.]
- **Fail-Closed Rules:** [Exact behavior when required upstream state is missing or null.]

### 4. Adapter Seams (External Boundaries)
- **[Adapter Name]:** [Exact methods wrapped, timeout/cleanup guarantee, and how tests fake this seam offline.]

### 5. Coordinator Flow, Idempotency & Error Handling
- **Execution Order:** [Step-by-step sequence across `Adapter` reads -> `Core / Policy` -> `Adapter` writes.]

| Operation | Existing State Check Before Mutation | If Interrupted / Retried 60s Later |
| :--- | :--- | :--- |
| `[Write step]` | `[Read state check]` | `[Safe skip, resume, or idempotent converge rule]` |

- **Error Taxonomy & Secret Scrubbing:** [Named failure categories + exact sensitive fields redacted from logs/telemetry (`[REDACTED]`).]
