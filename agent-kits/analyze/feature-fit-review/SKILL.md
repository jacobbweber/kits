---
name: feature-fit-review
description: >-
  Check a feature draft, spec, or ADR set written outside a codebase against the
  live repository and the external system it touches, before backlog work starts.
  Use when a draft may not match the app's real data model, permission rules,
  workflows, or conventions. Turns the draft into a claim ledger, traces the
  closest working feature, checks each claim against code, repo rules, and the
  external platform, sorts every mismatch, and rewrites the draft in the repo's
  own doc conventions after user approval. Source drafts stay unchanged.
argument-hint: "<path to draft folder or file> [optional: target repo area, external system docs]"
user-invocable: true
---

# Feature Fit Review (`feature-fit-review`)

## Purpose

A draft written without the code looks complete but rests on guesses: table names, roles, who can see what, how
approvals work. This skill finds the guesses that everything else depends on, checks them with evidence, and
produces a corrected draft that a senior developer can trust.

## Inputs and context recovery

- The draft files (overview, open questions, ADRs, external API notes). Read them in full.
- The repo's agent rules (`AGENTS.md`, `.github/instructions/`), architecture docs, and any domain model docs.
- The repo's existing feature-doc and ADR folders, to learn their conventions.
- The external system's API facts, from the draft or official docs.

## Hard rules

- **Read-only until the gate in step 5.** Never edit the source drafts. Write corrected copies only where the user
  approves.
- **Code beats docs.** When code and repo docs disagree, trust the code and report the drift.
- **Cite evidence.** Every finding names a file and symbol, or an external doc section.
- **Do not decide for stakeholders.** An answer drafted from code is `Proposed`, never `Answered`.
- Write in plain technical English: short sentences, active voice, exact identifiers.

## Workflow

1. **Build the claim ledger.** Turn the draft into numbered, testable claims. Group them as: data and storage,
   roles and permissions, visibility, approvals, flows and lifecycle, terms, external platform behavior, status and
   process. Use [fit-report-templates.md](./references/fit-report-templates.md).
2. **Trace the closest working feature.** Find the existing feature most like the new one. Follow one real action
   end to end: page or API → service → validation → persistence → background job → external call → recorded result.
   This shows the contract every similar feature must meet. Note its shortcuts and demo-only parts, so they are not
   copied by mistake.
3. **Check what everything else depends on.** For each claim, run one targeted search against three sources, in
   this order:
   - **Code:** what exists today (types, enums, tables, registrations).
   - **Repo rules:** what is required (agent rules, domain model docs, security rules).
   - **External platform:** what is physically possible (write semantics, identity rules, permissions).

   Start with the checks in [load-bearing-checks.md](./references/load-bearing-checks.md).
4. **Classify every finding.** Use exactly one class:
   - `Aligned` — matches; keep it.
   - `Draft error` — the draft is wrong; fix it in the rewrite.
   - `Repo drift` — repo docs disagree with repo code; report it, do not fix it here.
   - `Missing capability` — the app cannot do this yet; list it as new work.
   - `Open decision` — nobody has decided; add a question with its decider and a **Blocks** tag
     (`Code`, `Demo`, or `Prod`).
5. **Report and gate.** Show the alignment summary, the findings table, and the question changes. Stop. Ask where
   the corrected docs go, which repo conventions to follow, and what to leave out. Do not write before the answer.
6. **Rewrite in the repo's conventions.** Create the approved files:
   - Set the status to `Draft — pending alignment review` until the `Code`-blocking questions are answered.
   - Add a "How this fits the app today" section: concept-to-code mapping table, existing rules that apply,
     what does not exist yet, and reference implementations to copy.
   - Mark carried-over ADRs as `Proposed` and use the repo's ADR format.
   - Keep question IDs stable; add new IDs only at the end; add the **Blocks** column and a summary.
   - Replace a stale increment plan with a candidate order that starts with a demo-able slice.
   - End with a "Changes from the first draft" table.
7. **Verify.**
   - Every relative link in the new files resolves.
   - The source drafts are unchanged.
   - `git status` shows only the intended new files.
   - The **Blocks** summary matches the table rows.

## Guardrails and common traps

- **Trusting the analog too much.** The closest feature may contain temporary shortcuts (for example, the requester
  becomes the owner, or approval is a temporary self-approval). Copy the structure, not the shortcuts.
- **Missing the platform's own rules.** Visibility, approver order, and cross-user view rules usually live in core
  shared code, not in the feature folder. Search for them by name.
- **Assuming a concept has storage.** A role in the draft (for example "viewer") may have no field, enum value, or
  table in the app. Check the enum or schema before you accept it.
- **Treating repo drift as a draft error.** If repo docs say one thing and code does another, report both. Do not
  silently pick one in the rewrite.
- **Marking the draft ready too early.** If any `Code`-blocking question is open, the draft is not ready for
  backlog decomposition.
- **Rewriting the source.** Keep the original as the record of the first draft.

## Output shape

Use the report and rewrite templates in [fit-report-templates.md](./references/fit-report-templates.md). End with
one or two next moves, such as cutting the backlog from the first demo-able slice.
