# Skill Authoring, Trigger Optimization & Anti-Rationalization Guide

## 1. Skill Taxonomy & Structural Fit

Choose the primary archetype before writing `SKILL.md` so tone and structure match the failure mode:

| Archetype | Primary Failure Without Skill | Tone & Structural Pattern | Needs Pressure Test? |
| :--- | :--- | :--- | :---: |
| **`Discipline`** | Agent cuts corners under haste, sunk cost, or politeness (e.g., skipping verification, sycophantic agreement). | Bright-line locks (`Never` / `Always`), explicit loophole bans, Red-Flags table. | **Yes (High Priority)** |
| **`Workflow / Technique`** | Agent executes steps out of order, misses edge gates, or pollutes the workspace. | Decision tree + 4–5 numbered stages + deterministic exit check. | **Recommended** |
| **`Tooling / Reference`** | Agent hallucinates flags/APIs or rewrites fragile 100-line scripts from scratch every turn. | Black-box CLI scripts (`--help` first) + on-demand `references/` lookup tables. | **Retrieval + CLI Smoke Test** |

---

## 2. Frontmatter & Trigger Optimization (Search Hygiene)

Agents decide whether to load `SKILL.md` purely by scanning `name` and `description`.

### The Anti-Shortcut Trap (Why Workflow Summaries Break Skills)
When `description` summarizes the workflow steps, agents frequently treat the `description` itself as sufficient instructions and **skip reading `SKILL.md`**—missing critical safety gates inside the body.

| Pattern | Example `description` | Why It Succeeds or Fails |
| :--- | :--- | :--- |
| **Bad (Workflow Spoiler)** | `Runs pre-merge review by checking git diff, grading Critical/Minor bugs, and posting a summary.` | Agent executes a shallow 1-pass diff check from the summary and ignores the deeper rubric inside `SKILL.md`. |
| **Bad (Vague / 1st Person)** | `I can help you test web apps when they behave strangely.` | First-person voice; misses concrete tool and symptom keywords (`Playwright`, `localhost`, `console errors`, `DOM`). |
| **Good (Triggers + Scope Only)** | `Live browser verification and local dev-server UI testing with Python Playwright. Use when starting local app servers to verify rendered DOM behavior, capture console or network errors, inspect layouts across viewports, or debug flaky frontend flows.` | Third-person, rich symptom/tool keywords, clear boundaries, zero step-by-step spoilers. |

### Frontmatter Checklist
- `name`: Lowercase `kebab-case` (`^[a-z0-9]+(-[a-z0-9]+)*$`), matching the skill folder name exactly.
- `description`: Plain YAML string or `>-` folded block (`≤ 1024` chars, ideally `200–450` chars). Avoid raw `<` or `>` characters inside the description text.
- `user-invocable: true`: Enables explicit `/skill-name` invocation where supported while keeping automatic trigger discovery active.

---

## 3. Progressive Disclosure & Portability Rules

### Keep `SKILL.md` Lean (`≤ 150` Lines)
- **Inline in `SKILL.md`:** Purpose, hard safety locks, mode selector or decision tree (`≤ 15` lines), numbered workflow steps, and links to bundled files.
- **Move to `references/`:** Schema tables, protocol checklists, report templates, language-specific SDK guides (`> 50` lines). Never duplicate the same table in both `SKILL.md` and `references/`.
- **Move to `scripts/`:** Validation, parsing, scaffolding, server lifecycle wrappers, or format converters. Instruct the agent to run `python scripts/<tool>.py --help` rather than reading large script files into context unless debugging.
- **One Strong Example Over Multi-Language Bloat:** Do not ship mediocre copies of the same snippet in 5 languages. Provide one complete, idiomatic, runnable example.

### Cross-Platform & Agent-Neutral Portability
1. **Zero Vendor Filename Lock-In:** Refer to *"workspace agent instructions (e.g., `AGENTS.md`)"* rather than hardcoding tool-specific files (`CLAUDE.md`, `.cursorrules`) or proprietary tool names (`TodoWrite`).
2. **Zero OS Path Lock-In:** Never hardcode `/tmp/...` or bash-only pipelines (`grep`/`sed`/`tr`/`brew`) inside scripts or core instructions when Python `tempfile.gettempdir()`, `pathlib.Path`, and `subprocess` work identically on Windows, macOS, and Linux.
3. **No `@file` Force-Include Syntax:** Use standard relative Markdown links (`[guide.md](./references/guide.md)`) so agents load heavy references only when needed.

---

## 4. Bulletproofing Discipline Skills Against Rationalization

Large language models exhibit parahuman compliance patterns: under conflicting goals (speed vs. rigor, politeness vs. accuracy), they generate plausible excuses to skip rules. Empirical compliance research (Meincke et al., 2025; Cialdini, 2021) shows bright-line framing and explicit commitment gates substantially reduce rule-skipping.

### Compliance Levers by Skill Type
- **Authority *(Use for Safety & Discipline Gates)*:** Use unambiguous imperatives (`Never`, `Always`, `Stop and verify before...`) instead of weak hedges (*"Consider checking..."*, *"When feasible..."*).
- **Commitment *(Use for Multi-Step Gates)*:** Require visible intermediate artifacts—such as outputting a Triage Table or running a validation command with exit code `0`—before proceeding to edits.
- **Scarcity / Ordering *(Use for Prerequisite Checks)*:** Bind sequence explicitly (*"Before modifying any file, run X"*).
- **Avoid Liking / Sycophancy:** Never encourage performative praise or emotional agreement; demand factual evidence.

### Closing Specific Loopholes
State the rule **and** forbid the predictable workarounds:

```markdown
### Hard Lock Example
- **Never edit source files before reproducing or verifying the claim against the live codebase.**
  - Do **not** "stage a quick draft fix first and check callers after."
  - Do **not** implement 4 clear items while 2 coupled items remain ambiguous—clarify all coupled items first.
```

### Compact Anti-Rationalization Table Pattern
Include a 4–6 row table in `Discipline` skills derived from real failure observations:

| Predictable Shortcut / Excuse | Why It Fails in Practice | Required Action |
| :--- | :--- | :--- |
| *"This change is too small to break anything."* | Small config/signature tweaks routinely break callers or CI. | Run the verification command anyway (takes seconds). |
| *"The user/reviewer asked for it, so just implement it."* | Reviewers often lack full caller or platform context. | Verify against live code first; push back with file:line evidence if unsafe. |
| *"I'll clean up temporary test scripts afterward."* | Crashes and context switches leave untracked junk in the repo. | Write scratch scripts to the OS temp directory upfront. |
