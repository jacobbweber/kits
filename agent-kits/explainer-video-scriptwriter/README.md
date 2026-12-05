# Explainer Video Scriptwriter (`explainer-video-scriptwriter`)

A self-contained Agent Skill for generating high-engagement visual explainer video scripts and scene-by-scene visual/editing direction tables (inspired by Vox, Kurzgesagt, 3Blue1Brown, Veritasium, and short-form explainers).

## Contents

```text
explainer-video-scriptwriter/
├── README.md                      # Package overview & usage (this file)
├── SKILL.md                       # Core Agent Skill definition
└── references/
    └── style-presets.md           # Channel style presets (Vox, Kurzgesagt, 3Blue1Brown, Shorts)
```

## Installation

Copy this folder into your workspace or global skills directory:

- **Antigravity / `.agents`-compatible tools:** copy `explainer-video-scriptwriter/` into `.agents/skills/explainer-video-scriptwriter/`
- **VS Code / GitHub Copilot:** copy `explainer-video-scriptwriter/` into `.github/skills/explainer-video-scriptwriter/`

## Example Prompts

- *"Use `explainer-video-scriptwriter` to write a 5-minute Kurzgesagt-style script explaining how DNS resolution works."*
- *"Write a 60-second Shorts / Faceless Explainer script on why airplane windows are round."*
- *"Create a 3Blue1Brown-style visual essay explaining attention mechanisms in transformers."*
