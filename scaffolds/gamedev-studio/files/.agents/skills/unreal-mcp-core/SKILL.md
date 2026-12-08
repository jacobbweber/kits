---
name: unreal-mcp-core
description: >-
  Operates Unreal Engine 5.8.4 via Epic's native ModelContextProtocol server (:8000/mcp)
  across Blueprint Graph DSL, UMG, Materials, Niagara, Fab, PIE self-testing, viewport
  captures, and World Partition saving. Activate whenever creating, inspecting, testing, or
  saving Unreal Engine assets, Blueprints, UI, or levels.
---

# Unreal Engine 5.8 Native MCP Operating Manual (`unreal-mcp-core`)

The workstation runs **UE 5.8.4** (`<UE_5.8_ROOT>`) serving Streamable HTTP at `http://127.0.0.1:8000/mcp`. Maintain **strict Single-Writer discipline** (never run concurrent MCP scripts against `:8000/mcp`).

---

## 1. Editor Startup & Single-Instance Safety

1. **Pre-Flight Process Check:** Always run `Get-Process UnrealEditor` first. Never launch a second instance on the same `.uproject`—dual locks trigger **Windows Error Code 32** on World Partition `__ExternalActors__` saves and pop blocking Slate save modals.
2. **Daemon Launch:** Non-daemon `run_command` shells kill detached processes on exit. Launch headless/daemon Editor with `IsDaemon: true` and `Start-Process -FilePath "<path-to-UnrealEditor.exe>" -ArgumentList '"<uproject_path>"' -Wait` (or `$env:UE_EDITOR_EXE`), then poll `:8000/mcp` via `tools/unreal/mcp_client.py` (first-time Zen DDC shader compile takes `20–90s`; warm starts take `<5s`).
3. **Config Required on `.uproject`:** Enable `"ModelContextProtocol"`, `"MCPClientToolset"`, `"AllToolsets"` in `.uproject` (`bAutoStartServer=True`, `ServerPortNumber=8000`, `bEnableToolSearch=True`).

---

## 2. Zero-Bloat Toolset Discovery & Object Rules

1. **Discover Before Calling:** Run `list_toolsets` -> `describe_toolset` -> `call_tool` (never guess node/pin/tool names). Query valid Blueprint DSL node IDs & pins via `BlueprintTools.find_node_types` (`type_id_filter`, `context_pins=[]`) and `BlueprintTools.get_node_type_pins`.
2. **Required Wrappers & Dicts:**
   - Pass UClass/UObject/EdGraph targets as `{"refPath": "..."}`.
   - `ObjectTools.set_properties` requires `values` as a JSON string, normalized `0.0–1.0` floats for `LightColor`, and lowercase `{"x":..,"y":..,"z":..}` vectors (also updating placed instances via `ActorTools.set_actor_transform` if serialized overrides exist).
   - Setting `"BodyInstance"` collision to none requires **BOTH** `"CollisionProfileName": "NoCollision"` AND `"CollisionEnabled": "NoCollision"`.
3. **Level & Factory Traps:**
   - `BlueprintTools.create` freezes if passed `/Script/Engine.BlueprintFunctionLibrary`; author stateless `Core / Policy` modules as `/Script/Engine.ActorComponent` or `/Script/CoreUObject.Object`.
   - `SceneTools.find_actors` treats `name` as a **substring** filter, not a glob—pass `name=""` to list all actors.
   - `AssetTools.duplicate` on a `.umap` must be saved (`AssetTools.save_assets`) before `SceneTools.load_level`.

---

## 3. Proven Blueprint Graph DSL (`write_graph_dsl`) Rules

- **Named Pins Only:** Always bind call arguments by explicit `:PinName` (`... :PinA val`).
- **Variable & Function Naming:** Leading `b` on Blueprint bool names is stripped in getters/setters (`bIsActive` -> `GetIsActive`); name bools without leading `b` or strip `b` in DSL. Cross-BP calls strip underscores from class names (`Class|GMSlime...|Fn`) while casts keep them (`CastToGM_...`).
- **Block Termination & Control Flow:** Multi-exec nodes (`CastTo*`, `IsValid`) terminate enclosing blocks—place follow-up calls inside `(:then ...)` / `(:"Is Valid" ...)`. `SwitchonInt` emits zero-based `:0 .. :N-1` pins only.
- **Operator & Character Constraints:** `(bind x <literal>)` is invalid (inline literals). Modulo (`%`) and `cos(degrees)` are unavailable natively (`(- a (* (/ a b) b))`). Use `Game|GetPlayerCameraManager` -> `Camera|GetCameraLocation`/`Rotation` or `Pawn|GetBaseAimRotation` instead of `Pawn|GetControlRotation` on Characters.
- **UMG Widgets:** Widget vars resolve via `Variables|<WBPName>|Get<Widget>`, `ProgressBar.SetPercent` uses `:Percent`, and conditional visibility needs `(if cond (Widget|SetVisibility ... "Visible") (else ... "Collapsed"))`.
- **Input Preservation:** Never override `EventBeginPlay` on inherited Character/PC subclasses without preserving parent Enhanced Input `BeginPlay`; initialize HUD/attachments once on first `EventTick` via a `bool` guard if keeping template `WASD`/mouse-look intact.

---

## 4. Materials, Niagara, Fab & Clean Save Gate

- **Translucent Shaders:** Use `BLEND_Translucent` + `TLM_Surface` for specular reflections + Fresnel rim + WPO wobble; use `WorldAlignedTexture`/`Normal` on sculpted terrain (`CTF_UseComplexAsSimple` + `remove_collisions` on BodySetup).
- **Niagara:** Built-in templates live under `/Niagara/DefaultAssets/Templates/Systems/` and attach cleanly via `/Script/Niagara.NiagaraComponent`.
- **Fab (`FabToolset`):** `InstallFabListing` requires the user to accept the Fab EULA once in-Editor; Megascans GLTFs return `status: "choose-file"` requiring a second call with exact `fileId`.
- **Save & Shutdown Sequence:** Stop PIE -> verify `IsPIERunning == false` -> reset self-test flags `false` -> `AssetTools.save_assets` -> `SlateInspectorToolset.PressKey("Ctrl+Shift+S")` (persists World Partition `__ExternalActors__`) -> capture verification PNGs -> stop Editor cleanly before committing.
