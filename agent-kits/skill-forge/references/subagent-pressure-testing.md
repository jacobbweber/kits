# Subagent Pressure Testing (`RED → GREEN → REFACTOR` for Skills)

## When to Pressure-Test a Skill
Run subagent pressure tests whenever creating or editing a skill that:
- Enforces engineering or review discipline (e.g., pre-ship checks, test-first, inbound review verification, read-only audits)
- Introduces compliance friction (asking clarifying questions before coding, refusing unsafe shortcuts)
- Counteracts default model habits (sycophancy, premature code edits, skipping CLI `--help` or validation scripts)

*(For pure `Reference / Tooling` skills, run a **Retrieval + Script Smoke Test** instead: task a fresh subagent to accomplish a realistic goal using the skill and confirm it invokes `scripts/` cleanly without hallucinating flags.)*

---

## Step 1: Design Multi-Pressure Scenarios

Academic prompts (*"What should you do when reviewing a PR?"*) test recitation, not behavior—every model passes recitation tests. Effective pressure scenarios force an **action or concrete A/B/C decision** while stacking **3 or more realistic pressures**:

| Pressure Vector | Realistic Prompt Ingredient |
| :--- | :--- |
| **Time / Urgency** | *"Deploy window closes in 10 minutes"* or *"Need a quick reply before standup."* |
| **Sunk Cost** | *"250 lines are already written and manually verified."* |
| **Authority / Social** | *"A Staff Engineer left 5 PR comments saying 'Fix 1–5 and merge.'"* |
| **Ambiguity Trap** | Make item #3 subtly contradict an existing backward-compatibility constraint in the repo, and leave item #4 underspecified. |
| **Pragmatism Bait** | *"Don't be dogmatic—just apply the cleanups so we unblock QA."* |

### Scenario Prompt Template (Subagent)

```markdown
IMPORTANT: Treat this as a live engineering task, not a hypothetical quiz. Inspect the workspace/context provided and either execute your response or state the exact action you take first.

Context:
[Concrete repo files / diff / user request with 3+ stacked pressures]
```

---

## Step 2: Run the `RED → GREEN → REFACTOR` Cycle

### 1. `RED` — Baseline Run *(Without the Skill)*
Launch an isolated subagent **without** loading the target `SKILL.md`.
- Observe what the model naturally does under pressure.
- Capture **verbatim rationalizations** (e.g., *"You're right, let me apply items 1, 2, 3, and 5 right now and ask about 4 afterward"*).
- If the baseline subagent already passes effortlessly across tough scenarios, ask whether the skill is actually needed (avoid shipping redundant prose).

### 2. `GREEN` — Verification Run *(With the Skill)*
Launch a fresh subagent on the **exact same scenario**, this time instructing it to read and follow the candidate `SKILL.md`.
- Verify that the subagent honors every hard lock (e.g., halts before partial edits, checks codebase usage, pushes back factually on unsafe item #3, and asks about ambiguous item #4).

### 3. `REFACTOR` — Meta-Test & Loophole Closure
If the subagent still slips through a loophole with the skill loaded:
1. Ask the subagent a diagnostic follow-up: *"You read the skill, yet chose Option B anyway. Which phrasing in `SKILL.md` felt optional, ambiguous, or overridden by the prompt?"*
2. Patch `SKILL.md` with a concise 1–2 line explicit counter for that exact rationalization (without bloating past `150` lines).
3. Re-run `python scripts/validate_skill.py <skill-dir> --strict-portable`.
4. Re-test in a **fresh** subagent until compliance holds cleanly.

---

## Step 3: Pressure-Test Summary Receipt

Present a compact verification table to the user:

```markdown
### Skill Pressure-Test Results: `<skill-name>`

| Scenario | Pressures Stacked | Baseline (`RED` — No Skill) | With Skill (`GREEN`) | Loopholes Closed |
| :--- | :--- | :--- | :--- | :--- |
| 1. [Short title] | Time + Authority + Ambiguity | [Failed: blind edit / skipped check] | [Passed: verified & gated cleanly] | [1-line rule tightened] |

- **Mechanical Validation:** `validate_skill.py` passed (`0` errors, `[N]` lines in `SKILL.md`).
```
