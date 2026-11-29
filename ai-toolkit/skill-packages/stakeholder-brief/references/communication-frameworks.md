# Communication Frameworks & Audience Calibration (`stakeholder-brief`)

Read this reference when calibrating altitude, inverting messy notes into **BLUF / Minto / SCQA**, or filtering out oversharing.

---

## 1. Core Writing Mechanics

### BLUF *(Bottom Line Up Front)*
State the recommendation, conclusion, or exact ask in the **first 1–2 sentences**. Busy stakeholders read top-down and stop once they have enough evidence—never hide your ask at the bottom of paragraph four.

### SCQA *(Situation → Complication → Question → Answer)*
Use SCQA to frame **Decision Memos (`memo`)** cleanly:
1. **Situation:** One accepted baseline fact everyone already agrees on.
2. **Complication:** What changed, broke, or created friction against that baseline.
3. **Question:** The single concrete decision we must make now.
4. **Answer (BLUF):** Your recommended choice and why it wins.

### Minto Pyramid Principle
- **Top Layer:** Single main conclusion or ask.
- **Middle Layer:** 2–3 logically grouped pillars (e.g., *Security Boundary*, *Delivery Timeline*, *Operational Cost*).
- **Base Layer:** Concrete facts, failure modes, and data supporting each pillar.
- Readers who agree at the Top Layer can approve immediately without reading the Base Layer.

---

## 2. Audience Calibration Matrix

| Audience | What They Care About | What to Include | What to Cut |
| :--- | :--- | :--- | :--- |
| **`exec`** *(Manager, Product, Leadership)* | Business value, scope walls, timeline risk, cost, unblockers, clear decision | 1-sentence bottom line, clear trade-off summary, exact decision + owner + target date | Class names, HTTP status codes, SQL schemas, debugging history |
| **`architect`** *(Lead Architect, Peer Engineers)* | System boundaries, ownership truth, failure modes, NFRs (scale/auth/recovery), honest downsides | Status Quo vs. 2 options, explicit **where each option breaks**, operational/rollback impact | Buzzwords, cheerleading, hiding real downsides |
| **`platform`** *(Partner Infra, Security, Ops Team)* | Exact conventions, permissions, blast radius, minimal burden on their team | Scoped factual questions grouped by owner, what each answer unblocks, zero unsolicited redesign of their platform | Long internal app backstory they do not need to answer the question |

---

## 3. The "Status Quo + Two Options" Rule (`memo` Mode)
A memo presenting only one option reads like a mandate and triggers defensive pushback. Always compare:
1. **Option 0 — Status Quo *(Do Nothing)*:** What keeps hurting or breaks if we change nothing.
2. **Option 1 — Recommended Approach:** Your preferred path, including its **honest downside**.
3. **Option 2 — Pragmatic or Alternative Path:** A meaningfully different approach (e.g., faster/smaller now vs. bigger upfront abstraction) and the **exact scenario where it breaks**.

---

## 4. Anti-Oversharing & High-Signal Rules
- **Kill Diary Prose:** Delete *"I spent two hours testing X, then realized Y, which reminded me of Z..."*. Keep only the final verified facts and decision fork.
- **Spell Out Acronyms Once:** Write *"Key-Value (KV)"* or *"Role-Based Access Control (RBAC)"* on first use for cross-team readers.
- **Never End Passively:** Replace *"Let me know what you think!"* with *"Confirm Option 1 by Thursday 3 PM so we can lock Sprint 1 scope; if no objections, we will proceed with Option 1."*
- **Welcome Red Ink:** State assumptions and `[Confirm: ...]` markers plainly so reviewers correct facts instead of guessing.
