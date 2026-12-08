# Slice Spec `SXX`: [Short Imperative Title]

- **Gate:** `Gate 1 | Gate 2 | Gate 3 | Gate 4 | Gate 5`
- **Branch:** `slice/SXX-<slug>` *(or `night/SXX-<slug>` for unattended runs)*
- **Status:** `Draft | Approved | In Progress | Ready for Playtest | Merged`

---

## Layer 1 — Player Experience & Feel Contract *(Co-Owned with Creative Director)*

### 1. What Changes for the Player (30-Second Loop)
- *(Plain-English description of what the player sees, controls, and experiences once this slice is running.)*

### 2. Feel & Readability Targets
- **Input & Pacing:** *(Responsive vs. weight/commitment targets from `VISION.md` & `METRICS.md`.)*
- **Spatial & UI Cues:** *(How the player sees action readiness, progress, success, and failure cleanly in-world or on screen.)*

### 3. Playtest Sign-Off Checks (3–5 Concrete Checks)
- [ ] **Check 1:** ...
- [ ] **Check 2:** ...
- [ ] **Check 3:** ...

---

## Layer 1B — Mandatory Implied Game Basics Gate *(Never Skip)*

Every slice MUST explicitly verify these four baselines before code/Blueprint authoring starts—even if the Creative Director did not ask for them explicitly:

- [ ] **Collision Channel Matrix (`METRICS.md`):** Which actors block `ECC_Pawn` vs. use `NoCollision` (`CollisionProfileName` + `CollisionEnabled`), what radial keep-out applies to followers/entities, and `CTF_UseComplexAsSimple` for uneven terrain?
- [ ] **Camera, Targeting & Spatial Readability (`gameplay-3cs-and-feel`):** Camera framing offsets, wall-collision behavior, reticle/aim source (`PlayerCameraManager` raycast vs. pointer), and non-overlapping HUD anchors?
- [ ] **Action Feedback Pyramid (`gameplay-3cs-and-feel`):** Anticipation tell, impact confirmation (hit react, flash, VFX/SFX or placeholder cue), and recovery/cancel behavior?
- [ ] **Lookdev & Frame-Pacing Budget (`art-direction-lookdev`):** Zero overlapping shadow-casting local light clusters, clamped exposure, `EventTick` restricted strictly to visual interpolation, and asset routing verified against `ASSETS.md`?

---

## Layer 2 — Game A-Frame Engineering Contract *(Owned by Technical Lead)*

### 1. Pre-Flight Capability Audit (`capability-scout`)
- **Required UE 5.8 Toolsets / Subsystems:** *(e.g., `BlueprintTools`, `UMGToolSet`, `EnhancedInput`, `NiagaraToolsets`)*
- **Required `.agents/skills/`:** *(List verified skills used, OR Tier 2 skill to research and prove in `Gym_` first.)*
- **3D / Visual Asset Source (`ASSETS.md`):** *(Greybox primitives vs. `Fab` / `MetaHuman` / `Blender 5.2` / `UE 5.8`)*

### 2. Four-Block Component Breakdown
- **`Core / Policy` (Pure Rules & Math):**
  - *(Stateless calculations, cost/cooldown formulas, validation, state transitions — zero UI or mesh coupling.)*
- **`Data Model` (`DA_` / `DT_` / Structs / `GameplayTags`):**
  - *(Exact tuning knobs exposed so post-playtest adjustments take seconds without rewriting logic.)*
- **`Adapter` (Input, Meshes, UI, Animation, VFX, Audio):**
  - *(Input actions `IA_`/`IMC_`, `WBP_` widgets, `SM_`/`SKM_` meshes, shaders, `NS_` particles.)*
- **`Coordinator` (`GM_` / `PC_` / Thin Actor EventGraph):**
  - *(Signal wiring: Adapter -> Core / Policy + Data Model -> Visual/UI Adapters.)*

### 3. Feature Isolation Target
- **Feature Path:** `/Game/Features/<FeatureName>/`
- **Prove-Out Gym Map:** `/Game/Features/<FeatureName>/Maps/Gym_<FeatureName>`

### 4. Mechanical Verification Gate (Before Emitting Playtest Card)
- [ ] Zero compile errors and zero runtime `Accessed None` / Blueprint errors in UE log
- [ ] Automated live PIE self-test passes (collision spacing, grounded `Z`, core state transitions; reset debug flags `false` afterward)
- [ ] PIE stopped -> packages saved -> World Partition Save All (`Ctrl+Shift+S`) confirmed clean -> Editor process closed cleanly
- [ ] Proof PNGs captured to `docs/board/review/assets/SXX/` and inspected via vision QA + `read_file`
- [ ] `STATE.md`, `SYSTEMS.md`, and `ASSETS.md` synced; pre-filled Playtest Card written to `docs/board/review/SXX-playtest.md`
