---
name: art-direction-lookdev
description: >-
  Operating manual for visual readability, Silhouette & Shape Language, Value Hierarchy,
  60-30-10 Color Composition, PBR Energy Conservation, UE 5 Lumen/VSM lighting budgets, and
  objective asset pipeline routing (Greybox, Fab, MetaHuman, Blender 5.2, UE 5.8). Activate
  during Gate 3+ lookdev, lighting, shader authoring, asset selection, or visual QA passes.
---

# Art Direction & Lookdev (`art-direction-lookdev`)

Translates creative atmosphere into disciplined, readable, high-framerate UE 5.8 visuals without premature art churn or muddy scenes.

---

## 1. Visual Readability Rules (Must Pass Before Texture Polish)

1. **Silhouette & Shape Language (`200ms` Read Test):**
   - Primary roles must read cleanly from outline alone, stripped of textures: **Squares/Blocks** signal stability/defense/weight; **Triangles/Diagonals** signal speed/aggression/danger; **Circles/Curves** signal fluidity/support/energy.
   - Break forms into **Primary (chunky mass)** -> **Secondary (medium breaks)** -> **Tertiary (micro trim)**; keep outer silhouettes clean rather than noisy.
2. **3-Tone Value Hierarchy & Grayscale Check:**
   - Every asset and composition needs clear **Dark (grounding occlusion)**, **Midtone (`60–70%` body)**, and **Light (focal highlights)**.
   - Run the **Squint / Monochrome Test** on viewport captures: interactive elements, hazards, and focal landmarks must maintain sharp value contrast against ground planes. Never stack high-frequency contrast noise onto background clutter.
3. **60-30-10 Color Rule:**
   - **`60%` Dominant:** Overarching ground/atmosphere base tones (lower saturation).
   - **`30%` Secondary:** Supporting architectural/material mass separating major volumes.
   - **`10%` Accent:** High-saturation focal pops reserved **strictly** for interactive objects, weak points, active threats, state indicators, and player navigation cues.

---

## 2. PBR Lookdev Standards

- **Albedo / Base Color Integrity:** Zero baked directional shadows or painted highlights in Base Color. Keep non-metals strictly inside realistic physical sRGB bounds (`30–50` darkest charcoal up to `200–240` brightest clean surface—never pure `0` black or `255` white).
- **Metallic Binary Rule:** Metallic maps must sit cleanly at `0.0` (dielectrics) or `1.0` (bare conductors); avoid arbitrary mid-gray metallic values except along rusted/painted blend masks.
- **Roughness Storytelling:** Drive material contrast (dust, wear, dampness, polish) through Roughness variation; avoid flat uniform roughness or extreme `0.0` / `1.0` clamps on natural surfaces.

---

## 3. UE 5.8 Lumen, VSM & Lighting Performance Rules

1. **Control VSM Shadow Invalidation Storms:**
   - Virtual Shadow Maps cache shadow tiles until geometry moves, animates via WPO, or overlaps moving lights.
   - Disable `CastShadows` on distant foliage/clutter LODs and decorative fill lights (`PointLight` accents); avoid stacking overlapping movable shadow-casting local lights.
2. **Prevent Light Blowout & Auto-Exposure Drift:**
   - Tune unitless local `PointLight` intensity conservatively (check floor hotspots carefully) with soft `SourceRadius`.
   - Clamp `PostProcessVolume` auto-exposure (`MinBrightness` / `MaxBrightness`) deliberately so dusk/dark palettes retain mood rather than neutralizing to flat gray daylight.
3. **Eliminate Landscape/Terrain UV Stretching:** Use `WorldAlignedTexture` / `WorldAlignedNormal` in terrain master shaders when sculpted meshes vary across slopes.

---

## 4. Objective Asset Pipeline Routing

Route every asset in `ASSETS.md` strictly to the best-suited tool:

| Asset Category | Gate 1–2 | Gate 3+ Production Owner |
| :--- | :--- | :--- |
| **Level Layout, Cover, Terrain** | Engine primitives / sculpted greybox | `Fab` (Megascans surfaces/foliage/debris at native `1.0x cm`) + UE terrain shader |
| **Realistic Human Avatars** | Default UE mannequin | UE 5.8 `MetaHuman` / rigged human skeletal pipeline |
| **Bespoke Creatures / Hard-Surface Hero Props** | Simple colored blockouts | `Blender 5.2` Python builders (`min_z = 0.0`, UE `cm` verified) or rigged `Fab` assets |
| **VFX, Shaders & HUD** | Simple emissive indicators / basic UMG | `UE 5.8` `Niagara`, translucent/PBR shaders (`TLM_Surface`), outlined `UMG` layouts |
