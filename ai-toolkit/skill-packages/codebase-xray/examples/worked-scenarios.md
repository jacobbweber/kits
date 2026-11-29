# Worked Scenarios: `codebase-xray` in Action

Three realistic brownfield archaeology walkthroughs showing how `codebase-xray` exposes stale docs, traces real packets, and maps safe seams without editing a single line of code.

---

## Scenario 1: Day-1 Repo Onboarding + Catching Stale Docs (`overview`)

**Situation:** You clone an internal web + worker repository whose docs mention two different background job libraries and claim a partner provisioning API is live.

**User invokes:** `/codebase-xray overview`

### Key X-Ray Output Excerpt
- **Verified Containers:** `src/Portal.Web` (UI + `/api`, enqueues jobs only), `src/Portal.Worker` (runs background job server), `src/Portal.Sync` (scheduled directory sync CLI).
- **Doc-vs-Code Drift Audit:**

| Area | What Docs Claim | What Live Code Actually Does | Evidence |
| :--- | :--- | :--- | :--- |
| **Background Jobs** | `docs/migrations.md` references `BrokerA` queues | `Portal.Worker.csproj` and `Program.cs` run `Hangfire.PostgreSql` | `src/Portal.Worker/Program.cs` |
| **Partner Provisioning** | `README.md` lists partner provisioning as complete | `PartnerClient.SubmitAsync` throws `NotImplementedException`; only unit tests pass via `FakePartnerClient` | `src/Portal.Infra/PartnerClient.cs` |

- **Tribal Unknowns:** Why `docs/migrations.md` still retains `BrokerA` SQL commands (legacy prod rollback window vs. forgotten cleanup?).
- **Result:** In 3 minutes you avoided copying dead `BrokerA` patterns and discovered the partner client is still stubbed—without reading 100 random files.

---

## Scenario 2: Tracing One Real Async Flow (`trace`)

**Situation:** Before adding a new self-service resource request flow, you want to see how the app currently moves a request from button click to completion.

**User invokes:** `/codebase-xray trace create service account`

### Key X-Ray Output Excerpt
| Step | Layer | Exact File & Symbol | What Happens | Side Effect? |
| :---: | :--- | :--- | :--- | :---: |
| 1 | Web API | `Api/ServiceAccountsEndpoints.cs :: Submit` | Extracts caller ID via `GetCurrentUserId()` (ignores body user ID); returns `202 Accepted`. | No |
| 2 | Core | `Core/Routing/AccountRouter.cs :: Resolve` | Pure environment-to-instance mapping; rejects unknown env. | No |
| 3 | Application | `App/Operations/OperationService.cs :: CreateAsync` | Saves `operations` + `operation_history` + `audit_log` inside one DB transaction, then enqueues job ID only. | DB Write |
| 4 | Worker | `App/Handlers/ProvisionJobHandler.cs :: ExecuteAsync` | Marks `Running`, closes DB tx, calls external API, then opens new tx to save result + notification. | External + DB |

- **Hidden Trap Caught:** External HTTP calls **always** run outside open DB transactions, and job payloads carry only `Guid OperationId` (never entities or secrets).

---

## Scenario 3: Finding Safe Seams in a Legacy Ops Script (`seam`)

**Situation:** You inherited a 900-line untested automation script that deletes stale cloud resources directly inside a single loop, and you need to add a dry-run mode and safety threshold safely.

**User invokes:** `/codebase-xray seam add dry-run and safety gate`

### Key X-Ray Output Excerpt
- **Missing Seams / Tight Coupling:** Direct SDK calls (`Remove-CloudVolume`, `Get-CloudInventory`) are interleaved inside `foreach` loops with hardcoded global credentials—zero unit test seam today.
- **Recommended Seam Strategy:**
  1. Extract pure filter/eligibility evaluation into a side-effect-free function (`Test-ReclamationCandidate`) taking plain objects (**Green Zone**).
  2. Wrap the 3 external SDK calls behind thin adapter functions so unit tests can mock the seam offline (**Yellow Zone**).
  3. Pin down current selection rules with 4 **characterization tests** on recorded inventory JSON before altering the live deletion loop (**Red Zone**).
