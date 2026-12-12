---
name: code-review-response
description: >-
  Technical triage, codebase verification, and disciplined execution for inbound
  code review and pull request feedback. Use when receiving PR review comments,
  nitpicks, refactor requests, or reviewer critiques—especially when feedback is
  ambiguous, multi-item, potentially scope-creeping, or needs verification
  against live callers and git history before changing code.
user-invocable: true
---

# Code Review Response: Inbound Feedback Triage (`code-review-response`)

## Core Purpose
Evaluate and resolve inbound code review feedback through **codebase verification rather than social compliance**—fixing real defects cleanly one by one while pushing back factually on suggestions that break callers, violate YAGNI, or misread architectural constraints.

---

## Hard Discipline Locks
- **Zero Performative Agreement:** Never open with sycophantic filler (*"You're absolutely right!"*, *"Great catch!"*, *"Thanks for the great feedback!"*). State factual verification outcomes or apply the verified fix directly.
- **No Blind Edits Before Codebase Verification:** Treat external review comments as **hypotheses to verify**, not orders to execute blindly. Check live callers, tests, target runtime versions, and `git log` / `git blame` rationale before editing.
- **Halt on Ambiguous Batches:** If a multi-item review (`items 1–6`) includes unclear or mutually dependent items, **stop and clarify all ambiguous items first** before implementing partial changes that could conflict.
- **YAGNI Gate on "Build It Properly" Feedback:** When a reviewer asks to expand an unused or half-wired helper/endpoint into a full subsystem, grep for live callers first—if unused, propose deleting it rather than adding dead complexity.

---

## Five-Step Execution Protocol

Read [`references/triage-pushback-and-gh-replies.md`](./references/triage-pushback-and-gh-replies.md) for the Triage Matrix template, pushback phrasing patterns, and GitHub CLI (`gh`) thread commands.

### 1. Ingest Complete Feedback Without Reacting
Read every comment, diff hunk, and thread in full (via user paste or `gh api` PR comment fetch) before touching any file. Restate terse or implicit requests in concrete technical terms.

### 2. Verify Each Item Against Codebase Reality
For every comment, run 4 fast checks against the repository:
1. **Caller & Contract Check:** Search all call sites—does the suggested change break existing callers, public types, or serialization contracts?
2. **Historical Context Check:** Run `git log -S` or `git blame` on non-obvious code—was the current pattern deliberate for a platform quirk, race condition, or backward-compatibility floor?
3. **YAGNI Usage Check:** Is the target code path actually exercised in production?
4. **Scope & Direction Check:** Does an external reviewer's request contradict explicit architecture or product decisions owned by the user?

### 3. Classify & Surface the Triage Matrix
Assign each comment a clear disposition (`Accept & Fix`, `Push Back`, or `Clarify`).
- **Pause before editing** whenever any item is classified `Clarify` or `Push Back` (or conflicts with user-owned architecture decisions) so the user approves the plan first.
- If **all** items are unambiguous, verified valid fixes, display the compact Triage Matrix and proceed directly to Step 4.

### 4. Implement Sequentially & Verify Individually
Never batch 8 unrelated review edits into one untested Mega-Diff. Apply verified fixes in strict risk order:
1. **Blocking / Security / Correctness bugs**
2. **Mechanical cleanups** (imports, naming, types, dead-code removal)
3. **Structural refactors**

Run targeted tests and build checks after each logical fix to prove zero regressions.

### 5. Post Crisp Technical Replies
- **For Accepted Fixes:** Reply with the root cause and exact fix location (*"Fixed in `auth.ts:84`—added explicit expiry check and regression test."*).
- **For Technical Pushback:** Cite concrete `file:line` evidence, runtime constraints, or passing tests and ask a focused follow-up question.
- **If Proven Wrong After Pushing Back:** Correct course without defensiveness or long apologies (*"Verified against `parser.py:42`—your analysis holds because empty payloads bypass `normalize()`. Fixed and tested."*).
- **On GitHub PRs:** Reply inside each inline comment thread (`gh api .../comments/{id}/replies`), never as disconnected top-level PR comments.

*(See [`examples/worked-scenarios.md`](./examples/worked-scenarios.md) for three end-to-end review triage walkthroughs.)*
