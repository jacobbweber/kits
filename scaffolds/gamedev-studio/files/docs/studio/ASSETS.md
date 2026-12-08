# Asset Production Tracker (`ASSETS.md`)

> **Agent Memory Contract:** Tracks every character, prop, environment kit, material, VFX, UI element, and audio cue alongside *when* it matters (`Target Gate`) and *which pipeline owns it* (`Greybox` | `Fab` | `MetaHuman` | `Blender 5.2` | `UE 5.8 Native`). Never spend Gate 1–2 time hunting or modeling final art before mechanics feel fun.

---

## Asset Pipeline Routing Rules (`art-direction-lookdev`)
- **Gate 1–2 (`Greybox`):** Engine primitives & simple readable shapes scaled strictly to `METRICS.md`.
- **Gate 3+ Environment Foliage, Surfaces & Common Architecture (`Fab`):** Installed natively at `1.0x cm` scale via `FabToolset`.
- **Gate 3+ Realistic Human Protagonists (`MetaHuman`):** UE 5.8 MetaHuman / Mesh-to-MetaHuman pipelines.
- **Gate 3+ Custom Hard-Surface / Stylized / Bespoke Shapes (`Blender 5.2`):** Scripted builders under `tools/blender/builders/`, `min_z = 0.0`, UE scale verified.
- **Gate 3+ Real-Time Shaders, Particles & Audio (`UE 5.8 Native`):** Material graphs, `Niagara` GPU systems, `UMG` styling, `MetaSounds`.

---

## Asset Manifest

*(Populated during `creative-director-intake` Stage 4 & updated per slice by `game-producer`.)*

| Asset / Pack | Category | Target Gate | Pipeline Owner | Status | Visual / Bounds QA |
| :--- | :--- | :--- | :--- | :--- | :--- |
| *(Pending Discovery Intake)* | — | — | — | `Planned` | Pending |
