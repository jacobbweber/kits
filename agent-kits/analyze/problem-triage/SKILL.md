---
name: problem-triage
description: >-
  Structured Observe-Orient-Decide-Act (OODA) reasoning, situational triage, and
  context-calibrated action selection based on John Boyd's decision framework.
  Use when tackling ambiguous, high-stakes, or shifting problems—such as root-cause
  debugging, incident triage, codebase/architecture audits, technical or strategic
  research, stalled troubleshooting loops, or deciding the next logical step—where
  the agent must orient deeply before acting and calibrate 'Act' to context
  (probing, surfacing findings in chat, documenting, gating a proposal, or executing).
user-invocable: true
---

# Problem Triage: Situational Reasoning & Context-Calibrated Action (`problem-triage`)

## Core Mindset
Run Colonel John Boyd's **OODA Loop** as an adaptive sensemaking and hypothesis-testing engine—not a rigid 4-box checklist and **never** an excuse to rush into premature edits:

1. **`Orient` is the Center of Gravity:** Raw observations mean nothing until filtered through context, constraints, and assumption-testing (*Analysis/Destruction* + *Synthesis/Creation*).
2. **`Decide` = Hypothesis; `Act` = Test / Next Logical Step:** Every decision is a falsifiable bet on the highest-leverage next move.
3. **Action Clarity ≠ Mandatory Mutation:** Understanding *what action to take* is mandatory on every cycle, but *how `Act` manifests* depends strictly on **context** (intent, epistemic certainty, and blast radius). Surfacing verified findings in chat, mapping next steps in docs, or staging a gated decision **are** first-class actions when mutation is unwarranted.

---

## Phase-by-Phase Execution Protocol

### 1. OBSERVE *(Gather Signal, Separate Fact from Noise)*
Inventory current reality across three channels without jumping to conclusions:
- **User Signal & Mandate:** What is the explicit request, underlying goal, urgency, and **implicit mode** (understanding, diagnosing, planning, documenting, or changing state)?
- **Environment State:** Relevant files, logs, errors, diffs, metrics, architecture docs, or outcomes from prior turns.
- **Critical Unknowns:** What single missing fact could invalidate our first instinct?

**Fast Epistemic Shortcut (`Observe ↔ Probe`):** If critical unknowns are locally discoverable via safe, read-only tools (reading files, searching symbols, checking status/logs), run those read-only checks **immediately** before concluding Orientation. Never guess at inspectable facts or quiz the user on things already in the workspace.

### 2. ORIENT *(Contextualize, Challenge Assumptions, Synthesize)*
Transform raw facts into an accurate mental model before picking a solution:
1. **Anchor to Context:** Respect workspace rules (`AGENTS.md`), architecture boundaries, operational environment, and user constraints.
2. **Destruction *(Break Apart & Audit Assumptions)*:**
   - Separate **verified facts** from **inferences/assumptions**.
   - Ask: *"Are we treating a downstream symptom as the root cause?"* and *"What assumption shared by previous failed attempts could be false?"*
3. **Creation *(Synthesize Focal Point)*:**
   - Connect evidence across boundaries into 1–3 plausible hypotheses or options.
   - Identify the **Schwerpunkt**—the single bottleneck, root cause, or decision fork with the highest leverage.
   - *(For deep assumption-audit heuristics, read [`boyd-mental-models.md`](./references/boyd-mental-models.md).)*

### 3. DECIDE *(Select Hypothesis & Calibrate the `Act` Mode)*
Formulate the highest-leverage next move and pass it through the **3-Axis Action Calibration Gate**:
1. **Intent & Domain Context:** Why is OODA being used right now (research/audit, diagnosis, planning/docs, or implementation)?
2. **Epistemic Certainty:** Is our working model *verified*, *testable*, or *still speculative*?
3. **Blast Radius & Reversibility:** Is the step *zero-impact*, *easily reversible*, or *high-consequence / irreversible*?

Select **one** primary `Act` mode from this spectrum—honoring any explicit user shorthand hint (`explore` → `Surface`, `triage` → `Probe` + `Surface`/`Propose & Gate`, `plan` → `Document`/`Propose & Gate`, `execute` → `Execute` when verified)—and read [`action-calibration-playbooks.md`](./references/action-calibration-playbooks.md) for domain playbooks and [`worked-scenarios.md`](./examples/worked-scenarios.md) for end-to-end examples:

| `Act` Mode | When Context Calls For It | What `Act` Produces |
|---|---|---|
| **`Probe`** *(Epistemic Test)* | Key facts are missing/unverified AND safe read-only checks can test the hypothesis now. | Execute non-destructive reads, searches, or diagnostics, then loop immediately back to `Observe → Orient`. |
| **`Surface`** *(Chat Synthesis)* | User wants findings, explanation, audit, triage, or *"what should we do next?"*; or mutation isn't requested. | Present verified findings, root-cause orientation, and prioritized **Next Logical Step(s)** in chat—zero system mutation. |
| **`Document`** *(Durable Artifact)* | Goal is a plan, ADR, spec, runbook, investigation summary, or cross-session handoff. | Write/update clean markdown or doc artifacts capturing findings, trade-offs, and sequenced next actions without altering runtime code. |
| **`Propose & Gate`** *(Staged Action)* | Action has high/irreversible blast radius, crosses architectural/prod boundaries, or faces an unknowable business fork. | Formulate the **exact** concrete action (diff preview, command, or 2–3 ranked options with `(Recommended)`), state risk/impact, and pause for go-ahead. |
| **`Execute`** *(Pragmatic Change)* | User mandate is to build/fix + orientation is verified + scope is bounded and reversible. | Apply the minimal targeted code/config/command change, then **immediately verify** (`Act → Observe`) via tests, checks, or diffs. |

### 4. ACT *(Deliver Concrete Action Clarity & Close the Loop)*
Whichever mode you selected, obey two non-negotiable laws:
1. **Zero Passive Indecision:** Never end a non-mutating turn (`Surface`, `Document`, `Propose & Gate`) with vague shrugs (*"Let me know what you want to do"*). Always specify:
   - **The Next Logical Action:** Exactly what should happen next and *why* it tests or advances the goal.
   - **Ownership:** Whether the AI can execute it on approval, or a human/external team owns it.
2. **Closed Feedback Hook (`Act → Next Observe`):**
   - If **`Execute`**: Run verification immediately in the same turn when practical and report the observed result.
   - If **`Surface` / `Document` / `Propose & Gate`**: State the **Validation Signal**—what metric, test, check, or decision confirms the move and drives the next cycle.

---

## Output Cadence (Match Weight to Complexity)

Choose between two presentation gears so OODA sharpens thinking without adding ceremony:

### Gear 1: `Natural Cadence` *(Default for focused or fast-tempo turns)*
Run OODA internally (including silent `Probe` loops). Respond in concise, natural prose that cleanly communicates:
1. **What's Actually Happening** *(Observed facts + Oriented root meaning)*
2. **Action Taken or Recommended Next Logical Step** *(Calibrated to mode)*
3. **Verification / Next Signal** *(What proved it, or what to check/confirm next)*

### Gear 2: `Explicit OODA Brief` *(Use when `problem-triage` is invoked explicitly, on tangled multi-factor problems, or when asked to step back and orient)*

```markdown
### OODA Brief: [Concise Problem or Goal]

- **Observe (Signal & Gaps):** [Verified facts, key evidence, and any remaining unknowns]
- **Orient (Meaning & Assumptions):** [Root cause or situational model, invalidated assumptions, constraints, and focal point]
- **Decide (Hypothesis — Mode: `[Surface | Document | Propose & Gate | Execute]`):** [Chosen course of action and why this mode fits intent, certainty, and risk]
- **Act (Action Taken / Next Logical Step):** [Delivered findings, doc path, staged proposal, or executed + verified change]
- **Next Observe (Feedback Signal):** [Concrete signal, test, or decision that validates this step or triggers the next loop]
```

---

## Loop Hygiene & Anti-Thrashing Rules
- **2-Strike Re-Orientation Rule:** Never attempt a 3rd blind `Execute` fix after 2 failed attempts ("shotgun debugging"). Step down immediately to `Probe` or `Surface / Propose & Gate`, list falsified hypotheses explicitly, and rebuild `Orient` from scratch.
- **Re-Calibrate Every Turn:** Context shifts dynamically across a conversation. Re-evaluate the `Act` mode on every turn—do not stay stuck in `Execute` when the user pivots to a strategic question, and do not stay in `Surface` once the user says *"Go ahead and apply it."*
- **Tempo Over Size:** Prefer one small, reversible, high-information step that proves or disproves a hypothesis over a sprawling multi-file gamble built on unverified assumptions.
