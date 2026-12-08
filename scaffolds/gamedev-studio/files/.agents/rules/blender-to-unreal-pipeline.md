# Blender 5.2 to Unreal Engine 5.8 Asset Pipeline Rules

Apply these rules whenever generating, modifying, rendering, or exporting 3D assets in Blender 5.2.

---

## 1. Coordinate System, Units & Pivot Contract

Without strict unit, transform-apply order, and pivot alignment, meshes import into UE 5.8 100x too small, rotated sideways, or floating/sunk into the floor.

- **Scene Units:** Metric (`unit_system = 'METRIC'`, `scale_length = 1.0`, where `1.0 m` in Blender = `100 cm` / `100 uu` in Unreal Engine).
- **Transform-Apply Order Before Pivot Shift:** After joining objects (`bpy.ops.object.join()`), always call `bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)` **before** shifting local `bmesh` vertices to center `(cx, cy)` and ground `min_z = 0.0`. Skipping `location=True` leaves inherited `objs[0]` location offsets and double-subtracts `min_z`.
- **UE 5.8 Interchange FBX Scale Guard (`Critical`):** Verify `StaticMeshTools.get_bounds` immediately on the *first* imported mesh in a batch (`height_z_uu ≈ height_z_m * 100`). Export with consistent UE cm scaling (`global_scale=100.0` or native cm conversion verified via bounds) because `StaticMeshTools.import_file` refuses to overwrite existing mesh assets cleanly.
- **Forward & Up Axes:** Model characters, vehicles, and directional props facing **`+X` Forward** and **`+Z` Up** (using deterministic FBX export axes `axis_forward='-Y', axis_up='Z'`) and confirm orientation in preview PNGs.
- **Origin / Pivot Placement:**
  - **Props, creatures, foliage, structures:** Bottom-center footprint `(0, 0, 0)` with `min_z_m == 0.0`.
  - **Hinged doors / turrets / rotating parts:** Pivot centered directly on the rotation axis.
  - **Modular architectural pieces:** Pivot snapped to a clean grid corner (`1m / 2m / 4m` increments).

---

## 2. Collision, UVs, Materials & Verification

1. **Custom Convex Collision (`UCX_`):**
   - Gameplay-blocking props and structures MUST include simplified convex hull collision mesh(es) named `UCX_<ExactRenderMeshName>_01` (`_02`, etc.), non-overlapping, with `<= 16` vertices per hull.
   - Non-blocking organic/ground/foliage shapes should either omit heavy convex hulls or use explicit `CTF_UseComplexAsSimple` (terrain) / `NoCollision` (small foliage/VFX).
2. **Material Slots & Non-Overlapping UVs:**
   - Assign descriptive semantic slot names (`Mat_PrimaryShell`, `Mat_TrimMetal`, `Mat_EmissiveCore`)—never `Material.001`.
   - Unwrap cleanly (`Smart UV Project` with `island_margin >= 0.02`) so lightmaps and detail textures do not streak. For expansive terrain, prefer world-aligned materials in Unreal to eliminate UV stretch on slopes.
3. **Script-First Reproducibility & Visual QA:**
   - Author procedural/code-built meshes via versioned Python scripts in `tools/blender/builders/build_<asset>.py`.
   - Render multi-angle preview PNGs via `tools/blender/render_contact_sheet.py` and verify **both** via vision QA and direct `read_file` inspection (checking `min_z_m`, silhouette, proportions, and welded joints) before importing into Unreal Engine.
