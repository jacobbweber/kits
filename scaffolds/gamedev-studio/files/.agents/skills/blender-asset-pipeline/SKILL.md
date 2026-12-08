---
name: blender-asset-pipeline
description: >-
  Generates, inspects, renders, and exports Unreal-ready 3D meshes in Blender 5.2 via headless
  Python builder scripts or live Blender Lab MCP (:9876), enforcing UE 5.8 metric-to-cm scale,
  transform-apply pivot order, UVs, UCX collision, and multi-angle contact-sheet visual QA.
  Activate whenever creating or modifying 3D props, modular kits, characters, or terrain meshes.
---

# Blender 5.2 Asset Pipeline (`blender-asset-pipeline`)

Runs against **Blender 5.2** (`<blender.exe>` or `$env:BLENDER_EXE`) with headless CLI execution (`--background --factory-startup --python`) or live interactive MCP (`localhost:9876`).

---

## 1. Execution Modes

- **Default (`blender_run_headless`):** Write reproducible scripts to `tools/blender/builders/build_<asset>.py`. Keeps assets git-diffable and avoids leftover scene objects.
- **Interactive (`blender_execute_interactive`):** Use only when the Creative Director wants live scene inspection (requires *Preferences -> System -> Allow Online Access* enabled and returning a JSON-serializable `result = {...}`).

---

## 2. Mandatory 5-Step Build & Export Sequence

Every builder script in `tools/blender/builders/` MUST execute these steps in exact order:

1. **Clean Metric Scene Lock:**
   - Reset factory empty scene; set `scene.unit_settings.system = 'METRIC'` and `scale_length = 1.0` (`1.0 m` = `100 cm` / `100 uu` in UE 5.8).
2. **Construct Joined Mesh + Semantic Slots:**
   - Build watertight geometry with welded joints (avoid floating disconnected spheres/limbs). Name meshes `SM_<AssetName>` and assign clean material slot names (`Mat_<Surface>`).
3. **UV Unwrap + Transform-Apply Order (`Critical`):**
   - Generate clean non-overlapping UVs (`smart_project(island_margin >= 0.02)`).
   - After `join()`, run `bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)` **FIRST** before translating local `bmesh` vertices to center `(cx, cy)` and ground `min_z = 0.0`. Skipping `location=True` leaves inherited offsets and double-subtracts `min_z`.
4. **Build `UCX_` Convex Collision (When Blocking):**
   - For gameplay-blocking props/structures, generate simplified convex hull(s) named `UCX_SM_<AssetName>_01` (`<= 16` verts/hull) with transforms applied. Omit blocking convex hulls on non-blocking or terrain meshes (`CTF_UseComplexAsSimple` in UE).
5. **Export FBX + Verify Bounds (`100x` Guard):**
   - Export with `axis_forward='-Y', axis_up='Z', mesh_smooth_type='FACE', bake_anim=False`.
   - Enforce consistent UE cm scaling (`global_scale=100.0` with `apply_unit_scale=True`, OR `global_scale=1.0, apply_unit_scale=False` when exporting native cm units): **immediately inspect `StaticMeshTools.get_bounds` on the first UE import** (`height_z_uu ≈ height_z_m * 100`) before batch-importing remaining assets, because `StaticMeshTools.import_file` refuses to overwrite existing meshes cleanly.

---

## 3. Automated Visual Contact-Sheet QA

1. Call [render_contact_sheet.py](../../../tools/blender/render_contact_sheet.py) (`render_preview_views`) to output `iso`/`front` PNG renders plus JSON bounds (`min_z_m`, dimensions, poly counts, UV layers).
2. Assert `min_z_m == 0.0` (ground-anchored assets) and verify silhouette + welded connections via **both** automated vision QA and direct `read_file` inspection before importing to UE 5.8.
