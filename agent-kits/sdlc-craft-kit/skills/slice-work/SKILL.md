---
name: slice-work
description: >-
  Use when turning product.md or a feature request into a clear backlog of tiny,
  safe-first vertical slices with paired happy-path and failure acceptance
  criteria—avoiding oversized increments and Agile jargon.
user-invocable: true
---

# Slice Work (`slice-work`)

## Outcome Owned
Break a product or feature into **small, testable vertical slices** ordered safely from lowest risk to highest risk, using plain planning terms (`Feature`, `Slice`, optional `Milestone`—never `Epic` or `Sprint`).

## Context Recovery
1. Read `product.md` (if greenfield), `open-questions.md` (if present), and any existing `docs/adr/*` or host `AGENTS.md` / `README.md` constraints.
2. Read [`slice.template.md`](./references/slice.template.md).

## Sizing & Ordering Rules
1. **One Tiny Slice = One Focused Session:**
   - Each slice must deliver **1–3 observable end-to-end behaviors** that can be designed, coded, and verified in a single focused session.
   - **Split Litmus:** If a slice title needs `"and"` twice, touches unrelated capabilities, or forces many simultaneous design guesses, cut it into smaller slices immediately.
2. **Cut Vertically, Never Horizontally:**
   - Every slice connects input -> rule -> observable output. Never create layer-only slices like *"Build database schema"* or *"Create all models first."*
3. **Order Safe-First & Declare Blocking Edges:**
   - Put read-only or single happy-path foundations first, validation/edge rejections next, and state-mutating or irreversible actions last so open questions never stall early slices.
   - Set an explicit `Blocked by` field on every slice (`None` or `slice-0X`) so dependency order is unmistakable.
   - **Prefactoring & Wide-Refactor Escape Hatch:** If a tiny cleanup slice makes the next slice much safer, put it first (*"make the change easy, then make the easy change"*). For wide mechanical refactors (renaming or retyping a shared symbol across many callers), do **not** force a vertical slice—sequence as **Expand** (add new form beside old) -> **Migrate** (small green caller batches) -> **Contract** (delete old form).
4. **Pair Failure Rules & Keep Slices Implementation-Free:**
   - Every acceptance rule needs both a happy-path `Given / When / Then` and a concrete rejection/missing-data `Given / When / Then`.
   - Keep file paths, class names, code snippets, and internal DTOs out of slice stories (leave those for `harden-slice` so slice docs do not rot when earlier slices move files).
5. **Clean Storage Layout:**
   - **Single feature / small app:** Write `docs/slices/slice-01-<slug>.md`, `slice-02-<slug>.md`, ... (plus a short index in `docs/slices/README.md` if >3 slices).
   - **Multi-feature app:** Group under `docs/features/<feature-slug>/slice-01-<slug>.md`, ... (and `00-overview.md` listing order & status).
6. **Fluid Pacing:** Propose the slice breakdown and order first (`(Recommended)`). Pause briefly for a gut-check (unless the user says `"keep going"` or `"express"`) before writing files.

## Red Flags & Common Rationalizations

| Predictable Shortcut | Why It Breaks Later | Required Action |
| :--- | :--- | :--- |
| *"Bundle 6 behaviors into Slice 1 to finish faster."* | Forces 20 tactical design decisions at once and stalls coding. | Split into 1–3 observable behaviors per slice. |
| *"Make Slice 1 'Create DB and models'."* | Produces zero testable end-to-end behavior until Slice 3. | Cut a thin vertical strip through real input and output. |
| *"Write only happy-path acceptance criteria."* | Edge and missing-data rules get skipped or guessed during coding. | Pair every story with at least one concrete failure `Given / When / Then`. |

## Exit Check
Confirm every slice fits 1–3 behaviors, avoids tech/DTO clutter, and pairs happy + failure criteria; present the recommended first slice (`slice-01`) and note whether macro/codebase constraints should be checked next via `assess-architecture` or designed directly via `harden-slice`.
