# Studio Live State (`STATE.md`)

> **Mandatory Turn-0 Read:** Read this file and check `docs/board/review/` at the start of every session. Update this snapshot before closing any build or planning session (keep concise; never append chronological debugging diaries).

---

## Current Production Snapshot
- **Active Gate:** `Gate 0 — Studio Bootstrap Complete (Awaiting Creative Director Discovery Intake)`
- **Active Slice:** `None` *(run `creative-director-intake` to populate Vision, Metrics, Systems, and Assets before planning `S01`)*
- **Active Branch:** `main` *(never build multi-asset or unattended slices directly on `main`; use `slice/SXX-<slug>` or `night/SXX-<slug>`)*
- **Pending Playtest Cards (`docs/board/review/`):** `0`
- **Inbox Idea Cards (`docs/board/inbox/`):** `0`

---

## Verified Local Environment
- **Unreal Engine:** `UE 5.8.4` (`<path-to-UnrealEditor.exe>`)
  - **Unreal MCP:** Epic native `ModelContextProtocol` (`http://127.0.0.1:8000/mcp`) + `AllToolsets` (`bEnableToolSearch=True`). Requires an active project `.uproject` with `ModelContextProtocol` enabled (`bAutoStartServer=True`) launched as a single editor process.
  - **Installed Plugins:** `FabPlugin_5.8`, `QuixelBridge_5.8`, `Niagara`.
- **Blender:** `Blender 5.2` (`<path-to-blender.exe>`)
  - **Blender MCP:** Official Blender Lab `mcp` bridge (`localhost:9876`) + headless CLI runner (`--background --factory-startup --python`).
- **Vision QA Tooling:** Configured vision QA tool or direct `read_file` inspection on Blender contact sheets and Unreal viewport screenshots.
- **Known Compiler Constraint:**
  - **MSVC C++ Build Tools Not Installed:** Blueprints, Blueprint Graph DSL, DataAssets, DataTables, GameplayTags, UMG, Niagara, PCG, StateTree, and all native UE 5.8 MCP toolsets work directly. Custom C++ module compilation requires Visual Studio C++ Build Tools + Windows SDK first.

---

## Next Concrete Actions
1. **Run `creative-director-intake`:** Conduct the 5-stage Discovery Kickoff with the Creative Director and populate `VISION.md`, `METRICS.md`, `ROADMAP.md`, `SYSTEMS.md`, and `ASSETS.md`.
2. **Initialize UE 5.8 `.uproject` (After Vision Lock):** Create clean UE 5.8 project with `ModelContextProtocol`, `AllToolsets`, and `bAutoStartServer=True`, then verify live `:8000/mcp` handshake.
3. **Author Slice `S01` (`Gate 1 — 3Cs Prototype`):** Prove Avatar movement, Camera framing, and Primary Action in an isolated `Gym_` map and emit `docs/board/review/S01-playtest.md`.
