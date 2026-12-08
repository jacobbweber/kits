---
name: capability-scout
description: >-
  Audits upcoming game slices for unfamiliar UE 5.8 subsystems or Blender 5.2 techniques,
  researches official docs and live MCP schemas, proves the pattern in an isolated Gym_
  sandbox first, and distills a verified Tier 2 skill before production assets are touched.
  Activate before implementing any subsystem not yet covered in .agents/skills/.
---

# Capability Scout (`capability-scout`)

Prevents speculative theory or broken assumptions from polluting production maps by turning unfamiliar subsystems (combat/explosion physics, StateTree AI, Gameplay Ability System, UMG UX, MetaSounds, MetaHumans, PCG) into verified runbooks right before the slice that needs them.

---

## 1. Pre-Flight Capability Audit

Before writing any code or creating production Blueprints for slice `SXX`, check:

1. **Skill Coverage:** Does `.agents/skills/` already contain a verified runbook for every engine/art subsystem listed in Layer 2 of the slice spec?
2. **Tool Schema Certainty:** Do we know the exact UE 5.8 MCP toolset signatures (`describe_toolset`), Blueprint DSL node IDs (`find_node_types`), or Blender `bpy` calls?
3. **Asset Pipeline Clarity:** Does `ASSETS.md` confirm the exact source (`Greybox`, `Fab`, `MetaHuman`, `Blender 5.2`, `UE 5.8`) for this gate?

If all three are **Yes**, build directly. If any answer is **No**, run Section 2 before touching production maps.

---

## 2. Scout -> Sandbox Prove-Out -> Distill

1. **Inspect Live Tool Schemas First:**
   - Query `list_toolsets` / `describe_toolset` (or `pwsh -File tools/unreal/unreal-mcp.ps1 -Action describe`) and `BlueprintTools.find_node_types` so node IDs, UClass paths, and pin types are 100% verified.
2. **Targeted Official Docs Lookup:**
   - Run `search_web` targeting UE 5.8 / Blender 5.2 documentation for exact class hierarchies, physics/rendering caveats, or subsystem rules.
3. **Isolated Sandbox Prove-Out (`Gym_` First):**
   - Never experiment inside shared levels or core character Blueprints.
   - Build the minimal working prototype inside `/Game/Features/<Feature>/Maps/Gym_<Feature>` (or `tools/blender/builders/test_<asset>.py`), run live PIE/screenshot verification, and measure performance/collision behavior.
4. **Distill Lean Tier 2 Skill (`<= 200` Lines):**
   - Author `.agents/skills/<subsystem-kebab-name>/SKILL.md` containing:
     - Clear YAML frontmatter (`name:` + trigger-explicit `description:`).
     - Verified step-by-step execution sequence.
     - Failure-first **Gotchas & Constraints** caught during the `Gym_` test.
     - Concrete verification assertion (`PIE` log check or capture check).
   - Run `pwsh -File tools/audit-project.ps1` to confirm line budgets and formatting pass.
