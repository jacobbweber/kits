"""
Blender 5.2 Headless Asset Metrics & Contact-Sheet Preview Helper.

Can be imported inside `tools/blender/builders/build_*.py` OR run directly:
  blender.exe --background --factory-startup --python tools/blender/render_contact_sheet.py -- <input.fbx|.glb|.blend> <out_dir> <asset_name>
"""

from __future__ import annotations

import json
import os
import sys
import bpy
from mathutils import Vector


def compute_scene_metrics() -> dict:
    render_meshes = []
    collision_hulls = []

    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        bbox_world = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        xs = [v.x for v in bbox_world]
        ys = [v.y for v in bbox_world]
        zs = [v.z for v in bbox_world]
        dims = {
            "width_x_m": round(max(xs) - min(xs), 4),
            "depth_y_m": round(max(ys) - min(ys), 4),
            "height_z_m": round(max(zs) - min(zs), 4),
            "min_z_m": round(min(zs), 4),
        }
        poly_count = sum(len(p.vertices) - 2 for p in obj.data.polygons)
        entry = {
            "name": obj.name,
            "vertices": len(obj.data.vertices),
            "triangles_approx": poly_count,
            "scale": [round(s, 4) for s in obj.scale],
            "materials": [slot.name for slot in obj.material_slots if slot.name],
            "uv_layers": [uv.name for uv in obj.data.uv_layers],
            "bounds": dims,
        }
        if obj.name.startswith("UCX_"):
            collision_hulls.append(entry)
        else:
            render_meshes.append(entry)

    return {
        "unit_system": bpy.context.scene.unit_settings.system,
        "scale_length": bpy.context.scene.unit_settings.scale_length,
        "render_meshes": render_meshes,
        "collision_hulls": collision_hulls,
        "has_ucx_collision": len(collision_hulls) > 0,
    }


def render_preview_views(out_dir: str, asset_name: str, resolution: int = 512) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    scene = bpy.context.scene

    hidden_ucx = []
    mesh_objs = []
    for obj in scene.objects:
        if obj.type == "MESH":
            if obj.name.startswith("UCX_"):
                obj.hide_render = True
                hidden_ucx.append(obj)
            else:
                mesh_objs.append(obj)

    if not mesh_objs:
        raise RuntimeError("No renderable MESH objects found in scene.")

    all_pts = [obj.matrix_world @ Vector(c) for obj in mesh_objs for c in obj.bound_box]
    min_v = Vector((min(p.x for p in all_pts), min(p.y for p in all_pts), min(p.z for p in all_pts)))
    max_v = Vector((max(p.x for p in all_pts), max(p.y for p in all_pts), max(p.z for p in all_pts)))
    center = (min_v + max_v) * 0.5
    radius = max((max_v - min_v).length * 0.5, 0.5)
    dist = radius * 2.8

    created = []
    for name, energy, offset in [
        ("_PreviewKey", 1200.0, Vector((dist, -dist, dist * 1.3))),
        ("_PreviewFill", 450.0, Vector((-dist, -dist * 0.6, dist * 0.7))),
    ]:
        ldata = bpy.data.lights.new(name=name, type="POINT")
        ldata.energy = energy * max(radius, 1.0)
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = center + offset
        scene.collection.objects.link(lobj)
        created.append(lobj)

    cam_data = bpy.data.cameras.new(name="_PreviewCam")
    cam_obj = bpy.data.objects.new(name="_PreviewCam", object_data=cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    created.append(cam_obj)

    available_engines = {e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items}
    if "BLENDER_WORKBENCH" in available_engines:
        scene.render.engine = "BLENDER_WORKBENCH"
    elif "BLENDER_EEVEE_NEXT" in available_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"

    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.image_settings.file_format = "PNG"

    outputs = {}
    views = {
        "iso": center + Vector((dist * 0.75, -dist * 0.75, dist * 0.6)),
        "front": center + Vector((0.0, -dist * 1.05, radius * 0.25)),
    }
    for view_name, cam_pos in views.items():
        cam_obj.location = cam_pos
        direction = center - cam_pos
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_png = os.path.abspath(os.path.join(out_dir, f"{asset_name}_{view_name}.png"))
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        outputs[view_name] = out_png

    metrics = compute_scene_metrics()
    metrics["renders"] = outputs
    metrics_path = os.path.abspath(os.path.join(out_dir, f"{asset_name}_metrics.json"))
    with open(metrics_path, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2)

    for obj in created:
        bpy.data.objects.remove(obj, do_unlink=True)
    for obj in hidden_ucx:
        obj.hide_render = False

    return metrics


def _cli_main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if len(argv) < 3:
        raise SystemExit("Usage: ... -- <input_asset> <out_dir> <asset_name>")
    input_asset, out_dir, asset_name = argv[0], argv[1], argv[2]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(input_asset)[1].lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=input_asset)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=input_asset)
    elif ext in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=input_asset)
    else:
        raise SystemExit(f"Unsupported input extension: {ext}")
    summary = render_preview_views(out_dir, asset_name)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    _cli_main()
