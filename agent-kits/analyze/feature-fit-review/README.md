# Feature Fit Review

A personal skill that checks a feature draft against a live codebase before backlog work starts.

## What it solves

A feature draft written without the code can look complete and still rest on wrong guesses about tables, roles, visibility, approvals, and the external platform. This skill turns the draft into testable claims, checks the claims the rest depend on, sorts every mismatch, and rewrites the draft in the repo's own conventions. The source draft is never changed.

## Files

| File | Purpose |
| :--- | :--- |
| [SKILL.md](./SKILL.md) | The 7-step workflow, the approval gate, and guardrails |
| [references/load-bearing-checks.md](./references/load-bearing-checks.md) | The first searches to run against code, repo rules, and the external platform |
| [references/fit-report-templates.md](./references/fit-report-templates.md) | Claim ledger, findings report, question tracker, and rewrite templates |

## Install

Copy this folder into your agent's skill directory (the agent finds it by its `SKILL.md` frontmatter):

- **GitHub Copilot CLI / Personal:** `~/.copilot/skills/feature-fit-review/` (or `.github/skills/feature-fit-review/` per repo)
- **Antigravity / `.agents`-compatible tools:** `.agents/skills/feature-fit-review/` or `~/.agents/skills/feature-fit-review/`
- **Claude Code / Cursor:** `.claude/skills/feature-fit-review/` or `.cursor/skills/feature-fit-review/`

## Optional Helper Prompts

- `/feature-fit-review <path-to-draft-folder>`
- `/feature-fit-review <path-to-draft-folder> — focus on ownership and visibility`
- `"Review my feature overview and open questions against this repo and tell me what does not fit."`

## Works well with

- `codebase-xray` — run `trace` first if you do not know the closest existing feature.
- `assess-architecture` or `slice-work` — run after this skill, on the corrected draft.
