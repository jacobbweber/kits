# Copy-Paste Brief Templates (`stakeholder-brief`)

Populate the matching template in **75–90% Simplified Technical English**. Replace `[Confirm: ...]` only with verified facts from the user or workspace.

---

## Template 1: Async Update (`async` — Teams / Slack / Email)
*(Target: 5–10 lines. Readable in under 15 seconds.)*

```markdown
**Bottom Line:** [1 sentence stating current status, decision, or exact ask.]

**Context:**
- [Verified fact 1 — what changed or what is ready.]
- [Verified fact 2 — concrete blocker, trade-off, or risk.]

**What I Need From [Name / Team]:**
- [Single crisp action or yes/no decision] — **by [Confirm: date/time]** *(unblocks [concrete next step])*.

*(Default if no blocker: [Optional fallback action if no objection].)*
```

---

## Template 2: 1-Page Engineering Decision Memo / RFC (`memo`)
*(Target: 1 page scannable in 2 minutes.)*

```markdown
# Decision Brief: [Concise Decision Title]

| Field | Value |
| :--- | :--- |
| **Author / Date** | [Name / YYYY-MM-DD] |
| **Decision Owner** | [Confirm: Person or Team] |
| **Target Decision Date** | [Confirm: Date] |
| **Status** | Proposed |

## Bottom Line (Recommendation)
**Recommend [Option X]** because [1–2 concrete reasons tied to risk, ownership boundary, or speed]. Accepting [honest main trade-off].

## Context (SCQA)
- **Situation:** [Accepted baseline today.]
- **Complication:** [What changed or why the current path fails.]
- **Question:** [Exact decision needed now.]

## Options & Trade-Offs

| Option | Approach | Where It Wins | Where It Breaks / Cost |
| :--- | :--- | :--- | :--- |
| **Option 0: Status Quo** | Keep current manual/existing process | Zero build effort | [Exact ongoing pain or risk] |
| **Option 1: [Recommended]** | [1-line summary] | [Concrete gain] | [Honest negative trade-off] |
| **Option 2: [Alternative]** | [1-line summary] | [Concrete gain] | [Concrete failure mode or blast radius] |

## Operational, Security & Rollout Impact
- **Security / Permissions:** [Least-privilege or data boundary impact.]
- **Failure & Recovery:** [What happens if it fails mid-run or needs rollback.]
- **Out of Scope for Now:** [1–2 adjacent ideas explicitly parked.]

## Decision & Next Steps
- **Decision Requested:** Approve **[Option 1]** (or select Option 2) by **[Confirm: Date]**.
- **Immediate Next Step Once Approved:** [Single concrete owner + deliverable].
```

---

## Template 3: Team-Routed Discovery Question Sheet (`questions`)
*(Share each team's table directly without making them read unrelated technical specs.)*

```markdown
# Discovery Questions: [Feature or Initiative Name]

**Goal:** Confirm the minimum facts needed to finalize design and unblock safe delivery for **[Initiative]**.

## For [Team A — e.g., Platform / Infrastructure Team]
| ID | Question | Current Assumption / Unknown | What This Answer Unblocks |
| :--- | :--- | :--- | :--- |
| **Q1** | [Crisp, concrete question — answerable in 1–2 sentences] | [Known baseline or Open] | [Exact design/build step unblocked] |
| **Q2** | [Crisp, concrete question] | [Known baseline or Open] | [Exact design/build step unblocked] |

## For [Team B — e.g., Product / Security Governance]
| ID | Question | Current Assumption / Unknown | What This Answer Unblocks |
| :--- | :--- | :--- | :--- |
| **Q3** | [Crisp, concrete question] | [Known baseline or Open] | [Exact policy/approval rule unblocked] |

**Target Responses By:** [Confirm: Date] — reply inline or in a 15-minute working session.
```
