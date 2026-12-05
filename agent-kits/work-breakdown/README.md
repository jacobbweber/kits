# Evidence-Driven Software Work Breakdown (`work-breakdown`)

A portable agent skill, template pack, and prompt set for breaking down and delivering software work inside **existing (brownfield) codebases and shared-authority teams**—without hallucinating architecture, locking unverified guesses, or letting multi-ticket scope run off the rails.

---

## Why This Exists (And When to Use It vs. `sdlc-skill-framework`)

| Environment | Best Fit | Why |
| :--- | :--- | :--- |
| **Existing Enterprise Repo / Shared Authority** *(learning the codebase, leads/security own sign-off, partial docs/prototypes exist, ticket-driven PRs)* | **`work-breakdown`** *(this kit)* | Inspects code *first*, separates `Confirmed Fact` / `Proposed` / `Unknown`, cites reference implementations and their limits, spawns bounded **Spikes** for blockers, refines **1 ticket Just-In-Time**, and hard-stops after implementing 1 ticket. |
| **Greenfield App / Solo Full-System Ownership** *(building a brand-new service or owning all boundaries end-to-end)* | **`sdlc-skill-framework`** | Walks Stages 0–7 (`vision.md` → `product.md` → `architecture.md` → `Stage 4 Hardening` → `src/` → `tests/` → `operations-runbook.md`) when you have authority to lock every boundary upfront. |
| **Auditing Someone Else's Spec Draft** | **`feature-fit-review`** | Checks an already-written feature draft against live code, repo rules, and external platform limits before cutting tickets. |
| **Unfamiliar Repo Onboarding** | **`codebase-xray`** | Maps C4 architecture, doc-vs-code drift, and modification risk zones completely read-only before planning work. |

---

## Package Contents

| File | Purpose |
| :--- | :--- |
| [`SKILL.md`](./SKILL.md) | 5-mode agent workflow (`goal`, `map`, `refine`, `reconcile`, `implement`), epistemic locks, and scope brakes |
| [`references/product-goal-template.md`](./references/product-goal-template.md) | Clarifies one desired outcome, boundaries, constraints, open questions, and candidate capabilities |
| [`references/engineering-feature-template.md`](./references/engineering-feature-template.md) | Connects one capability to verified reference code, end-to-end flow, tickets/spikes, decisions, and DoD |
| [`references/technical-ticket-template.md`](./references/technical-ticket-template.md) | Focused buildable ticket with reused pattern, explicit non-goal boundary, observable criteria, and tests |
| [`references/spike-template.md`](./references/spike-template.md) | Time-bounded, safety-bounded investigation unit for unknowns that block design decisions |

---

## Installation

Copy this folder into your agent's skill directory:

- **Antigravity / `.agents`-compatible environments:** `.agents/skills/work-breakdown/` (workspace) or `~/.agents/skills/work-breakdown/` (global)
- **VS Code + GitHub Copilot:** `.github/skills/work-breakdown/` or `~/.copilot/skills/work-breakdown/`
- **Claude Code / Cursor:** `.claude/skills/work-breakdown/` or `.cursor/skills/work-breakdown/`

*(Even in environments without custom skills installed, you can copy the templates in [`references/`](./references/engineering-feature-template.md) and paste the standalone prompts below directly into any chat window.)*

---

## Optional Helper Prompts (Prompts for Breaking Down Software Work)

Use these prompts in order when starting from a broad goal. Use Prompt 4 when documents or plans already exist. Replace the bracketed text with what you know. It is fine to leave details unknown.

The [product goal template](./references/product-goal-template.md) describes the desired outcome. The [engineering feature template](./references/engineering-feature-template.md) is the main overview that connects the technical goal to its tickets. The [ticket template](./references/technical-ticket-template.md) and [spike template](./references/spike-template.md) describe individual pieces.

### 1. Find the product goal and engineering features

Use this when you know what people need but do not know what software work it requires.

```text
I want to achieve this outcome: [describe the need].

I am still learning this codebase. Review the relevant documents and code before proposing a
solution. Explain the outcome in plain language and identify the people who need it, boundaries,
and important open questions.

Then identify candidate engineering features: coherent capabilities the software may need to
provide to achieve the outcome. Explain what each capability is for, how it fits the existing
system, and which questions might change the breakdown. Do not assume one feature per layer,
screen, or component. Do not invent components just to fill a template.

Separate confirmed facts, proposals, and unknowns. Cite the evidence for codebase claims. Recommend
a sensible first feature and explain why. Present the proposed breakdown for review; do not
implement or change documents yet.
```

### 2. Map one engineering feature

Use this after choosing one capability. Give the assistant a reference overview if your repository has a useful one.

```text
Help me organize this engineering feature: [describe the capability and desired outcome].
Product context: [brief goal or link to its document].
Reference overview and tickets, if available: [paths or links].

Review the reference for its organization, then inspect the relevant code and documentation. Use
the reference as a model for the overview and ticket map, not as evidence that my feature needs the
same architecture or decisions.

Prepare a proposed engineering feature overview using these headings where they fit:
Goal, Reference implementations, End-to-end flow, Tickets, Proposed design decisions, Open
questions, and Definition of done.

Identify the technical pieces this system needs, including existing capabilities to reuse. For
each proposed ticket, state its purpose, dependencies, and how its result can be verified. Include
a time-bounded investigation only when an unknown blocks a decision. Identify a sensible first
ticket and explain why.

Label facts, proposals, and unknowns. Cite codebase evidence, avoid speculative detail, and flag
decisions that need a person with authority. Do not implement or create documents until I approve
the map.
```

### 3. Refine one ticket

Use this when you have chosen a ticket from a reviewed map.

```text
Help me refine this ticket: [ticket name or description].
Feature overview: [path or link].
Relevant prior decisions or reference tickets: [paths, links, or none].

Review the relevant code and feature context. Draft one focused ticket using: Story, Background,
Scope, Acceptance criteria, Tests, and Docs. State its likely layer, dependencies, and any open
questions. Explain what existing patterns it should reuse and why.

Make the acceptance criteria observable. Include important failure and safety cases. Distinguish
verified facts from proposed design and unanswered questions. If an unknown blocks a sound design,
recommend a small investigation rather than inventing an answer.

Explain the proposed work in plain language, including what it does not do. Recommend whether plan
mode would help for this ticket. Do not implement it until I approve the scope.
```

### 4. Reconcile existing work

Use this when you already have documents, prototypes, or partially implemented code.

```text
Help me reconcile this existing work with the goal: [describe the goal].
Existing documents and code: [paths or links].
Reference overview and tickets, if available: [paths or links].

Review the actual documents and code. Explain which material describes the product goal, an
engineering feature, a ticket, a verified fact, a proposal, or an unresolved question. Identify
contradictions, stale assumptions, and gaps without treating every existing decision as approved.

Propose the smallest useful feature and ticket map. Show what should be reused, revised, kept as
background, or investigated. Do not preserve an existing layout merely because it exists, and do
not assume it should be deleted or replaced.

Recommend the next focused step and explain why. Present the proposal before editing, moving, or
deleting anything.
```

### 5. Implement one approved ticket

Use this after the ticket is understood and its scope is approved.

```text
Implement the approved ticket: [path or link].
Relevant feature overview: [path or link].

First confirm the current code and ticket still agree. Explain the main changes in plain language,
then implement only this ticket. Follow existing project patterns, add focused tests for the
behavior, and update directly related documentation. Surface unexpected blockers instead of
guessing or expanding scope.

Run the smallest useful verification. Explain what passed, what remains unverified, and what the
result proves. Do not start the next ticket without checking with me.
```

For complex choices or uncertain behavior, use plan mode for the selected ticket before Prompt 5. Do not treat a whole feature map as permission to implement all tickets at once.
