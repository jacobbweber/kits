---
name: stakeholder-brief
description: >-
  Technical stakeholder communication and alignment skill built on BLUF (Bottom
  Line Up Front), the Minto Pyramid Principle, and SCQA. Use to convert messy
  technical context, architecture forks, or raw brain-dumps into calm async
  Teams/Slack/email updates, 1-page engineering decision memos/RFCs with honest
  trade-offs, or team-routed discovery question sheets tailored to executives,
  architects, or partner platform teams.
user-invocable: true
---

# Stakeholder Brief: BLUF Technical Communication (`stakeholder-brief`)

## Core Purpose
Turn raw engineering context, architecture trade-offs, or high-velocity brain-dumps into **calm, reader-first work communication** that drives clear decisions without oversharing, chronological rambling, or buried asks.

---

## Hard Default Locks
- **Chat-First (Read-Only by Default):** Output the finished, ready-to-copy brief directly in chat. Write to a file only if the user explicitly asks to save it.
- **Zero Fabrication:** Never invent metrics, timelines, owners, or external team commitments missing from the input or workspace. Mark missing facts clearly with `[Confirm: <specific detail>]`.
- **Answer First, Never Diary Order:** Kill chronological buildup (*"First I looked at X, then I tried Y..."*). Lead immediately with the conclusion, ask, or recommendation (**BLUF**).
- **75–90% Simplified Technical English (STE):** Short active sentences, plain verbs, zero corporate fluff, and spelled-out acronyms on first use for cross-team readers.

---

## Three Artifact Modes

Select one mode from the user's cue (default to `async` for short updates, `memo` for architecture/design choices, and `questions` for gathering answers from other teams):

| Mode | Best For | Core Structure |
| :--- | :--- | :--- |
| **`async`** | Teams, Slack, or email updates to managers, leads, or partner teams | **Bottom Line** → **Key Context (2–3 bullets)** → **Exact Ask + Owner + By When** → *(Optional Details)* |
| **`memo`** | 1-page engineering decision memo, RFC, or architecture fork review | **BLUF Recommendation** → **SCQA Context** → **2–3 Options (incl. Status Quo) + Failure Modes** → **Ops/Risk Impact** → **Decision & Owner** |
| **`questions`** | Meeting prep or async discovery checklist for partner platform/security teams | **1-Line Goal** → **Tables grouped strictly by Who Owns the Answer** (`ID`, `Sharp Question`, `What It Unblocks`) |

---

## Four-Step Execution Protocol

### 1. Ground & Calibrate Audience
- Read any referenced workspace docs or user brain-dump first.
- Identify the target audience and calibrate technical altitude using [`references/communication-frameworks.md`](./references/communication-frameworks.md):
  - **`exec` (Manager / Product / Leadership):** Business impact, delivery risk, scope trade-off, timeline, and decision required. Hide low-level code details.
  - **`architect` (Lead Architect / Peer Engineers):** System boundaries, concrete failure modes, non-functional requirements, and honest trade-offs.
  - **`platform` (Partner Ops / Security / Infra Team):** Exact endpoints, permissions, blast radius, conventions, and crisp yes/no or factual questions.

### 2. Invert to the Minto Pyramid (BLUF + SCQA)
- Extract the **single main takeaway or ask** and put it in the opening 1–2 sentences.
- Strip tangential side-ideas, debugging dead-ends, and defensive caveats—park any unresolved side-items briefly at the bottom if needed.
- For **`memo`** mode, always include **Status Quo (Do Nothing)** alongside your **Recommended Option** and at least one **Pragmatic Alternative**, naming the concrete failure mode of every option.

### 3. Draft Cleanly From Template
Read [`references/brief-templates.md`](./references/brief-templates.md) and populate the matching skeleton with concrete facts from the input (flagging any gaps with `[Confirm: ...]`).

### 4. Reader Stress-Check Before Outputting
Verify all four checks silently before responding:
- Can a busy reader grasp the bottom line and exact ask in **under 15 seconds**?
- Is every question routed to the **team that actually owns that answer**?
- Does the closing state a **concrete next step and owner** (never *"Let me know your thoughts"*)?
- Are all unverified numbers, dates, or assumptions visibly tagged `[Confirm: ...]`?

*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for three before-and-after examples.)*
