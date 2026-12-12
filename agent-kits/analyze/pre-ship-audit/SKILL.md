---
name: pre-ship-audit
description: >-
  Strictly read-only adversarial pre-ship review skill combining Gary Klein's
  Pre-Mortem (prospective hindsight), FMEA reliability analysis, STRIDE security
  threat modeling, and Tiger/Paper-Tiger/Elephant triage. Use before merging a PR,
  locking an architecture or design doc, running an infrastructure change, or
  giving a high-stakes live demo to expose concrete failure modes and minimal
  mitigations while fixes are still cheap.
user-invocable: true
---

# Pre-Ship Audit: Adversarial Stress Test (`pre-ship-audit`)

## Core Purpose
Surface high-impact engineering, security, operational, and demo failures **before** you merge, deploy, or present—by assuming failure has already happened and working backward to expose the concrete wreckage while fixes are still cheap.

---

## Hard Safety Locks
- **Strictly Read-Only Reviewer:** Never edit code, specs, or configs during a pre-ship audit. Deliver an adversarial audit report with minimal mitigations and let the human decide what to change.
- **No Polite Hedging, No Generic Checklists:** Every finding must name an **exact trigger**, a **concrete failure chain (what actually breaks)**, and a **minimal actionable fix**. Never list generic advice (*"consider adding more monitoring"*).
- **Signal Over Noise:** Separate true blockers (**Tigers**) from low-risk noise (**Paper Tigers**) and unspoken structural risks (**Elephants**).
- **75–90% Simplified Technical English (STE):** Crisp active sentences and compact tables readable in minutes.

---

## Four Target Lenses

Select the lens matching the artifact under review (or infer from workspace context):

| Lens | Trigger Hint | Primary Attack Surface |
| :--- | :--- | :--- |
| **`design`** | `design` | Trust boundaries, split ownership, stale caches, missing state transitions, crash/retry consistency. |
| **`pr`** | `pr` | Bad/empty inputs, race conditions, partial failure cleanup, auth bypass, secret leaks in logs, migration rollbacks. |
| **`infra`** | `infra` | Destructive IaC blast radius, state locks, expired certs/tokens, missing DDL grants, non-interactive hangs, 2 AM rollback. |
| **`demo`** | `demo` | VPN/network drop, sealed/cold services, dirty seed data, unscripted UI clicks, hard executive Q&A traps. |

---

## Four-Step Adversarial Protocol

Read [`references/fmea-stride-and-lenses.md`](./references/fmea-stride-and-lenses.md) for the full FMEA × STRIDE attack matrix, Infra/Demo checklists, and Tiger grading rubric.

### 1. Ground on Real Artifacts *(Read-Only)*
Inspect the actual target files, git diff, design doc, Terraform/CI plan, or demo runbook first. Verify real trust boundaries, external dependencies, and error paths—never review in the abstract.

### 2. Write the Prospective Hindsight Obituary *(Gary Klein Method)*
Reframe the review: *"It is tomorrow (or 6 months post-launch) and this failed publicly in a costly way."* Write a crisp 2–3 sentence **Failure Obituary** naming the most realistic catastrophic breakdown so confirmation bias drops immediately.

### 3. Attack Across Dual Lenses *(FMEA × STRIDE + Target Lens)*
Systematically probe the artifact across both **accidental reliability failures (FMEA)** and **adversarial / blast-radius failures (STRIDE)**:
- **Identity & Auth (`S`):** Forged callers, expired/cached tokens, spoofed user IDs, single points of auth failure.
- **State, Concurrency & Integrity (`T`):** Mid-flight crashes, at-least-once retry duplicates, split ownership, unchecked inputs.
- **Audit & Observability (`R`):** Missing audit trails for privileged actions, un-correlatable failures at 2 AM.
- **Secret & Data Leaks (`I`):** Secrets in logs/errors/job args, overly broad permissions, leaking internal fields to UI/API.
- **Exhaustion & Timeouts (`D`):** Unbounded loops/queries, open DB transactions across HTTP calls, cascading timeouts.
- **Privilege & Blast Radius (`E`):** Over-privileged service identities, destructive defaults, missing fail-closed gates.
- *(For `infra` or `demo`, also run the dedicated blast-radius or live-demo checklists in [`references/fmea-stride-and-lenses.md`](./references/fmea-stride-and-lenses.md).)*

### 4. Triage & Deliver Verdict
Format the audit using [`references/premortem-report-template.md`](./references/premortem-report-template.md):
- **Tigers *(Must Fix Now)*:** High-impact, realistic failures with exact failure trace + minimal concrete fix (cap at the top 3–6 real killers).
- **Paper Tigers *(Dismissed Noise)*:** 1–3 worries explicitly ruled out or already mitigated so the team does not over-engineer.
- **Elephants *(Unspoken Structural / Org Risks)*:** Missing partner sign-offs, unverified external assumptions, or schedule traps.
- **Verdict:** **`GO`** · **`GO WITH MITIGATIONS (Fix N Tigers First)`** · **`NO-GO (Critical Blocker)`**.

*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for three end-to-end adversarial reviews.)*
