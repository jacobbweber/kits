# Worked Scenarios: `design-canvas` in Action

Three realistic scenarios showing how `design-canvas` works before coding, during PR review, and inside Obsidian—across different tech stacks.

---

## Scenario 1: Pre-Implementation Increment Visualization (`html`, `spec`)

**Context:** You just locked a Stage 4 Engineering Design doc for Increment 02 (*Create Resource via Background Job*) across a 4-layer modular web + worker architecture, and you want to *see* all 12 projected pieces before generating code.

**User invokes:** `/design-canvas html spec docs/features/F01-secrets/inc-02-create.md`

### What `design-canvas` Produces
- **Conceptual Containers:** `Web (Create Modal & Endpoint)` → `Application (CreateService + BackgroundJobHandler)` → split legs: `Core (NameValidator + PolicyBuilder + CreateInput)` \| `Infrastructure (ExternalClient + FakeClient + ClaimEntity)`.
- **`Design` (5 dashed cards):** `CreateInput`, `NameValidator`, `PolicyBuilder`, `IExternalClient`, `ProvisioningClaimEntity`.
- **`Engineering` (7 solid cards):** `CreateModal.razor`, `CreateEndpoint.cs`, `CreateService.cs`, `CreateJobHandler.cs`, `HttpExternalClient.cs`, `FakeExternalClient.cs`, `DbContext + Migration`.
- **Puzzle-Piece Seams:** `🧩 CreateInput`, `🧩 ExecuteJobArgs (ID only)`, `🧩 IExternalClient`.
- **Two Interactive Flows:**
  1. *Happy-Path Create (Web Submit → DB Persist → Worker Execute → Notify)*
  2. *Mid-Flight Retry After Crash (Worker Reads Live State → Skips Existing Policy → Completes Safely)*
- **Outcome:** You toggle `Design Only`, inspect the 5 contracts and their `"What Breaks Without This?"` notes in 2 minutes, and catch a missing duplicate-check edge case *before* writing a single line of code.

---

## Scenario 2: Visual PR / Commit Review (`html`, `diff`)

**Context:** A teammate opened a 14-file PR adding webhook signature verification and async order reconciliation to a TypeScript/Node service. Reading the alphabetical git diff feels chaotic.

**User invokes:** `/design-canvas html diff HEAD~1..HEAD`

### What `design-canvas` Produces
- **Conceptual Containers:** `HTTP Edge (Express Router)` → `Application (WebhookProcessor + JobQueue)` → `Domain (SignatureVerifier + EventStateMachine)` \| `Adapters (PostgresEventStore + PaymentGatewayClient)`.
- **Toggleable Left Column:** Lists the exact 14 changed files from the PR diff. Clicking any file highlights its conceptual role on the canvas.
- **Breakage Inspector:** Clicking `RawBodyMiddleware` immediately surfaces: *"If standard JSON middleware parses the body first, the HMAC signature check fails on every webhook."*
- **Outcome:** Instead of scrolling through 14 disconnected diffs, you trace the entire webhook packet across 6 numbered steps in 90 seconds.

---

## Scenario 3: Spatial Brainstorming Board in Obsidian (`obsidian`, `code`)

**Context:** You are studying a PowerShell automation module (`Public/` + `Private/` + `controllers/`) and want a draggable Obsidian board you can annotate by hand while learning.

**User invokes:** `/design-canvas obsidian code src/StorageCleanup/`

### What `design-canvas` Produces
- Writes a valid JSON Canvas 1.0 file `storage-cleanup-architecture.canvas`:
  - **Left Reference Group (Orange):** Exact disk layout (`controllers/`, `src/Public/`, `src/Private/`, `tests/`).
  - **Top Group (Purple):** Entrypoint controller (`Invoke-StorageCleanup.ps1`).
  - **Middle Group (Yellow):** Orchestrator (`Invoke-CleanupRun`) + Cyan `[Design]` contract cards (`CleanupRequest`, `CandidateEvaluation`).
  - **Bottom Split Groups:** Pure Evaluators (Cyan — zero external calls) alongside External Adapters (Green — `Get-ClusterInventory`, `Remove-StaleVolume` + test seam).
  - **Labeled Edges:** `🧩 CleanupRequest`, `🧩 CandidateEvaluation`, `🧩 Adapter Seam (Mocked in Unit Tests)`.
- **Outcome:** Drop `.canvas` into your Obsidian vault—every layer, seam, and breakage note renders cleanly with zero overlapping boxes and is ready for freehand notes.
