# Skill Forge (`skill-forge`)

A self-contained, tool-agnostic **skill architecture, hardening, validation, and subagent pressure-testing kit** for building portable `SKILL.md` packages that trigger accurately, stay under context budgets, and resist agent shortcutting.

---

## Why This Skill Exists

Writing a `SKILL.md` from scratch without structural guardrails usually produces one of three failures:
1. **Workflow Spoilers in `description`:** Summarizing the steps in YAML frontmatter causes agents to follow the 1-line summary and skip reading `SKILL.md` altogether.
2. **Context Bloat & Vendor Lock-In:** 600-line monoliths stuffed with hardcoded `CLAUDE.md` / `/tmp` assumptions and inline schemas that burn tokens on every turn.
3. **Untested Discipline Rules:** Polite advice (*"please verify before editing"*) collapses the moment an agent faces time, authority, or sunk-cost pressure.

`skill-forge` solves all three through **3-tier progressive disclosure**, **deterministic Python CLI scaffolding & validation**, and **`RED → GREEN → REFACTOR` subagent pressure testing**.

---

## Three Operating Modes

| Mode | When to Use | Outcome |
| :--- | :--- | :--- |
| **`Author`** | Creating a brand-new standalone skill package | Clean directory layout (`SKILL.md <= 150 lines`, `references/`, optional `scripts/`), validated mechanically. |
| **`Harden`** | Auditing or refactoring an older, bloated, or vendor-locked skill | Extracted `references/`, anti-shortcut `description`, explicit rationalization counters, zero broken links. |
| **`Pressure-Test`** | Stress-testing a discipline or workflow skill before shipping | Baseline (`RED`) vs. skill-enabled (`GREEN`) subagent comparison under 3+ stacked pressures. |

---

## Package Contents

```text
skill-forge/
├── README.md                                          # Overview, CLI usage, installation & helper prompts
├── SKILL.md                                           # Self-contained Agent Skill (3 modes, progressive disclosure, locks)
├── references/
│   ├── authoring-and-rationalization-guide.md         # Archetypes, anti-shortcut frontmatter, portability & loophole closing
│   └── subagent-pressure-testing.md                   # RED-GREEN-REFACTOR multi-pressure scenario design & meta-testing
└── scripts/
    ├── scaffold_skill.py                              # Zero-dependency CLI generator for new portable skill folders
    └── validate_skill.py                              # Deterministic validator (frontmatter, <=150 lines, links, portability)
```

---

## Deterministic CLI Utilities

```bash
# Scaffold a new portable skill package
python scripts/scaffold_skill.py my-skill-name --path ./ai-toolkit/skill-packages --with-scripts

# Validate a single skill (including strict vendor-portability check)
python scripts/validate_skill.py ./ai-toolkit/skill-packages/my-skill-name --strict-portable

# Validate every SKILL.md across an entire repository
python scripts/validate_skill.py --all ./ai-toolkit/skill-packages --strict-portable
```

---

## Installation

Copy `skill-forge/` into your target environment (zero `.prompt.md` wrapper files required):

- **`.agents`-compatible tools (Antigravity, etc.):** `.agents/skills/skill-forge/` or `~/.agents/skills/skill-forge/`
- **VS Code / GitHub Copilot:** `.github/skills/skill-forge/`
- **Cursor / Claude Code / Codex:** `.cursor/skills/skill-forge/`, `.claude/skills/skill-forge/`, or `.codex/skills/skill-forge/`

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/skill-forge` or paste directly into chat:

- **Author a New Skill (`Author`):**
  `"Use skill-forge (Author) to design, scaffold, and validate a new portable skill package for [capability] with progressive-disclosure references."`
- **Harden & Clean Up an Older Skill (`Harden`):**
  `"Use skill-forge (Harden) to audit [path/to/skill]—strip vendor lock-in, fix any workflow spoilers in description, get SKILL.md under 150 lines, and pass validate_skill.py."`
- **Subagent Stress Test (`Pressure-Test`):**
  `"Use skill-forge (Pressure-Test) to run a RED-GREEN-REFACTOR subagent pressure test against [path/to/skill] under combined urgency, authority, and ambiguity pressures."`
