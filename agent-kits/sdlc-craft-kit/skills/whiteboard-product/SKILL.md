---
name: whiteboard-product
description: >-
  Use when manually brainstorming a raw, unstructured idea before formal
  product framing—sorting tangled technical and non-technical thoughts into a
  disposable whiteboard.md scratchpad.
disable-model-invocation: true
user-invocable: true
---

# Whiteboard Product (`whiteboard-product`)

## Outcome Owned
Give you a deliberate, low-pressure brainstorming space to dump raw, half-formed thoughts—mixing product ideas, technical hunches, and open worries—and sort them into a clean, disposable **`whiteboard.md`** scratchpad you can optionally attach later when framing a product.

## Hard Non-Committal Locks
- **Manual-Only & Scratchpad-Scoped:** Never write `product.md`, ADRs, slices, or source code from this skill. Write or update **only** `whiteboard.md` (using [`whiteboard.template.md`](./references/whiteboard.template.md)).
- **No Premature Commitment:** Nothing in `whiteboard.md` locks scope or architecture—early technical hunches stay clearly marked as unverified ideas so they stop competing for working memory without trapping later choices.

## Context Recovery
1. Check whether `whiteboard.md` already exists in the workspace; read it if present so new thoughts build on prior notes.
2. Read [`whiteboard.template.md`](./references/whiteboard.template.md).

## Collaboration Flow
1. **Welcome Messy Input As-Is & Echo Back First:** Let the user dump unorganized thoughts, bullet fragments, or technical guesses without forcing a formal template upfront. Play back what you heard in `3–5` plain sentences first so any misunderstanding is caught immediately.
2. **Spot "Want vs. Should Want":** When buzzwords or convention phrasing appear (*"scalable"*, *"modern"*, *"I should probably..."*), gently ask: *"If you didn't have to justify this to anyone, what would you actually want?"*
3. **Sort Visibly Into Four Clear Buckets:**
   - **Core Pain & Raw Ideas:** What everyday problem or friction keeps surfacing.
   - **Candidate Shapes & Splits:** `1–2` possible ways to scope or split the idea (calling out if it looks like two separate tools or a tiny script).
   - **Parked Technical Hunches:** Stack ideas, APIs, or implementation thoughts captured visibly so you do not lose them, marked clearly as *not locked*.
   - **Open Threads to Clarify Next:** `2–4` concrete questions worth answering before committing to a product spec.
4. **Propose Angles, Never Interrogate Blankly:** Offer `0–2` focused clarifying prompts paired with `(Recommended)` guesses to help you pinpoint what you want to build, then update `whiteboard.md` once you want a checkpoint saved (or immediately if you say `"save"` / `"express"`).

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Later | Required Action |
| :--- | :--- | :--- |
| *"Turn the brainstorm straight into `product.md`."* | Locks half-baked assumptions before you have picked a shape. | Keep output in disposable `whiteboard.md` until you decide to frame it. |
| *"Discard technical hunches completely during brainstorming."* | Forces you to hold those ideas in working memory and interrupts flow. | Capture technical hunches visibly in a *Not Locked* bucket. |
| *"Ask 10 open-ended discovery questions."* | Creates blank-page fatigue before the core idea is even clear. | Propose `1–2` concrete shapes with `(Recommended)` guesses instead. |
