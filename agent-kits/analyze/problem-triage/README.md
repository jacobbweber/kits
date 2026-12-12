# Problem Triage: Situational Reasoning & Context-Calibrated Action (`problem-triage`)

A portable, progressive-disclosure **Agent Skill** adapting Colonel John Boyd's authentic **OODA Loop** (*Observe → Orient → Decide → Act*) for AI agents, coding assistants, research workflows, debugging, incident triage, and technical strategy.

## Why This Skill Exists

Most AI agent loops (such as raw **ReAct**) suffer from two opposite failure modes when faced with ambiguous or shifting problems:
1. **Execution Bias (`Act = Mutate`):** Jumping straight from surface symptoms to unrequested file edits, speculative fixes ("shotgun debugging"), or high-blast-radius commands without first orienting on root causes or user intent.
2. **Passive Indecision:** When told *not* to edit code prematurely, swinging to vague summaries (*"Here are some thoughts—let me know what you'd like to do!"*) without ever determining what the concrete next action should be.

`problem-triage` fixes both by separating **Action Clarity** (*always* determining the highest-leverage next logical step) from **Action Execution Mode** (*calibrating how `Act` manifests based on what OODA is being used for*).

---

## The 5 Context-Calibrated `Act` Modes

During **Decide**, the skill evaluates **User/Domain Intent × Epistemic Certainty × Blast Radius** (plus optional shorthand hints `explore`, `triage`, `plan`, or `execute`) to select the right expression of `Act`:

| Mode | Context Fit | What "Taking Action" Looks Like |
|---|---|---|
| **`1. Probe`** *(Epistemic Test)* | Key facts are missing, locally inspectable, and read-only safe | Runs non-destructive reads/searches/diagnostics and loops immediately back to `Observe → Orient`. |
| **`2. Surface`** *(Chat Synthesis)* | Research, audits, explanations, code reviews, or *"what should our next step be?"* | Delivers verified findings, root-cause orientation, and prioritized **Next Logical Steps** directly in chat—zero mutation. |
| **`3. Document`** *(Durable Artifact)* | Roadmaps, ADRs, engineering plans, runbooks, or investigation logs | Captures structured findings, trade-offs, and sequenced actions in markdown/docs without altering runtime systems. |
| **`4. Propose & Gate`** *(Staged Action)* | High/irreversible blast radius, production state, or major design fork | Stages the **exact** recommended action (diff preview, command, or ranked options with `(Recommended)`) and pauses for approval. |
| **`5. Execute`** *(Pragmatic Change)* | Explicit build/fix mandate + verified orientation + bounded reversible scope | Applies the minimal surgical change and **immediately verifies** (`Act → Observe`) via tests, checks, or diffs. |

---

## Package Contents

```text
problem-triage/
├── README.md                                    # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                     # Self-contained Agent Skill (4-phase protocol, 5 Act modes, cadences, loop hygiene)
├── examples/
│   └── worked-scenarios.md                      # 4 end-to-end scenarios showing Context -> Act calibration
└── references/
    ├── action-calibration-playbooks.md          # Domain playbooks (Research, Debugging, SRE, Architecture, Build)
    └── boyd-mental-models.md                    # Boyd's Destruction & Creation, Implicit Guidance, Hypothesis/Test
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `problem-triage/` into `.agents/skills/problem-triage/` (workspace) or `~/.agents/skills/problem-triage/` (global).
- **VS Code / GitHub Copilot:**
  Copy `problem-triage/` into `.github/skills/problem-triage/`.
- **Claude Code / Cursor:**
  Copy `problem-triage/` into `.claude/skills/problem-triage/` or `.cursor/skills/problem-triage/`.

---

## Two Output Gears

1. **Natural Cadence *(Default)*:** Runs the OODA loop internally (including silent `Probe` reads) and replies in crisp, natural prose covering *what is actually happening*, *the calibrated action / next logical step*, and *the verification signal*—zero ceremonial fluff.
2. **Explicit OODA Brief *(When explicitly requested or on complex multi-factor triage)*:** Outputs a structured 5-line **OODA Brief** (`Observe`, `Orient`, `Decide [Mode]`, `Act`, `Next Observe`) so humans and agents share an explicit situational dashboard.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/problem-triage` or paste directly into chat:

- **Exploratory / Next-Step Triage (`explore` → `Surface`):**
  `"Use problem-triage (explore) to investigate why webhook retries are duplicating orders and surface our prioritized next steps—don't edit code yet."`
- **Break Out of a Stalled Debugging Loop (`triage`):**
  `"Use problem-triage (triage) with an Explicit OODA Brief: we bumped connection pool size twice and checkout still hangs under load. Step back, challenge our assumptions, and orient."`
- **Architecture & Decision Documentation (`plan` → `Document`):**
  `"Use problem-triage (plan) to evaluate whether we should split worker queues by tenant and document the recommended path in an ADR."`
- **High-Stakes Operational Gate (`Propose & Gate`):**
  `"Use problem-triage to inspect stuck migration locks and stage the exact safe recovery steps for my approval before running anything."`
