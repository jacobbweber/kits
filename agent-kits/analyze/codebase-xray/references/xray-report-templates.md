# X-Ray Report Templates (`codebase-xray`)

Use the matching template in **75–90% Simplified Technical English**. Every file path and symbol must come from direct read-only inspection.

---

## Template 1: System Overview (`overview`)
*(Target: readable in 3–5 minutes.)*

```markdown
# Codebase X-Ray: [Repository Name] (`overview`)

## 1. Real Runtime Stack & Deployable Containers (C4 Context & Containers)
- **Languages / Frameworks:** [Verified from manifests]
- **Deployable Units:**
  - `[Container 1]` (`[entry file]`) — [1-line role]
  - `[Container 2]` (`[entry file]`) — [1-line role]
- **External Systems:** [DBs, auth providers, APIs, queues observed in code]

```mermaid
flowchart LR
    Caller["[Actor / Trigger]"] --> C1["[Container 1]"]
    C1 --> Store[("[Database / Queue]")]
    C2["[Worker / Sync]"] --> Store
    C2 --> Ext["[External APIs]"]
```

## 2. Internal Component Boundaries & Dependency Direction
- `[Module / Layer 1]` (`[path]`) → [responsibility]
- `[Module / Layer 2]` (`[path]`) → [responsibility]
- **Dependency Flow:** `[Entry -> Coordination -> Logic + I/O]` *(verified from project/import files)*

## 3. Doc-vs-Code Drift Audit
| Area | What Docs Claim | What Live Code Actually Does | Evidence (`file`) |
| :--- | :--- | :--- | :--- |
| `[Topic]` | `[Doc statement]` | `[Actual live behavior]` | `[exact path]` |
*(Write "No drift detected across checked docs and manifests" if clean.)*

## 4. Tribal / Intent Unknowns (Code Alone Cannot Answer)
- [Unexplained business rule, stubbed external integration, or deployment assumption requiring human confirmation.]

## 5. Recommended Next Moves
1. Run `codebase-xray` (`trace <key flow>`) to walk one real request end-to-end.
2. Run `codebase-xray` (`seam <target feature>`) before adding or modifying code.
```

---

## Template 2: End-to-End Packet Trace (`trace <flow>`)

```markdown
# Codebase X-Ray: End-to-End Trace — `[Flow Name]`

**Trigger:** `[HTTP endpoint / UI button / CLI command / Scheduled job]`

| Step | Layer / Container | Exact File & Symbol | What Happens to the Data | External Side Effect? |
| :---: | :--- | :--- | :--- | :---: |
| 1 | Entry | `[path :: symbol]` | Auth check + input binding | No |
| 2 | Coordination | `[path :: symbol]` | Validation + DB persist + job enqueue | DB Write |
| 3 | Pure Logic | `[path :: symbol]` | Deterministic rule / state transition | No |
| 4 | External I/O | `[path :: symbol]` | Calls external API outside DB tx | External API |
| 5 | Completion | `[path :: symbol]` | Updates status + audit + user alert | DB Write |

### Hidden Traps Observed in This Trace
- [Exact ordering, auth, transaction, or retry invariant you must not break.]
```

---

## Template 3: Extension & Seam Map (`seam <target>`)

```markdown
# Codebase X-Ray: Safe Extension & Seam Map — `[Target Capability]`

## 1. Living Reference Pattern (Copy This Structure)
Closest existing capability: **`[Existing Feature Name]`**
- `[Layer 1 file path]` — [what to mirror]
- `[Layer 2 file path]` — [what to mirror]
- `[Layer 3 file path]` — [what to mirror]
- `[Test file path]` — [how tests fake external I/O]

## 2. Michael Feathers Seams & Characterization Tests
- **Available Seams:** `[Existing interface, DI hook, or config switch for offline testing]`
- **Missing Seams / Tight Coupling:** `[Direct static/SDK calls requiring a thin adapter before testing]`
- **Characterization Tests Needed First:** `[Exact existing behaviors to pin down before changing legacy code]`

## 3. Modification Risk Zones
| Path / Area | Zone | Why |
| :--- | :---: | :--- |
| `[path]` | **Green** | Isolated new slice matching reference pattern |
| `[path]` | **Yellow** | Shared routing/DI/migration file touched by multiple features |
| `[path]` | **Red** | Untested core or high-blast-radius security/data boundary |
```
