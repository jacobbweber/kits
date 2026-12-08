# Unreal Engine 5.8 Game A-Frame & Engine Safety Rules

Apply these rules whenever designing, creating, or modifying Unreal Engine 5.8 assets, Blueprints, DataAssets, or C++ modules.

---

## 1. Strict 4-Block Game A-Frame Boundaries

Separate pure rules and tuning knobs from 3D/UI engine presentation using these exact four literal terms:

| Building Block | Unreal Engine 5.8 Representation | Owns | Explicitly Refuses to Own |
| :--- | :--- | :--- | :--- |
| **`Data Model`** | `UPrimaryDataAsset` (`DA_`), `DataTable` (`DT_`), Structs (`F_`), `GameplayTags` | Speeds, costs, health, damage, cooldowns, camera offsets, wave/economy curves, state tags. | Branching logic, widget references, skeletal meshes, timers. |
| **`Core / Policy`** | `AC_*Policy` ActorComponents, pure `Object` Blueprints, C++ pure helpers | Deterministic gameplay math & rules (`CanPerform`, `ComputeCost`, `CalculateResult`, state transitions). | `CreateWidget`, camera shakes, montage playback, sound cues, `EventTick` polling, hardcoded magic numbers. |
| **`Adapter`** | `EnhancedInput` (`IA_`/`IMC_`), `UMG` (`WBP_`), Meshes (`SM_`/`SKM_`), `AnimBP` (`ABP_`), `Niagara` (`NS_`), Audio | Hardware input capture, 3D/UI presentation, animation playback, VFX/SFX triggers, external I/O. | Calculating authoritative damage/economy rules or owning source-of-truth state. |
| **`Coordinator`** | `GameMode` (`GM_`), `GameState` (`GS_`), `PlayerController` (`PC_`), Thin Actor EventGraph (`BP_`) | Routing Adapter signals -> `Core / Policy` + `Data Model` -> dispatching updates to Visual/UI Adapters. | Inline 40-node math spaghetti or hardcoded tuning constants. |

---

## 2. Feature-Modular Content Layout (No Type Dumping Grounds)

Group every feature cleanly inside its own folder rather than scattering assets across root folders:

```text
/Game/
├── Core/                        # Shared GameMode, PlayerController, Input setups, GameplayTags, Core BPs
└── Features/
    └── <FeatureName>/
        ├── Data/                # DA_<Feature>*, DT_<Feature>*
        ├── Logic/               # BP_*, AC_*, BFL_*
        ├── Art/                 # SM_*, SKM_*, M_*, MI_*, T_*, NS_*, Audio
        ├── UI/                  # WBP_*
        └── Maps/
            └── Gym_<FeatureName> # Isolated greybox prove-out & automated self-test map
```

### Standard Asset Prefixes
- `DA_` DataAsset | `DT_` DataTable | `BP_` Actor Blueprint | `AC_` ActorComponent | `GM_` GameMode | `PC_` PlayerController
- `WBP_` Widget Blueprint | `IA_` Input Action | `IMC_` Mapping Context | `SM_` Static Mesh | `SKM_` Skeletal Mesh | `ABP_` AnimBlueprint
- `M_` Master Material | `MI_` Material Instance | `NS_` Niagara System | `Gym_` Isolated Feature Sandbox Map

---

## 3. Hard Engine & Stability Invariants (Proven in UE 5.8)

1. **Collision Channel & `BodyInstance` Discipline:** Never leave default `BlockAll` / `BlockAllDynamic` on non-blocking companions, VFX, or background decals. When disabling collision via `ObjectTools`, set **both** `CollisionProfileName: "NoCollision"` and `CollisionEnabled: "NoCollision"` (setting `CollisionEnabled` alone is ignored by active profiles). On sculpted static-mesh terrains, remove oversized auto-convex hulls and enable `CTF_UseComplexAsSimple`.
2. **Never Swallow Parent Lifecycle Events:** When overriding `EventBeginPlay` or `EventPossessed` on a PlayerController or Character, **always call the Parent node first** or verify Input Mapping Context initialization stays intact so locomotion and mouse-look never die silently.
3. **Zero `EventTick` Logic Sprawl:** Keep gameplay rules on event dispatchers, input actions, or bounded timers (`0.1s–0.5s`). Reserve `EventTick(DeltaSeconds)` strictly for frame-smooth visual interpolation (camera boom lerp, smoothed companion motion, shoulder-aligned attachments).
4. **Named Arguments Only in Blueprint DSL:** Always bind DSL function inputs by explicit `:PinName` so pin reordering never silently shifts arguments. Avoid `BlueprintTools.create` with `BlueprintFunctionLibrary` via MCP (author `Core / Policy` as `/Script/Engine.ActorComponent` instead).
5. **Single Editor Process & Clean Saves:** Never run two `UnrealEditor.exe` processes on the same `.uproject` (causes Error Code 32 `__ExternalActors__` locks). Stop PIE before saving, reset all debug/self-test flags to `false`, and run **Save All** (`Ctrl+Shift+S`) to persist World Partition external actors.
6. **No Editor-Only Assets in Runtime Classes:** Never reference `/Engine/VREditor/` or `/Engine/EditorResources/` from gameplay Blueprints or UMG widgets.
