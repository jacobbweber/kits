# Product Specification: [Product / Capability Name]

| Metadata | Value |
| :--- | :--- |
| **Name** | [Human-Readable Name (`slug`)] |
| **Owner** | [Builder or Team] |
| **Key Stakeholders** | [Primary users + Security / Platform / Audit reviewers] |
| **Status** | Draft (Tech-Free Product Framing) |

---

## 1. Failing Moment & Core Outcome
- **Today's Failing Moment:** [1–2 sentences describing the exact recurring friction, manual toil, or risk occurring right now.]
- **Core Outcome:** [1–2 sentences describing what changes once this exists, in plain user verbs.]
- **Appetite / Shape:** [Single script | Focused tool | Multi-feature app — plus any split-out side ideas deferred.]

## 2. Actors & Hidden Blockers

| Actor / Stakeholder | Goal or Constraint They Protect | Current Pain or Blocker |
| :--- | :--- | :--- |
| **[Primary User]** | [What they need to get done] | [Current manual friction or error risk] |
| **[Hidden Blocker: Security / Platform / Audit]** | [Policy, privacy, or reliability rule they enforce] | [What would make them block release if ignored] |

## 3. Scope Walls

### In Scope (Now)
- [Observable capability 1]
- [Observable capability 2]
- [Safe preview / confirmation or audit visibility needed]

### Out of Scope (Explicitly Excluded)
- [Tempting adjacent capability 1 intentionally excluded]
- [Upstream or downstream work owned elsewhere]
- [Future expansion deferred until core value is proven]

## 4. Observable User Journey (3–5 Steps)
1. **Start:** [How a user or trigger initiates the flow.]
2. **Check / Preview:** [How inputs or safety rules are verified before real changes.]
3. **Execute:** [Core observable outcome delivered.]
4. **Confirm:** [How the user knows it succeeded or safely stopped.]

## 5. Success Checks & Top Domain Risks
- **Success Checks:** [2–3 concrete observable targets, e.g., cycle time drop, zero unintended mutations, safe retry convergence.]
- **Top Domain Risk 1:** [Mistake or false positive] -> *Guard:* [Plain-English policy preventing it.]
- **Top Domain Risk 2:** [Missing or stale upstream data] -> *Guard:* [Fail-closed rule when truth cannot be verified.]

## 6. Domain Glossary (3–5 Core Terms)
| Term | Exact Meaning Here | Terms to Avoid |
| :--- | :--- | :--- |
| **[Core Noun 1]** | [Single unambiguous meaning] | [Synonyms that cause drift] |
| **[Core Noun 2]** | [Single unambiguous meaning] | [Synonyms that cause drift] |
