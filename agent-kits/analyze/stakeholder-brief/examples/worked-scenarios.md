# Worked Scenarios: `stakeholder-brief` in Action

Three realistic transformations showing how raw engineering brain-dumps become crisp, reader-first work communication.

---

## Scenario 1: High-Velocity Brain-Dump → Calm 6-Line Teams Update (`async`, `exec`)

**Raw User Input:**
> *"/stakeholder-brief async exec Hey so I was testing the secrets onboarding demo and realized we don't know if the platform team uses one group per app across engines or separate groups per engine, and also PKI needs DNS domains so we shouldn't auto-provision everything at once, and I think for the demo on Friday we should just stick to static KV paths first and group them visually in the UI while waiting on the platform team to confirm their group rules next week. Can you help me tell my manager without sounding disorganized?"*

### Output (`Mode: async` | `Audience: exec`)

**Bottom Line:** Friday's demo stays on track—we are scoping Phase 1 strictly to static Key-Value (KV) paths instead of auto-provisioning multiple secret engines at once.

**Context:**
- Other secret engines (certificates and database logins) require engine-specific inputs like DNS domains and database hosts, so single-click multi-engine provisioning is not safe or realistic for Phase 1.
- Keeping Phase 1 focused on individual KV paths lets us ship a clean, working demo on Friday with zero dependency on unresolved platform team rules.

**What I Need From You:**
- Confirm you are good with positioning Friday's demo as **Phase 1: KV Paths** (with future engines shown as roadmap items) — **by [Confirm: Thursday EOD]**.

---

## Scenario 2: Architecture Fork → 1-Page Decision Memo (`memo`, `architect`)

**Raw User Input:**
> *"/stakeholder-brief memo architect Help me write a 1-pager for our lead architect comparing modeling a synthetic parent 'Workspace' resource in our portal vs modeling each individual shared secret mount (KV Path, PKI Role, DB Role) as its own resource. Mention that the platform team hasn't confirmed whether access groups are shared across engines or separate per engine."*

### Output (`Mode: memo` | `Audience: architect`)

# Decision Brief: Resource Primitive for Shared-Mount Secrets Management

| Field | Value |
| :--- | :--- |
| **Author / Date** | [Confirm: Name / YYYY-MM-DD] |
| **Decision Owner** | Lead Architect |
| **Target Decision Date** | [Confirm: Date] |
| **Status** | Proposed |

## Bottom Line (Recommendation)
**Recommend Option 1 (Atomic Per-Engine Resources, starting with KV Path)** because it matches our existing resource catalog 1-to-1 and avoids inventing a virtual parent container before the platform team confirms cross-engine group ownership. Trade-off: if the platform team later confirms one universal group pair per app across all engines, editing members on one engine would affect sibling engines until unified.

## Context (SCQA)
- **Situation:** The secrets platform team operates shared engine mounts rather than per-team namespaces.
- **Complication:** We need a clean portal resource model before shipping Phase 1, but cross-engine group ownership (universal vs. per-engine) is not yet standardized.
- **Question:** Should the portal invent a synthetic parent "Workspace" resource now, or model each concrete engine asset as its own resource?

## Options & Trade-Offs

| Option | Approach | Where It Wins | Where It Breaks / Cost |
| :--- | :--- | :--- | :--- |
| **Option 0: Status Quo** | Keep legacy per-team namespace workflow | Zero new design work | Blocked by platform team namespace scale limits. |
| **Option 1: Atomic Engine Resources *(Recommended)*** | Model `kv-path` now; add `pki-role` / `db-role` later via type picker; group visually in UI | Zero new parent-child DB machinery; handles split team ownership (App vs. DBA) cleanly | Must clearly label impact if underlying platform groups are shared across mounts. |
| **Option 2: Synthetic Parent "Workspace"** | Invent one parent container resource with child engine tabs | Single ownership list *if* groups are 100% universal | Breaks under split ownership (App owns KV, DBA owns DB) and forces synthetic external IDs. |

## Operational, Security & Rollout Impact
- **Security / Permissions:** Resource ownership boundary must always mirror the platform's true access-group boundary.
- **Out of Scope for Now:** Auto-provisioning unused engines and building custom namespace creation.

## Decision & Next Steps
- **Decision Requested:** Approve **Option 1** for Phase 1 by **[Confirm: Date]**.
- **Immediate Next Step Once Approved:** Lock `kv-path` schema and confirm cross-engine group conventions with the platform team.

---

## Scenario 3: Scattered Unknowns → Team-Routed Discovery Sheet (`questions`, `platform`)

**Raw User Input:**
> *"/stakeholder-brief questions platform I have a 15-min call with the infra team and security tomorrow. We need to confirm whether Dev/NonProd use the same shared namespace as Prod, whether groups are internal or synced from Okta, exact policy text, and also from Security whether retiring a path soft-deletes or destroys secrets and if it needs approval."*

### Output (`Mode: questions` | `Audience: platform`)

# Discovery Questions: Shared-Mount Secrets Self-Service

**Goal:** Confirm the minimum platform and governance facts needed to wire live environments safely.

## For Infrastructure / Secrets Platform Team
| ID | Question | Current Assumption / Unknown | What This Answer Unblocks |
| :--- | :--- | :--- | :--- |
| **Q1** | Do `Dev` and `NonProd` use the same shared namespace path as `Prod`? | `Prod` path known; lower envs open | Per-environment client configuration |
| **Q2** | Are `_owner` and `_viewer` role groups internal platform groups or external IdP-mapped groups? | Open | Live group read, sync, and member update API calls |
| **Q3** | What exact policy rules apply to `_owner` vs. `_viewer` paths today? | Baseline draft only | Production policy template generation |

## For Security & Governance
| ID | Question | Current Assumption / Unknown | What This Answer Unblocks |
| :--- | :--- | :--- | :--- |
| **Q4** | On path retirement, should secrets enter a soft-retire grace period, transfer to platform ops, or be permanently destroyed? | Open | Retirement permissions and cleanup job behavior |
| **Q5** | Does retiring (or restoring) a path require approval, and from whom? | Open | Approval workflow gate wiring |

**Target Responses By:** [Confirm: Tomorrow's 15-min review] — reply inline or walk through Q1–Q5 live.
