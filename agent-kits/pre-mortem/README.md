# Pre-Mortem (`pre-mortem`)

A strictly **read-only adversarial pre-ship stress test skill** combining **Gary Klein's Prospective Hindsight (Pre-Mortem Obituary)**, **FMEA reliability analysis**, **STRIDE security threat modeling**, and **Tiger / Paper Tiger / Elephant triage**.

---

## Why This Skill Exists

Standard code and design reviews suffer from politeness and confirmation bias—everyone defends what they just built. Waiting for production or a live demo to expose broken assumptions is expensive.

`pre-mortem` gives you **controlled Productive Failure upfront**:
- **Assumes failure already happened:** Writes a crisp failure obituary first to break confirmation bias.
- **Dual-lens attack (`FMEA × STRIDE`):** Hunts both accidental operational failures (mid-flight crashes, empty-data fail-open, open DB transactions) and security/blast-radius failures (secret leaks, auth bypass, over-privileged identities).
- **Zero checklist noise:** Separates real blockers (**Tigers**) from low-risk distractions (**Paper Tigers**) and unspoken organizational traps (**Elephants**), ending with a clear `GO` / `GO WITH MITIGATIONS` / `NO-GO` verdict.

---

## Four Target Lenses

| Lens | Hint | What It Attacks |
| :--- | :--- | :--- |
| **`design`** | `design` | Trust boundaries, split ownership, stale caches, state gaps, crash/retry consistency. |
| **`pr`** | `pr` | Edge inputs, races, partial cleanup, auth bypass, secret log leaks, risky migrations. |
| **`infra`** | `infra` | Destructive IaC/script blast radius, non-interactive hangs, DDL vs. runtime grants, 2 AM rollback. |
| **`demo`** | `demo` | Cold-start/sealed services, dirty rehearsal data, VPN drops, visible UI scars, tough Q&A traps. |

---

## Package Contents

```text
pre-mortem/
├── README.md                                  # Overview, installation & optional helper prompts (this file)
├── SKILL.md                                   # Self-contained Agent Skill (Read-only lock, 4 lenses, 4-step adversarial protocol)
├── references/
│   ├── fmea-stride-and-lenses.md              # Full FMEA x STRIDE matrix, Infra/Demo checklists, Tiger/Paper-Tiger/Elephant rubric
│   └── premortem-report-template.md           # Clean 75–90% STE Obituary + Findings + Verdict template
└── examples/
    └── worked-scenarios.md                    # 3 adversarial walkthroughs (Async Design, Infra Cleanup Script, Live Demo)
```

---

## Installation

Copy this self-contained skill folder into your target environment (no separate `.prompt.md` files needed):

- **Antigravity / `.agents`-compatible tools:**
  Copy `pre-mortem/` into `.agents/skills/pre-mortem/` (workspace) or `~/.agents/skills/pre-mortem/` (global).
- **VS Code / GitHub Copilot:**
  Copy `pre-mortem/` into `.github/skills/pre-mortem/`.
- **Claude Code / Cursor:**
  Copy `pre-mortem/` into `.claude/skills/pre-mortem/` or `.cursor/skills/pre-mortem/`.

---

## Optional Helper Prompts (Copy-Paste Reference Starters)

Invoke via `/pre-mortem` or paste directly into chat:

- **Before Locking an Architecture or Stage 4 Design (`design`):**
  `"Use pre-mortem (design) in read-only mode to attack [doc/increment path]—assume it failed in production and surface the Tigers, Paper Tigers, Elephants, and Verdict."`
- **Before Merging a Pull Request (`pr`):**
  `"Use pre-mortem (pr) to stress-test my current git diff for empty-input fail-open bugs, race conditions, partial failure cleanup, and secret leaks."`
- **Before Running an Infra or Cleanup Change (`infra`):**
  `"Use pre-mortem (infra) to stress-test [Terraform plan / script] for destructive blast radius, credential edge cases, and 2 AM rollback traps."`
- **Before a High-Stakes Live Demo (`demo`):**
  `"Use pre-mortem (demo) to review my demo flow and local/staging setup—what is most likely to break on screen or trip me up in executive Q&A?"`
