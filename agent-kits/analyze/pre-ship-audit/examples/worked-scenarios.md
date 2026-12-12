# Worked Scenarios: `pre-ship-audit` in Action

Three realistic adversarial stress tests showing how `pre-ship-audit` hunts concrete failures across design docs, infrastructure scripts, and live demos—without editing files.

---

## Scenario 1: Async Provisioning Design Review (`design`)

**Target:** Stage 4 Engineering Design for a background worker creating external access groups and registering catalog entries in PostgreSQL.

**Verdict:** **`GO WITH MITIGATIONS (Fix 2 Tigers)`**

### Failure Obituary
> *Three weeks after launch, a transient API timeout caused a background job to retry—overwriting 14 existing members in a production access group with an empty list while another job held a PostgreSQL transaction open long enough to exhaust the connection pool.*

### Tigers *(Fix Now)*
| # | Lens | Exact Trigger & Concrete Wreckage | Minimal Fix |
| :---: | :---: | :--- | :--- |
| **T1** | `FMEA / T` | **Step 3 (`UpsertGroupAsync`):** Sending `member_ids: []` on retry replaces existing members in the external API instead of preserving them. | Read live group state first; omit `member_ids` or merge live members before writing. |
| **T2** | `FMEA / D` | **Job Handler Transaction:** Holding `BeginTransactionAsync` open across external HTTP calls stalls DB connections when the API lags 60s. | Commit `Running` status, close transaction, call external API, then open a new short transaction for completion. |

### Paper Tigers *(Dismissed)*
- **Horizontal scaling of 10,000 requests/sec:** Internal portal volume is ~20 requests/day; standard Postgres row locking is plenty.

### Elephants
- **Unconfirmed external policy text:** Production ACL template is still an unconfirmed draft; wiring live production writes before platform sign-off risks locking teams out.

---

## Scenario 2: Infrastructure Cleanup Script Review (`infra`)

**Target:** PowerShell script reclaiming unused storage volumes across clusters.

**Verdict:** **`NO-GO (Critical Blocker — Fix 2 Tigers)`**

### Failure Obituary
> *During its first scheduled weekend run, a metrics API outage returned empty IOPS history for every volume; the script treated empty history as "zero activity" and unmounted 18 active production volumes.*

### Tigers *(Fix Now)*
| # | Lens | Exact Trigger & Concrete Wreckage | Minimal Fix |
| :---: | :---: | :--- | :--- |
| **T1** | `FMEA / E` | **Activity Check:** Empty metrics response evaluates `0 <= threshold` as true (fails open) and marks live volumes eligible for deletion. | Enforce **fail-closed**: require non-empty sample coverage across the full lookback window; skip with `MetricsUnavailable` if missing. |
| **T2** | `STRIDE / I` | **Error Logging:** Catch block logs raw `$_.Exception` containing the inline API session token string. | Route all log records through a recursive redactor replacing `token`/`password`/`secret` fields with `[REDACTED]`. |

### Paper Tigers *(Dismissed)*
- **Cross-region DNS failover:** Script targets one explicit cluster endpoint passed by caller.

---

## Scenario 3: High-Stakes Enterprise Live Demo (`demo`)

**Target:** Friday 15-minute live portal demo running locally with Docker Postgres, local secrets server, and Blazor Web + Worker.

**Verdict:** **`GO WITH MITIGATIONS (Fix 3 Tigers)`**

### Failure Obituary
> *Five minutes into the demo, you click Create—and the worker fails because the local secrets server restarted sealed overnight, then when you recover it, the rehearsal record `APP-DEMO-01` already exists and blocks creation on screen.*

### Tigers *(Fix Now)*
| # | Lens | Exact Trigger & Concrete Wreckage | Minimal Fix |
| :---: | :---: | :--- | :--- |
| **T1** | `Demo / Cold-Start` | Local secrets server starts **sealed** after reboot; first live API call returns `503 Sealed`. | Add a 10-minute pre-demo check script verifying `status == unsealed`, Postgres healthy, and Worker running. |
| **T2** | `Demo / Dirty State` | Rehearsal record `APP-DEMO-01` left in Postgres causes duplicate-block error during live Create step. | Prepare a clean reset command (or use fresh identifier `APP-DEMO-LIVE`) right before presenting. |
| **T3** | `Demo / Q&A Trap` | Security lead asks *"Can this portal read our team's secret values?"*—long improvised answer causes doubt. | Keep a 1-sentence answer ready: *"No—the portal's management policy explicitly excludes reading or writing secret values (`data/*`)."* |

### Elephants
- **Scope Creep During Live Q&A:** Stakeholders may ask *"When does PKI/DB auto-provisioning work?"* → Have one clear sentence framing Phase 1 as KV Paths with future engines on-demand via the type picker.
