"""Autoresearch #207 (OBSERVE): Blender headless worker. Pattern: n/a | new-case: research harness.

derive: import a packaged Ground FBX copy, apply one state to *_GroundEl meshes, export with the KPP1 #1416
        derive_ground_v003.py export settings, write a JSON report.
  blender -b --factory-startup -noaudio --python blender_r207.py -- derive <in.fbx> <out.fbx> <state> <report.json>
  state: N (no change) | R (step) | K (reverse every GroundEl face) | KR (K then step)
render: import an FBX, dump per-mesh vertices (npy) and render fixed cameras.
  blender ... -- render <in.fbx> <out_dir> <cams.json|-> [<ref_vertex_dir>]
"""
import hashlib
import json
import math
import os
import sys

import bmesh
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "jobs", "KPP1", "ground-budget-1416"))
import ground_copy_plan as plan  # noqa: E402  KPP1 #1416 readback-rule orientation, unchanged

ANGLE_DEG = 40.0  # KPP1 derive_ground_v003.repair rule == twinqa SMOOTHING_ANGLE_DEG


def meshes():
    return sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)


def geom_hash(o):
    me = o.data
    h = hashlib.sha256()
    for v in me.vertices:
        h.update(("%.6f %.6f %.6f;" % tuple(o.matrix_world @ v.co)).encode())
    for p in me.polygons:
        h.update((",".join(map(str, p.vertices)) + ";").encode())
    return h.hexdigest()


def reverse(o, idx):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.reverse_faces(bm, faces=[bm.faces[i] for i in sorted(idx)], flip_multires=False)
    bm.normal_update()
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def clear_custom_normals(o):
    had = bool(getattr(o.data, "has_custom_normals", False))
    if had:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    return had, bool(getattr(o.data, "has_custom_normals", False))


def step(o):
    me = o.data
    # world frame, as tools/blender/fbx_readback.py feeds surface_facts: the 1e-5 m position weld is a grid on
    # absolute coordinates, so local coordinates weld differently (W GroundEl: 0 flips local vs 220 world)
    coords = [tuple(o.matrix_world @ v.co) for v in me.vertices]
    polys = [list(p.vertices) for p in me.polygons]
    flips = plan.readback_flips(coords, polys)
    if flips:
        reverse(o, flips)
    had, still = clear_custom_normals(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    hard = 0
    for e in bm.edges:
        if len(e.link_faces) == 2 and e.smooth and e.calc_face_angle(0.0) > math.radians(ANGLE_DEG):
            e.smooth = False
            hard += 1
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    return {"readback_faces_flipped": len(flips), "edges_made_hard": hard,
            "had_custom_normals": had, "custom_normals_after": still}


def derive(src, out, state, report):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    rep = {"state": state, "blender": bpy.app.version_string, "meshes": {}}
    for o in meshes():
        m = {"verts": len(o.data.vertices), "faces": len(o.data.polygons), "geom_in": geom_hash(o),
             "groundel": o.name.endswith("_GroundEl"),
             "custom_normals_in": bool(getattr(o.data, "has_custom_normals", False))}
        if m["groundel"]:
            if state in ("K", "KR"):
                reverse(o, range(len(o.data.polygons)))
                m["injected_reversed"] = len(o.data.polygons)
            if state in ("R", "KR"):
                m["step"] = step(o)
        m["geom_out"] = geom_hash(o)
        rep["meshes"][o.name] = m
    rep["exercised"] = any(m["groundel"] for m in rep["meshes"].values())
    bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={"MESH"},
                             axis_forward="Y", axis_up="Z", apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_UNITS", global_scale=1.0, bake_space_transform=False,
                             use_mesh_modifiers=False, mesh_smooth_type="EDGE", use_triangles=False,
                             use_custom_props=False, add_leaf_bones=False, bake_anim=False,
                             path_mode="COPY", embed_textures=True)
    with open(report, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print("R207-DERIVE-OK", state, rep["exercised"])


def cams_for(objs):
    pts = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]
    r = max(hi[0] - lo[0], hi[1] - lo[1], 1.0)
    out = {"top": [[c[0], c[1], hi[2] + 1.2 * r], c]}
    for name, sx, sy in (("ne", 1, 1), ("nw", -1, 1), ("se", 1, -1), ("sw", -1, -1)):
        out[name] = [[c[0] + sx * 0.6 * r, c[1] + sy * 0.6 * r, hi[2] + 0.5 * r], c]
    return out


def render(src, out_dir, cams_path, ref_dir):
    import numpy as np
    from mathutils import Vector
    from mathutils.kdtree import KDTree
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    os.makedirs(out_dir, exist_ok=True)
    objs = meshes()
    gel = [o for o in objs if o.name.endswith("_GroundEl")]
    if cams_path == "-":
        cams = cams_for(gel or objs)
        with open(os.path.join(out_dir, "cams.json"), "w", encoding="utf-8") as f:
            json.dump(cams, f)
    else:
        with open(cams_path, encoding="utf-8") as f:
            cams = json.load(f)
    moves = {}
    for o in objs:
        arr = np.array([tuple(o.matrix_world @ v.co) for v in o.data.vertices], dtype=np.float64)
        key = o.name.split("_")[-1]
        np.save(os.path.join(out_dir, f"verts_{key}.npy"), arr)
        if ref_dir:
            ref = np.load(os.path.join(ref_dir, f"verts_{key}.npy"))
            kd = KDTree(len(ref))
            for i, p in enumerate(ref):
                kd.insert(p, i)
            kd.balance()
            moves[key] = {"verts": len(arr), "ref_verts": len(ref),
                          "max_move_m": max((kd.find(p)[2] for p in arr), default=0.0)}
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "SINGLE"
    sc.render.resolution_x, sc.render.resolution_y = 1200, 900
    sc.render.image_settings.file_format = "PNG"
    cam = bpy.data.objects.new("Cam207", bpy.data.cameras.new("Cam207"))
    sc.collection.objects.link(cam)
    cam.data.lens = 35
    cam.data.clip_start = 0.05
    cam.data.clip_end = 100000
    sc.camera = cam
    for subset, keep in (("gel", set(o.name for o in gel)), ("all", set(o.name for o in objs))):
        if not keep:
            continue
        for o in objs:
            o.hide_render = o.name not in keep
        for cull in (True, False):
            sc.display.shading.show_backface_culling = cull
            for name, (loc, tgt) in cams.items():
                cam.location = loc
                cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
                sc.render.filepath = os.path.join(out_dir, f"{subset}_{'cull' if cull else 'two'}_{name}.png")
                bpy.ops.render.render(write_still=True)
    with open(os.path.join(out_dir, "render.json"), "w", encoding="utf-8") as f:
        json.dump({"meshes": [o.name for o in objs], "moves": moves}, f, indent=1)
    print("R207-RENDER-OK")


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    if a[0] == "derive":
        derive(a[1], a[2], a[3], a[4])
    elif a[0] == "render":
        render(a[1], a[2], a[3], a[4] if len(a) > 4 else None)
    else:
        raise SystemExit(f"unknown mode {a[0]}")


main()
