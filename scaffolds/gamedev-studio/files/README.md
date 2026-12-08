# AI Game Studio Scaffold (Unreal Engine 5.8 + Blender 5.2)

A genre-agnostic, Stage-Gate Unreal Engine 5.8 + Blender 5.2 production framework engineered so a non-technical Creative Director can guide creative vision while the AI agent handles architecture, metrics, asset routing, engine mechanics, verification, and studio bookkeeping.

---

## Quick Start

1. **Run the Studio Health Check:**
   ```powershell
   pwsh -File tools/audit-project.ps1
   ```
2. **Kick Off Any New Game (`creative-director-intake`):**
   - Ask your AI partner to start the **Creative Director Discovery Intake**.
   - Answer plain-English trade-off choices across 5 short stages (Feelings -> 3Cs Camera/Controls -> Core Loop -> Visual/Audio Tone -> Scope & Gate 1).
   - Your partner populates `docs/studio/{VISION,METRICS,ROADMAP,SYSTEMS,ASSETS}.md` and proposes **Slice `S01` (Gate 1 3Cs Prototype in a `Gym_` map)**.
3. **Iterate via Playable Gates & Playtest Cards:**
   - Every slice builds on an isolated branch (`slice/SXX-<slug>` or `night/SXX-<slug>`), passes automated PIE verification, and produces a 60-second **Playtest Card** in `docs/board/review/`.

---

## Repository Layout

```text
AGENTS.md                            # Studio operating contract (<= 120 lines)
.agents/
├── rules/                           # Engine & asset pipeline invariants
└── skills/                          # Discipline operating manuals (<= 200 lines each)
docs/
├── studio/                          # Living bibles: VISION, METRICS, ROADMAP, SYSTEMS, ASSETS, STATE
├── slices/                          # 2-Layer Slice Specs (SXX-<slug>.md)
└── board/                           # review/ (Playtest Cards), inbox/, archive/, templates/
tools/
├── audit-project.ps1                # Mechanical line-budget, frontmatter & toolchain audit
├── unreal/                          # Native UE 5.8 MCP HTTP/PS helpers & viewport capture
└── blender/                         # Headless Blender 5.2 contact-sheet renderer & builders/
```
