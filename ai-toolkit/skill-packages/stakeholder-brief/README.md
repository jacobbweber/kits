# Stakeholder Brief (`stakeholder-brief`)

A portable, progressive-disclosure **Agent Skill** for turning messy technical reality, architecture trade-offs, or fast brain-dumps into calm, executive-ready human communication built on **BLUF** (*Bottom Line Up Front*), the **Minto Pyramid Principle**, and **SCQA** (*Situation, Complication, Question, Answer*).

---

## Why This Skill Exists

Strong engineers often bury their main point at the bottom of a chronological story (*"First I checked X, then Y broke, which made me think of Z..."*), ask security questions to the wrong platform team, or present only one architecture option without trade-offs.

`stakeholder-brief` separates **technical thinking** from **reader-first communication**:
- Always leads with the **Bottom Line / Ask** (readable in under 15 seconds).
- Calibrates technical depth to the exact audience (`exec`, `architect`, or `platform`).
- Never fabricates metrics, dates, or commitments (tags missing details cleanly as `[Confirm: ...]`).
- Keeps chat-first read-only output by default so you can copy-paste straight into Teams, Slack, email, or an RFC doc.

---

## Three Built-In Modes

| Mode | Hint | What It Produces |
| :--- | :--- | :--- |
| **`async`** | `async` | Calm 5–10 line BLUF Teams/Slack/email update with an explicit ask, owner, and deadline. |
| **`memo`** | `memo` | 1-page SCQA + Minto Decision Memo comparing **Status Quo + Recommended + Alternative** with concrete failure modes. |
| **`questions`** | `questions` | Shareable discovery sheet grouped strictly by **Who Owns Each Answer** and **What It Unblocks**. |

---

## Package Contents

```text
stakeholder-brief/
├── README.md                                  # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                   # Self-contained Agent Skill (BLUF/Minto/SCQA, 3 modes, audience rules)
├── references/
│   ├── communication-frameworks.md            # BLUF, SCQA, Minto Pyramid, Audience Calibration Matrix, Anti-Oversharing rules
│   └── brief-templates.md                     # Clean 75–90% STE templates for Async Updates, Decision Memos, and Question Sheets
└── examples/
    └── worked-scenarios.md                    # 3 realistic before-and-after transformations
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `stakeholder-brief/` into `.agents/skills/stakeholder-brief/` (workspace) or `~/.agents/skills/stakeholder-brief/` (global).
- **VS Code / GitHub Copilot:**
  Copy `stakeholder-brief/` into `.github/skills/stakeholder-brief/`.
- **Claude Code / Cursor:**
  Copy `stakeholder-brief/` into `.claude/skills/stakeholder-brief/` or `.cursor/skills/stakeholder-brief/`.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/stakeholder-brief` or paste directly into chat:

- **Calm Manager / Team Update (`async` + `exec`):**
  `"Use stakeholder-brief (async exec) to turn my rough notes below into a crisp 5-line Teams/Slack update leading with the bottom line and exact ask: [notes]"`
- **1-Page Architecture Trade-Off Memo (`memo` + `architect`):**
  `"Use stakeholder-brief (memo architect) to compare Option A vs. Option B from our workspace docs, include Status Quo, and state where each option breaks."`
- **Cross-Team Discovery Sheet (`questions` + `platform`):**
  `"Use stakeholder-brief (questions platform) to group our open questions strictly by which team owns each answer and what each answer unblocks."`
