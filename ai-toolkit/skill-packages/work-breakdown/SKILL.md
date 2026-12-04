---
name: work-breakdown
description: >-
  Evidence-driven software work breakdown and single-ticket delivery for existing
  codebases and shared-authority teams. Use when clarifying a desired outcome
  inside an unfamiliar or brownfield repository, mapping an engineering feature
  to buildable technical tickets and time-bounded spikes, refining one ticket
  just in time, reconciling partial prototypes or stale docs with live code, or
  implementing a single approved ticket without scope creep.
argument-hint: "[goal | map | refine | reconcile | implement] [outcome, feature, ticket, or paths]"
user-invocable: true
---

# Evidence-Driven Software Work Breakdown (`work-breakdown`)

## Purpose
Turn broad outcomes or messy in-progress work inside an existing codebase into evidence-backed **Product Goals**, **Engineering Feature Overviews**, **Technical Tickets**, and **Spikes**—delivering one verified ticket at a time without outrunning codebase facts or stakeholder authority.

---

## Hard Engineering Locks
- **Code First, Evidence Cited:** Inspect live repository code and docs before proposing structure. When code and docs disagree, trust the code, cite exact file paths/symbols, and flag the drift.
- **3-Tier Epistemic Separation:** Separate **Confirmed facts** (verified in code/docs), **Proposals** (marked `Proposed` until confirmed by an authorized person), and **Unknowns** (left visibly open). Never invent components or guess answers to complete a flow or template.
- **Authority & Approval Gate:** Flag decisions requiring product, domain, security, or platform authority. Present breakdowns, maps, reconciliations, and refined tickets in chat for review first—do **not** create/edit repo docs or write code until approved.
- **Spikes Beat Speculation:** When an unknown blocks a sound design, propose a bounded investigation using [`spike-template.md`](./references/spike-template.md) rather than inventing implementation details. Never assume access to a live system or permission to mutate it, and never expose secrets in examples or findings.
- **Just-In-Time (JIT) & Single-Ticket Brake:** Do not write detailed designs for later tickets before their prerequisites and decisions settle. Never treat a feature map as permission to implement all tickets at once, and never start the next ticket without checking with the user.

---

## Five Operating Modes

| Mode | When to Use | Template / Output Shape |
| :--- | :--- | :--- |
| **`1. Goal`** (`goal`) | Know the user/business need, unsure what software work it requires in this repo. | [`product-goal-template.md`](./references/product-goal-template.md) + candidate features |
| **`2. Map`** (`map`) | Chosen one engineering capability; need end-to-end flow, references, and ticket/spike map. | [`engineering-feature-template.md`](./references/engineering-feature-template.md) |
| **`3. Refine`** (`refine`) | Chosen one ticket (or blocking unknown) from a reviewed feature map. | [`technical-ticket-template.md`](./references/technical-ticket-template.md) or [`spike-template.md`](./references/spike-template.md) |
| **`4. Reconcile`** (`reconcile`) | Docs, prototypes, or partial code already exist and need alignment with the real goal. | Epistemic audit + smallest clean feature/ticket map |
| **`5. Implement`** (`implement`) | One ticket's scope is understood and explicitly approved for coding. | Focused code + tests + related docs + verification report |

---

## Mode Execution Protocols

### Mode 1: Find the Product Goal & Candidate Engineering Features (`goal`)
1. Inspect relevant codebase areas and docs first. Explain the desired outcome in plain language without prescribing a premature solution.
2. Identify who experiences the need, `In scope` / `Out of scope` boundaries, confirmed safety/security/operational constraints, and open questions (naming who can answer them) per [`product-goal-template.md`](./references/product-goal-template.md).
3. Identify candidate engineering features: coherent capabilities the software may need, how each fits the existing system, and which open questions could change the breakdown. Do **not** assume one feature per layer, screen, or component, and do not assume every goal needs multiple features.
4. Separate confirmed facts, proposals, and unknowns, recommend a sensible first feature with reasoning, and stop for review before writing files.

### Mode 2: Map One Engineering Feature (`map`)
1. If the user provides a reference feature overview/tickets, borrow its **organization** as a structural model—never as evidence that this feature needs the same architecture.
2. Inspect live code and prepare a proposed overview following [`engineering-feature-template.md`](./references/engineering-feature-template.md): `Goal`, `Reference implementations` (verified pattern + its limits), `End-to-end flow` (labeling proposed steps and leaving unknown steps open), `Tickets`, `Proposed design decisions`, `Open questions`, and `Definition of done`.
3. Identify existing capabilities to reuse. Allow independently verifiable technical tickets without forcing fake user-facing splits; add a time-bounded spike only when an unknown blocks a decision.
4. State each ticket's purpose, real dependencies, and verification path. Recommend a sensible first ticket, flag authority-gated decisions, and stop for approval.

### Mode 3: Refine One Ticket or Spike (`refine`)
1. Read the feature overview, prior decisions, reference tickets, and target source files.
2. Draft **one** focused unit using [`technical-ticket-template.md`](./references/technical-ticket-template.md) (`Story`, `Background`, `Scope`, `Acceptance criteria`, `Tests`, `Docs`, `Open questions`)—or [`spike-template.md`](./references/spike-template.md) if an unknown blocks design.
3. State the likely layer, dependencies, existing pattern to reuse (and why), and **what this ticket explicitly does not do**.
4. Make acceptance criteria observable across happy-path, boundary/failure, and security/safety outcomes. Recommend whether plan mode helps for complex behavior, and stop until scope is approved.

### Mode 4: Reconcile Existing Work (`reconcile`)
1. Inspect all existing docs, prototypes, and partial code alongside live repo conventions.
2. Classify what each artifact actually represents: product goal, engineering feature, ticket, verified fact, unapproved proposal, or unresolved question. Surface contradictions, stale assumptions, and gaps without treating prior drafts as approved.
3. Propose the smallest useful feature and ticket map showing what to reuse, revise, keep as background, or investigate via a spike—neither preserving an existing layout just because it exists nor discarding working parts blindly.
4. Recommend the next focused step and pause before editing, moving, or deleting anything.

### Mode 5: Implement One Approved Ticket (`implement`)
1. Confirm live code and the approved ticket still agree. If they diverge or a hidden blocker appears, stop and surface it instead of guessing or expanding scope.
2. Explain the main changes in plain language, then implement **only** this ticket following existing project patterns. Add focused automated tests and update directly related docs.
3. Run the smallest useful verification. Report what passed, what remains unverified, and what the result proves—then **stop** before touching the next ticket.

---

## Red Flags & Rationalizations to Block

| Tempting Shortcut | Required Action Instead |
| :--- | :--- |
| *"I'll invent the missing worker/table so the flow diagram looks complete."* | Leave unknown steps visibly open and record the blocking question or spike. |
| *"I'll write full specs for all 6 tickets upfront to save time."* | Keep the feature map lightweight; refine later tickets only after prerequisites settle. |
| *"Every ticket must be a user-facing persona story."* | Allow focused technical tickets whenever they are independently verifiable and purposeful. |
| *"The feature map was approved, so I can code Tickets 1–3 in one pass."* | Implement **one** approved ticket, verify it, report honestly, and wait for sign-off. |
