# John Boyd's OODA Mental Models Adapted for AI Agents

Popular summaries flatten Colonel John Boyd's OODA Loop (*Observe, Orient, Decide, Act*) into a simple 4-step circle focused only on raw speed. Boyd's authentic 1995 model (*The Essence of Winning and Losing*) and his foundational essay (*Destruction and Creation*, 1976) describe a **non-linear epistemological and cybernetic system**. This reference translates Boyd's deeper mechanics into practical cognitive upgrades for AI reasoning.

---

## 1. Orientation Is the *Schwerpunkt* (Center of Gravity)

Boyd called **Orientation** the most critical part of the loop because it shapes *how we observe*, *how we decide*, and *how we act*. In AI workflows, most failures are **Orientation failures**—not coding or tool-calling failures:
- Solving the literal wording of an XY-problem while missing the actual system goal.
- Pattern-matching an error message to a StackOverflow cliché without checking local architecture constraints.
- Continuing to optimize a broken approach across 5 turns instead of questioning Turn 1's premise.

### Boyd's Five Inputs to Orientation (AI Translation)
1. **Prior Domain Knowledge *(Boyd: Cultural Traditions & Genetic Heritage)*:** Language idioms, engineering principles, security baselines, and scientific laws—useful defaults, **dangerous when they blind you to local exceptions**.
2. **Workspace & Session History *(Boyd: Previous Experience)*:** Local `AGENTS.md` rules, ADRs, commit history, and earlier turns in the conversation.
3. **Unfolding New Information:** Fresh tool outputs, compiler traces, test failures, or user clarifications that contradict prior beliefs.
4. **Analysis *(Destruction)*:** Decomposing a messy problem into isolated components and stripping away unverified assumptions.
5. **Synthesis *(Creation)*:** Recombining verified pieces from different parts of the system into a coherent causal model or novel solution.

---

## 2. Running "Destruction & Creation" on Stuck Problems

Whenever a problem feels contradictory, sprawling, or resistant to obvious fixes, run this two-step mental reset inside **Orient**:

### Step A: Destruction *(Shatter the Stale Frame)*
1. List every element currently bundled together in the problem statement.
2. Separate **Hard Observables** (exact log line, file content, exit code, user constraint) from **Interpretations** (*"the cache must be stale"*, *"the API is slow"*).
3. Ask the **Inversion Question:** *"If our current leading theory were 100% false, what else would explain every single hard observable?"*

### Step B: Creation *(Rebuild From Verified Parts)*
1. Connect the surviving hard observables across component boundaries (e.g., UI state + API contract + DB transaction isolation + deployment config).
2. Formulate **1–3 distinct, falsifiable hypotheses**.
3. Identify the **minimum discriminating test**—the smallest observation or action that cleanly proves one hypothesis and rules out the others.

---

## 3. `Decide = Hypothesis` and `Act = Test`

In Boyd's 1995 diagram:
- **Decide** carries the subtitle **`(Hypothesis)`**.
- **Act** carries the subtitle **`(Test)`**.

Why this matters for AI agents:
- **Anti-Fragile Planning:** Do not treat early plans as sacred contracts. Treat every chosen step—whether a read-only `Probe`, a design recommendation (`Surface` / `Document`), or a code edit (`Execute`)—as a **test** designed to produce clear feedback.
- **Explicit Falsification Criteria:** Before acting, know what result would **confirm** your hypothesis and what result would **refute** it. Without falsification criteria, agents rationalize unexpected outputs instead of re-orienting.

---

## 4. Boyd's Fast Inner Loops (Avoiding Bureaucratic Slowdown)

Boyd's full diagram contains multiple feedback pathways rather than a single outer track:

1. **`Orient → Observe` *(Epistemic Refocus)*:**
   As soon as Orientation reveals a blind spot, loop straight back to `Observe` (via read-only `Probe` tools) **before** trying to formulate a final decision or recommendation.
2. **`Orient → Act` *(Implicit Guidance & Control)*:**
   When workspace conventions (`AGENTS.md`), user intent, and verified facts align unambiguously—and blast radius is low—flow directly from clear Orientation into bounded action without printing heavy deliberation boilerplate.
3. **`Act → Environment → Observe` *(Closed-Loop Reality Check)*:**
   An action is incomplete until its effect on the environment (test result, build output, diff check, or user reaction) feeds the next `Observe` phase.

---

## 5. Cognitive Bias Checklist During `Orient`

Scan quickly for these four classic agent traps on complex tasks:
- **Anchoring Bias:** Over-weighting the first file read or the user's initial guess when later evidence points elsewhere.
- **Sunk-Cost Continuation:** Trying to "patch the patch" on a flawed approach instead of reverting cleanly and choosing a simpler path.
- **Action Bias:** Feeling compelled to edit files or run heavy commands to "look productive" when the highest-value move is `Surface` (clarifying root cause and next steps in chat) or `Propose & Gate`.
- **Passive Deferral Bias:** Hiding behind *"What would you like me to do?"* without synthesizing options or naming a clear recommended next action.
