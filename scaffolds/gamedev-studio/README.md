# Game Studio Scaffold (`gamedev-studio`)

A **100% genre-agnostic, Stage-Gate Unreal Engine 5.8 + Blender 5.2 studio scaffold** engineered so a Creative Director can steer vision, feel, and playtests in plain English while the AI owns metrics, architecture, implied game basics, engine/asset pipelines, verification, and living project ledgers.

---

## What's Inside

```text
gamedev-studio/
├── README.md                                       # Kit guide, copy commands & helper prompts (this file)
└── files/                                          # Copy directly into your target game repository root
    ├── AGENTS.md                                   # Studio operating contract (<= 120 lines, Cold-Start Intake gate)
    ├── README.md                                   # Quick-start overview for the initialized repo
    ├── .gitignore                                  # UE 5, Blender, IDE & Python ignore rules
    ├── .agents/
    │   ├── rules/
    │   │   ├── unreal-game-architecture.md         # 4-block Game A-Frame + UE 5.8 stability invariants
    │   │   └── blender-to-unreal-pipeline.md       # Metric-to-cm scale, pivot order, UVs, UCX_ & visual QA rules
    │   └── skills/                                 # 8 lean discipline operating manuals (<= 200 lines each)
    │       ├── creative-director-intake/SKILL.md   # 5-stage zero-jargon MDA discovery & brainstorming interview
    │       ├── game-producer/SKILL.md              # Stage-Gate governance, ledger sync & Playtest Card triage
    │       ├── gameplay-3cs-and-feel/SKILL.md      # 3Cs tuning, Collision Channels, Action Timeline & Feedback Pyramid
    │       ├── art-direction-lookdev/SKILL.md      # Silhouette, 3-Tone Values, 60-30-10 color, PBR & Lumen/VSM budgets
    │       ├── unreal-mcp-core/SKILL.md            # UE 5.8 native MCP (:8000/mcp) + Blueprint DSL & WP save rules
    │       ├── blender-asset-pipeline/SKILL.md     # Blender 5.2 headless builder & contact-sheet QA workflow
    │       ├── capability-scout/SKILL.md           # JIT research -> Gym_ prove-out -> Tier 2 specialist skill
    │       └── skill-refiner/SKILL.md              # Post-retry & post-playtest compounding under line budgets
    ├── docs/
    │   ├── studio/
    │   │   ├── VISION.md                           # MDA emotional targets, pillars, core loops, anti-goals & taste rules
    │   │   ├── METRICS.md                          # Spatial cm standards, 3Cs knobs, Collision Matrix & VSM budgets
    │   │   ├── ROADMAP.md                          # Stage-Gate plan (Gate 0 -> Gate 0.5 -> Gate 1..5)
    │   │   ├── SYSTEMS.md                          # Persistent System Dependency Ledger (no silent stubs)
    │   │   ├── ASSETS.md                           # Asset Production Tracker & pipeline routing (Greybox/Fab/MetaHuman/Blender/UE)
    │   │   └── STATE.md                            # Live producer snapshot & verified local toolchain constraints
    │   ├── slices/_TEMPLATE-slice-spec.md          # 2-Layer Slice Spec + Layer 1B Mandatory Implied Game Basics Gate
    │   └── board/
    │       ├── templates/playtest-card.md          # 60-second Creative Director playtest & triage card
    │       ├── review/ | inbox/ | archive/
    └── tools/
        ├── audit-project.ps1                       # Mechanical file, YAML frontmatter, line-budget & MCP audit
        ├── unreal/{mcp_client.py, unreal-mcp.ps1, capture-viewport.ps1}
        └── blender/{render_contact_sheet.py, builders/}
```

---

## Usage (10 Seconds)

### 1. Stamp Into a New Game Repository
```powershell
Copy-Item -Path ".\scaffolds\gamedev-studio\files\*" -Destination "<target-repo>" -Recurse -Force
cd <target-repo>
git init -b main
```

### 2. Verify Studio Health
If your Unreal Engine or Blender binaries are in a custom directory, optionally set `$env:UE_EDITOR_EXE` and `$env:BLENDER_EXE`, then run:
```powershell
pwsh -File tools/audit-project.ps1
```

### 3. Run the 5-Stage Creative Discovery Kickoff
Open the new repository in your AI harness and trigger **`creative-director-intake`** before creating any UE `.uproject` or gameplay assets. The intake walks through `Feeling (MDA) -> 3Cs & Scale -> Core Loops -> Visual/Audio Tone -> Scope Fence & Gate 1 Toy`, populating all six studio bibles automatically.

---

## Optional Helper Prompts

- **Kick off a new game from zero:**
  > Start `creative-director-intake`. I have a raw game concept (or just a feeling/vibe)—guide me through the 5-stage discovery interview with concrete trade-off options and populate our studio bibles before we touch Unreal Engine.
- **Start or audit any Gate / Slice:**
  > Run `game-producer` Turn-0 orientation, check `docs/studio/STATE.md` and `docs/board/review/`, and propose our next playable slice spec.
