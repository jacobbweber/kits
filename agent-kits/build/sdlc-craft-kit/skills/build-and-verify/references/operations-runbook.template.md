# Day-2 Operations Runbook: [System Name]

Written for an on-call responder at 2:00 AM who has never read the source code.

## 1. Prerequisites & Access Setup
- **Runtime & Permissions:** [Required runtime version and least-privilege role/permissions.]
- **Configuration & Secrets:** [Required environment variables or secret store paths—never store plaintext secrets here.]

## 2. Standard Operating Procedure (Preview Before Live)
1. **Pre-Flight Check:** `[command to verify connectivity and config safely]`
2. **Dry-Run / Preview:** `[command to preview impact with zero writes]`
3. **Live Execution:** `[command to run live once preview looks right]`
4. **Confirm Outcome:** `[how to confirm expected completion and correlation ID]`

## 3. Observability Queries
- **Trace One Run:** `[ready-to-run query filtering by correlation_id]`
- **Check Failures / Warnings:** `[ready-to-run query for non-zero outcomes]`

## 4. Failure & Recovery Playbook
| Error Signal / Symptom | Likely Cause | Safe to Re-Run? | Recovery Action |
| :--- | :--- | :--- | :--- |
| `[Validation / Missing State]` | `[Upstream input missing or invalid]` | `Yes (Read-only stop)` | `[Fix upstream input and rerun]` |
| `[Transient Adapter Timeout]` | `[Downstream service unreachable]` | `Yes (Idempotent retry)` | `[Confirm service health and rerun]` |
