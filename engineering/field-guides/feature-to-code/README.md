# From Feature to Code: Software Decomposition & Component Engineering

A human-first engineering field guide (no AI prompts, no skills) for bridging the gap between **writing linear scripts**, **planning high-level product specs**, and **engineering clean, testable software components one small PR at a time**.

---

## Contents

| File | When to Open It |
| :--- | :--- |
| [`README.md`](./README.md) *(this file)* | **60-Second Desk Triage Card** — quick tables to unstick yourself mid-workday when a feature feels blurry or too big |
| [`field-guide.md`](./field-guide.md) | **Complete Illustrated Guidebook** — deep walkthrough of component boundaries (`public` vs. `private`), the 5 feature seams, when to run a Spike, Rolling-Wave ordering, and a full worked example |

---

## 60-Second Desk Triage Card

Use these four checks whenever you sit down with a feature request inside an existing codebase and feel stuck in planning or unsure what code to write first.

### Check 1: Am I Caught in Big Design Up Front (BDUF)?
Stop writing design docs immediately if any of these are true:
- You are trying to design **Ticket 4 or 5** in detail before **Ticket 1** exists in code.
- You are bundling **Create + Edit + Approve + Sync + Delete** into a single feature map instead of shipping **Read / Sync** (or one narrow action) first.
- You have spent days debating edge-case policies while **zero foundational code** has hit PR review.

### Check 2: What Kind of "I Don't Know" Is Blocking Me? (`Read` vs. `Ask` vs. `Spike`)

| Type of Unknown | Where the Truth Lives | Action Right Now |
| :--- | :--- | :--- |
| **Codebase Fact** *(How does this repo already handle auth, retries, or background jobs?)* | Inside your Git repository | **Read Code (15–30 min).** Trace one similar existing feature end-to-end. |
| **Human Policy** *(Who approves production requests? Do we soft-delete or hard-delete?)* | Inside a stakeholder's head *(Product, Security, Platform)* | **Ask & Park.** Log the question + owner. Build unblocked foundational pieces first so meetings never freeze code. |
| **External Technical Reality** *(What JSON fields does the vendor API actually return? What page size times out?)* | Inside a live `dev` API, SDK, or database | **Run a Timeboxed Spike (2 hrs – 2 days).** Probe `dev` read-only, record observed facts in a table, commit zero prod code, then write real tickets. |

### Check 3: What Are the Buildable Pieces? (Diff Against the 5 Seams)
Trace **one existing feature** in the codebase and compare your goal against these five standard boxes. Missing or changed boxes become your tickets:

1. **Pure Core Rules (`Core`):** Naming, validation, state/mode decisions in memory — zero HTTP, zero SQL, zero clocks.
2. **External API Client (`Infrastructure`):** Stateless HTTP/SDK wrapper + config validation — translates raw vendor JSON/errors into clean domain records.
3. **Persistence (`Infrastructure`):** Database entities, migrations, and queries/upserts — zero external network calls.
4. **Coordinator (`Application / Worker`):** Background job or command handler that snaps `Core` + `Client` + `Persistence` together.
5. **Entry Surface (`Web / API / CLI`):** Thin page, controller, or CLI flag reading/submitting through the Coordinator.

### Check 4: Which Ticket Goes First? (Rolling-Wave Order)
1. **Wave 0:** One **Spike** *(only if an external API/system mystery would force you to guess types or table columns)*.
2. **Wave 1 *(Design & Ship Now)*:** **Independent Leaf Boxes** (`Core Rules`, `API Client`, or `Persistence`) — small `150–300` line PRs with zero UI or policy blockers!
3. **Wave 2 *(Keep as 1-Line Placeholders Until Wave 1 Merges)*:** **Coordinator + Read-Only View** wiring the tested boxes together.
4. **Wave 3 *(Leave Undesigned Until Needed)*:** Approval workflows, edge-case governance, cleanup/retirement.
