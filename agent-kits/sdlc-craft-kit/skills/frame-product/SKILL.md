---
name: frame-product
description: >-
  Use when shaping a raw product idea, clarifying fuzzy business intent,
  identifying hidden approver blockers, or setting scope walls before slicing
  work—producing a concise tech-free product.md and open-questions.md.
user-invocable: true
---

# Frame Product (`frame-product`)

## Outcome Owned
Produce a crisp, shallow-yet-clear **1-page `product.md`** (plus `open-questions.md` for unresolved rules) that anchors **who** has the failing moment, **what** success looks like, and **where scope stops**—with **zero technical assumptions**.

## Context Recovery
1. Check the workspace for existing notes, `product.md`, or `open-questions.md`.
2. Read [`product.template.md`](./references/product.template.md) and [`open-questions.template.md`](./references/open-questions.template.md).

## Execution Rules
1. **Peel Solution Nouns Back to Pain:** When the user starts with a container noun (*"I want a portal / dashboard / agent"*), propose `2` concrete guesses at the failing everyday moment and the plain human verbs needed to fix it.
2. **Test for Multi-Product Splits & Appetite:** Call it out early if the idea bundles two separate products (different actors, schedules, or trust boundaries) or only needs a small script rather than a full app.
3. **Enforce the Tech-Free Product Line:** Keep programming languages, databases, frameworks, tables, classes, and API endpoints completely out of `product.md`. **Litmus test:** if a sentence names a tool or data schema, remove or park it for later architecture/design.
4. **Find Hidden Blockers & Weaponize Out of Scope:** Include quiet stakeholders (Security, Platform, Audit, Compliance) who can block rollout, and name tempting Week-2 features explicitly in `Out of Scope`.
5. **Frontier Question Rule & Fact-Lookup Split:** Finding facts from existing workspace files is AI's job; product decisions are the user's job. Never ask a follow-up question whose answer depends on an earlier unsettled fork—settle upstream forks first, ask `0–2` forks max with `(Recommended)`, and word each question so `"yes"` accepts the recommendation. Park unresolved workplace rules in `open-questions.md` with a safe working assumption so slicing can move forward immediately.
6. **5-Line Alignment Playback & Fluid Pacing:** Before writing `product.md`, present a tight 5-line check (`Outcome` / `User` / `Why Now` / `Success` / `Out of Scope`) so the user can confirm or tweak in seconds (or write directly if the user says `"keep going"` or `"express"`). Keep teaching explanations in chat only—zero template comments or `TODO` stubs in saved files.

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Later | Required Action |
| :--- | :--- | :--- |
| *"Mention the database or API stack in `product.md` for clarity."* | Smuggles technical assumptions into requirements before slices exist. | Strip tool/schema nouns; keep `product.md` strictly observable behavior. |
| *"Leave `Out of Scope` blank or generic."* | AI builds extra adjacent features during coding. | Name 2–4 specific tempting adjacent features you will refuse to build now. |
| *"Wait for every stakeholder answer before moving on."* | Traps momentum over non-blocking details. | Park unknowns in `open-questions.md` with a safe default assumption. |

## Exit Check
Verify `product.md` fits cleanly, contains zero tech-stack nouns or placeholders, and has explicit `Out of Scope` items, then summarize `product.md`, any parked `open-questions.md` items, and `0–2` forks (`(Recommended)`).
