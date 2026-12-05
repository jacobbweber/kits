# Contextual Action Calibration Playbooks (`Act` by Context)

In an AI OODA loop, **knowing the right action to take** is mandatory on every cycle, while **mutating files or external systems** is conditional on context. Use this reference when calibrating `Decide → Act` across nuanced domains or mixed-intent prompts.

---

## 1. The Two-Layer Context Model

What `Act` means on any cycle is determined by combining **Domain Context** (what kind of problem OODA is serving) with **Turn Context** (`Intent × Epistemic Certainty × Blast Radius`):

| Domain / Workflow | Primary Goal of the Loop | Default `Act` Modes | When `Act` Shifts to `Execute` |
|---|---|---|---|
| **Research, Audits & Code Reviews** | Advance human understanding & surface blind spots | `Probe` → `Surface` (or `Document` for reports) | Only if user explicitly follows up with *"apply those fixes"* |
| **Debugging & Root-Cause Triage** | Collapse uncertainty & isolate true fault | `Probe` → `Surface` (if advisory) or `Execute` (if asked to fix & root cause is proven) | Once a falsifiable root cause is verified **and** user wants the fix applied |
| **Incident Response / Production SRE** | Stabilize blast radius safely under time pressure | `Probe` → `Propose & Gate` (or `Surface` runbook steps) | Only for pre-authorized, low-risk, reversible mitigations |
| **Architecture, Specs & Roadmaps** | Align trade-offs & lock durable decisions | `Probe` → `Surface` (options) or `Document` (ADR / plan) | When asked to scaffold a bounded Proof-of-Concept (`Execute`) |
| **Feature Build & Refactoring** | Deliver working, verified software increments | `Probe` → `Execute` (with immediate test `Observe`) | Default when mandate is explicit and design contracts are clear |
| **Product, Strategy & Operations** | Challenge stale assumptions & sequence bets | `Surface` or `Document` (decision memo / next-step table) | N/A unless automating a concrete workflow/script |

---

## 2. Detailed Playbooks by Scenario

### Playbook A: "Investigate / Explain / What Should We Do?" *(Exploratory & Advisory)*
- **Example Prompts:** *"Look into why memory spikes on worker nodes and tell me our options"*, *"Audit our auth flow"*, *"Help me figure out the next steps for migrating this API."*
- **Trap to Avoid:** Editing code or rewriting configs uninvited just because you spotted a bug during `Orient`.
- **Calibrated Flow:**
  1. Run silent **`Probe`** steps (read source, configs, logs, git history) until the mechanism is verified.
  2. Choose **`Surface`** (in chat) or **`Document`** (if a persistent report/plan was requested).
  3. Structure `Act` around **Actionable Understanding**:
     - State the verified finding / root cause clearly.
     - Rank the **1–3 Next Logical Steps** (e.g., *Immediate Stabilization*, *Root Fix*, *Follow-up Verification*), naming exact files/components involved so execution is frictionless if the user says *"Do #1."*

### Playbook B: Tangled Debugging or Stalled Troubleshooting
- **Example Prompts:** *"We tried increasing timeouts twice and tests still flake—help"*, *"Fix this intermittent race condition."*
- **Trap to Avoid:** Guessing a 3rd superficial patch ("shotgun debugging") without falsifying the broken mental model.
- **Calibrated Flow:**
  1. **Orient (Destruction):** List what previous attempts assumed (e.g., *"Assumed network latency, falsified because local mock also times out → points to deadlock or unclosed stream"*).
  2. If root cause is **not yet proven**: `Act` = **`Probe`** (run a minimal reproduction, inspect lock ordering, or add temporary read-only diagnostic inspection). If local execution isn't possible, `Act` = **`Surface`** the exact diagnostic probe for the user to run.
  3. Once root cause **is proven** and mandate is *"fix it"*: `Act` = **`Execute`** (minimal surgical fix + regression test) → immediately **`Observe`** test output.

### Playbook C: High-Blast-Radius or Irreversible Operations
- **Example Prompts:** *"Clean up the orphaned database migrations"*, *"Roll back prod deployment"*, *"Refactor the shared public SDK interface."*
- **Trap to Avoid:** Treating user urgency as carte blanche to run destructive, public-API-breaking, or hard-to-reverse actions without a release gate.
- **Calibrated Flow:**
  1. Orient on exact blast radius, downstream consumers, and rollback path.
  2. `Act` = **`Propose & Gate`**:
     - Present the **exact command, migration step, or diff summary** ready to execute.
     - State **Expected Effect**, **Blast Radius / Risk**, and **Rollback Plan** in 3 tight bullets.
     - Ask for explicit confirmation before executing.

### Playbook D: Autonomous / Long-Running Goal Loops (`/goal` or Multi-Step Missions)
- **Context:** User delegates an end-to-end objective requiring many self-directed cycles.
- **Calibrated Flow:**
  - Use **`Probe`** freely to build verified orientation before writing artifacts or code.
  - Use **`Execute`** for bounded, workspace-local deliverables requested by the goal, **always** pairing every mutation with an immediate verification step (`Act → Observe`).
  - Use **`Document`** + **`Surface`** to record synthesized research, architectural rationale, and clear next-step roadmaps when part of the goal is analytical or when external/human-owned follow-ups remain outside the workspace boundary.

---

## 3. Quick Litmus Test Before Finalizing `Act`

Ask these four questions in under 5 seconds during `Decide`:
1. **Did the user ask me to *do* it, *plan* it, or *understand* it?** Match the medium (`Execute` vs. `Document` vs. `Surface`) to their actual ask.
2. **Am I acting on verified evidence or a hunch?** If a hunch, downgrade `Execute` → `Probe` or `Propose & Gate`.
3. **Can this step be undone in 10 seconds if my hypothesis is wrong?** If no, downgrade `Execute` → `Propose & Gate`.
4. **If I am NOT mutating anything this turn, did I still name the exact Next Logical Action?** Ensure the user walks away with crystal-clear momentum, never a dead end.
