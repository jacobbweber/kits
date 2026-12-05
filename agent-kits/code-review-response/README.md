# Code Review Response (`code-review-response`)

A disciplined, non-sycophantic **inbound code review triage and verification skill** for evaluating PR comments against live codebase reality before changing code.

---

## Why This Skill Exists

Default AI assistants handle code review feedback poorly: they reply *"You're absolutely right! Great catch!"* and immediately rewrite code—often breaking indirect callers, dropping backward-compatibility guards documented in `git blame`, or building elaborate features on dead YAGNI code paths.

`code-review-response` enforces **engineering judgment over performative agreement**:
- **Verifies before mutating:** Checks live call sites, runtime version floors, tests, and `git log` history before accepting any comment.
- **Halts on coupled ambiguities:** Clarifies underspecified items upfront instead of landing half-baked partial edits.
- **Pushes back with file:line evidence:** Separates valid fixes (`Accept & Fix`) from unsafe or YAGNI suggestions (`Push Back`) and sequentializes verified changes one by one.

---

## Package Contents

```text
code-review-response/
├── README.md                                          # Overview, installation & optional helper prompts
├── SKILL.md                                           # Self-contained 5-step inbound review protocol (<= 150 lines)
├── references/
│   └── triage-pushback-and-gh-replies.md              # Triage Matrix, 6 pushback grounds, tone calibration & gh CLI threads
└── examples/
    └── worked-scenarios.md                            # 3 walkthroughs (Mixed PR, Ambiguous Batch, Clean Retraction)
```

---

## Installation

Copy `code-review-response/` into your target environment (zero `.prompt.md` shims required):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/code-review-response/` or `~/.agents/skills/code-review-response/`
- **VS Code / GitHub Copilot:** `.github/skills/code-review-response/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/code-review-response/`, `.claude/skills/code-review-response/`, or `.codex/skills/code-review-response/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/code-review-response` or paste directly into chat:

- **Triage Pasted PR Comments:**
  `"Use code-review-response to verify these review comments against our codebase—build the Triage Matrix, flag any caller regressions or YAGNI creep, and pause on anything ambiguous before editing."`
- **Triage & Reply to a Live GitHub PR:**
  `"Use code-review-response to pull inline review comments from PR #[number], verify each against live callers and git history, apply valid fixes sequentially with tests, and draft factual thread replies."`
