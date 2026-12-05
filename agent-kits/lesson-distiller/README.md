# Lesson Distiller (`lesson-distiller`)

A portable, progressive-disclosure **Agent Skill** for capturing hard-won debugging insights, workflow breakthroughs, and AI corrections while they are fresh—routing every lesson to its **Smallest Right Home** without causing `AGENTS.md` bloat, context rot, or corporate data leakage.

---

## Why This Skill Exists

Most AI "memory" habits fail in one of two ways:
1. **Lost Gold:** You solve a brutal bug or uncover a sharp design rule, close the chat, and repeat the same mistake two weeks later.
2. **Rule Bloat & Context Rot:** You dump every lesson into `AGENTS.md` until it balloons to 400 lines of contradictory prose—diluting attention and making AI *worse* at following your most important rules.

`lesson-distiller` solves both with **Critique-First Mining**, a **6-Tier Routing Ladder**, a **Work-to-Personal Sanitization Gate**, and a built-in **`Prune & Consolidate`** maintenance mode.

---

## Two Modes + The 6-Tier "Smallest Right Home" Ladder

- **`Distill` *(Default)*:** Run at the end of a session to mine chat history, diffs, or raw notes into 1–5 concrete candidates and pause for your 1-line pick before writing anything.
- **`Prune & Consolidate` *(`prune` hint)*:** Audit bloated `AGENTS.md`, `instructions.md`, `docs/solutions/`, and `skills/` to merge duplicates, delete stale rules, and offload prose rules to tests/linters.

| Tier | Destination | Use When |
| :---: | :--- | :--- |
| **0** | **Drop** | One-off typo, transient outage, or behavior models already handle well. |
| **1** | **Test / Linter / Script** | Catchable mechanically—never write English prose for what automation enforces 100%. |
| **2** | **`docs/solutions/` or `docs/references/`** | Non-obvious API quirk or solved root cause (0 tokens loaded until needed). |
| **3** | **Patch Existing `SKILL.md`** | Tightens an existing workflow step or craft heuristic (1–3 line diff). |
| **4** | **Thin Guardrail in `AGENTS.md`** | Universal cross-cutting invariant (`AGENTS.md` kept `≤ 150` lines). |
| **5** | **New Atomic Skill Package** | Repeatable 3+ step workflow reused across tasks or repositories. |

---

## Package Contents

```text
lesson-distiller/
├── README.md                                  # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                   # Self-contained Agent Skill (Distill + Prune, 6-tier ladder, sanitization)
├── references/
│   ├── routing-and-hygiene-rubric.md          # Deep 6-tier criteria, Linter Litmus Test, line budgets, 8-point sanitization checklist
│   └── solution-and-skill-templates.md        # 75–90% STE skeletons for Solution Notes, Portable Exports, and Atomic Skills
└── examples/
    └── worked-scenarios.md                    # 4 end-to-end scenarios (API Quirk, Skill Patch, Sanitized Export, Quarterly Prune)
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `lesson-distiller/` into `.agents/skills/lesson-distiller/` (workspace) or `~/.agents/skills/lesson-distiller/` (global).
- **VS Code / GitHub Copilot:**
  Copy `lesson-distiller/` into `.github/skills/lesson-distiller/`.
- **Claude Code / Cursor:**
  Copy `lesson-distiller/` into `.claude/skills/lesson-distiller/` or `.cursor/skills/lesson-distiller/`.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/lesson-distiller` or paste directly into chat:

- **End-of-Session Capture (Default `Distill`):**
  `"Use lesson-distiller to mine this session and recent diffs into a Critique-First Candidate Table routed to each lesson's Smallest Right Home—pause before editing files."`
- **Work-to-Personal Safe Export (`portable`):**
  `"Use lesson-distiller (portable) to extract and sanitize the generic engineering pattern we just solved so I can carry it safely to my personal toolkit."`
- **Repo-Local Capture Only (`repo`):**
  `"Use lesson-distiller (repo) to capture what we just learned about [bug/quirk] in its smallest right home inside this repo."`
- **Quarterly Rule Hygiene (`prune`):**
  `"Use lesson-distiller (prune) in read-only audit mode first to check AGENTS.md, docs/solutions/, and skills/ for bloat, duplicates, and prose rules that belong in tests or linters."`
