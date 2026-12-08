"""Blender side of `agr scene prepare` (#1867, step 0 [D390]): layered copy of a Revit FBX for Artem's correction.

Pattern: n/a | new-case: imports SRC.fbx (never saved back), puts every mesh into one collection per layer (named by
the Max layer, e.g. 01_ТЕЛО), colours objects by layer, writes NEW scene_layers.blend, split_PROPOSED.fbx (one root
empty per layer, so the grouping survives the FBX into 3ds Max) and Workbench renders for the review sheet.

    blender44 -b --factory-startup --python tools/methods/body/scene_prepare_blender.py -- SRC.fbx ASSIGN.json OUT_DIR

ASSIGN.json (written by dt_ai.intake.scene_prepare): {"layers": [{"id", "max_layer", "color"}], "objects": {name: id},
"dropped": [names with no geometry], "closeups": [id, ...]}. Writes OUT_DIR/blend_report.json with collection counts,
missing and unassigned names, confirmed vertex-less drops, nonmesh count and render paths. Every output must be new.
"""
import json
import os
import sys

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402


def _new(path):
    if os.path.exists(path):
        raise SystemExit(f"refused: {path} exists")
    return path


def _frame(scene, cam, objs, direction, res, margin=0.0):
    coords = [ob.matrix_world @ Vector(c) for ob in objs for c in ob.bound_box]
    if not coords:
        return None
    lo = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
    hi = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
    centre = (lo + hi) / 2
    d = Vector(direction).normalized()
    cam.location = centre + d * max((hi - lo).length, 1.0) * 2.0
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x, scene.render.resolution_y = res
    if margin:
        # Use the camera plane to size both axes explicitly; a landscape contact
        # sheet otherwise crops tall groups even when the XY crop contains them.
        coords.extend(Vector((x, y, z)) for x in (lo.x - margin, hi.x + margin)
                      for y in (lo.y - margin, hi.y + margin) for z in (lo.z, hi.z))
        orientation = cam.rotation_euler.to_quaternion()
        plane = [orientation.inverted() @ (c - centre) for c in coords]
        left, right = min(c.x for c in plane), max(c.x for c in plane)
        bottom, top = min(c.y for c in plane), max(c.y for c in plane)
        cam.location = centre + orientation @ Vector(((left + right) / 2, (bottom + top) / 2,
                                                        max(c.z for c in plane) + 1.0))
        cam.data.ortho_scale = 1.08 * max(right - left, (top - bottom) * res[0] / res[1])
        return lo, hi
    flat = [v for c in coords for v in c]
    loc, scale = cam.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), flat)
    cam.location = loc
    cam.data.ortho_scale = scale * 1.08
    return lo, hi


def _render(scene, cam, objs, path, direction=(1.0, -1.4, 0.9), res=(1600, 1000)):
    if _frame(scene, cam, objs, direction, res) is None:
        return None
    scene.render.filepath = _new(path)
    bpy.ops.render.render(write_still=True)
    return os.path.basename(path)


def _question_panels(src, request, out):
    with open(request, encoding="utf-8") as stream:
        data = json.load(stream)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    scene = bpy.context.scene
    meshes = {ob.name: ob for ob in scene.objects if ob.type == "MESH" and ob.data.vertices}
    inventory = set(data["inventory"])
    missing = sorted(inventory - meshes.keys())
    no_faces = sorted(name for group in data["groups"] for name in group
                      if name in meshes and not meshes[name].data.polygons)
    with open(_new(os.path.join(out, "question-inventory.json")), "x", encoding="utf-8") as stream:
        json.dump({"missing": missing, "no_faces": no_faces}, stream, ensure_ascii=False)
    if missing or no_faces:
        raise ValueError("question geometry not matched")
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "OBJECT"
    scene.display.shading.show_cavity = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    camera = bpy.data.cameras.new("Question camera")
    camera.type = "ORTHO"
    camera.clip_end = 10000
    cam = bpy.data.objects.new("Question camera", camera)
    scene.collection.objects.link(cam)
    scene.camera = cam
    bounds = {name: [ob.matrix_world @ Vector(corner) for corner in ob.bound_box] for name, ob in meshes.items()
              if name in inventory}
    out_rows = []
    for i, group in enumerate(data["groups"]):
        targets = set(group)
        box = _frame(scene, cam, [meshes[name] for name in sorted(targets)], (1.0, -1.4, 1.2), (1600, 860), 10.0)
        if box is None:
            raise ValueError("empty question geometry")
        lo, hi = box
        context = {name for name, corners in bounds.items() if name not in targets
                   and all(max(c[axis] for c in corners) >= lo[axis] - 10 and
                           min(c[axis] for c in corners) <= hi[axis] + 10 for axis in range(2))}
        record = {}
        for suffix, visible, colour, alpha in (("context", context, (.52, .52, .52, 1), False),
                                               ("targets", targets, (.95, .045, .018, 1), True)):
            for ob in scene.objects:
                if ob != cam:
                    ob.hide_render = ob.name not in visible
                    if not ob.hide_render:
                        ob.color = colour
            record["highlighted" if alpha else "context"] = sorted(
                ob.name for ob in meshes.values() if not ob.hide_render)
            scene.render.film_transparent = alpha
            scene.render.filepath = _new(os.path.join(out, f"question-{i}-{suffix}.png"))
            bpy.ops.render.render(write_still=True)
        out_rows.append(record)
    with open(_new(os.path.join(out, "question-renders.json")), "x", encoding="utf-8") as stream:
        json.dump(out_rows, stream, ensure_ascii=False)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(argv) == 4 and argv[0] == "--question-panels":
        return _question_panels(*argv[1:])
    if len(argv) != 3:
        raise SystemExit("usage: scene_prepare_blender.py -- SRC.fbx ASSIGN.json OUT_DIR")
    src, assign_path, out = argv
    with open(assign_path, encoding="utf-8") as fh:
        assign = json.load(fh)
    blend, fbx, report = (os.path.join(out, n) for n in ("scene_layers.blend", "split_PROPOSED.fbx", "blend_report.json"))
    for p in (blend, fbx, report):
        _new(p)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    scene = bpy.context.scene
    layers = {la["id"]: la for la in assign["layers"]}
    colls, roots = {}, {}
    for lid, la in layers.items():
        c = bpy.data.collections.new(la["max_layer"])
        scene.collection.children.link(c)
        c.color_tag = "NONE"
        colls[lid] = c
        e = bpy.data.objects.new(la["max_layer"], None)
        c.objects.link(e)
        roots[lid] = e
    counts = {lid: 0 for lid in layers}
    unassigned, nonmesh, by_layer = [], 0, {lid: [] for lid in layers}
    expected_drops = set(assign.get("dropped", []))
    dropped = []
    names = set()
    for ob in list(scene.objects):
        if ob.type == "EMPTY" and ob.name in {la["max_layer"] for la in layers.values()}:
            continue
        if ob.type != "MESH":
            nonmesh += 1
            continue
        if ob.name in expected_drops and not ob.data.vertices:
            dropped.append(ob.name)
            bpy.data.objects.remove(ob, do_unlink=True)
            continue
        names.add(ob.name)
        lid = assign["objects"].get(ob.name)
        if lid not in layers:
            unassigned.append(ob.name)
            continue
        mw = ob.matrix_world.copy()
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        colls[lid].objects.link(ob)
        ob.parent = roots[lid]
        ob.matrix_world = mw
        r, g, b = (v / 255.0 for v in layers[lid]["color"])
        ob.color = (r, g, b, 1.0)
        counts[lid] += 1
        by_layer[lid].append(ob)
    missing = sorted(set(assign["objects"]) - names)
    for ob in list(scene.objects):  # source empties left without children are dropped from the proposed copy
        if ob.type == "EMPTY" and ob not in roots.values() and not ob.children:
            bpy.data.objects.remove(ob)
    bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    bpy.ops.object.select_all(action="DESELECT")
    for lid in layers:
        roots[lid].select_set(True)
        for ob in by_layer[lid]:
            ob.select_set(True)
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, object_types={"EMPTY", "MESH"}, apply_unit_scale=True,
                             add_leaf_bones=False, bake_anim=False)
    # renders: Workbench, object colours, orthographic
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "OBJECT"
    scene.display.shading.show_cavity = True
    scene.render.film_transparent = False
    scene.world = scene.world or bpy.data.worlds.new("w")
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    renders = {}
    every = [ob for obs in by_layer.values() for ob in obs]
    shown = [ob for ob in every if ob not in by_layer.get("INTERIOR_OUT", [])]
    for ob in by_layer.get("INTERIOR_OUT", []):
        ob.hide_render = True
    renders["overview"] = _render(scene, cam, shown or every, os.path.join(out, "render_overview.png"))
    for lid in assign.get("closeups", []):
        obs = by_layer.get(lid) or []
        if not obs:
            continue
        seed = obs[len(obs) // 2].matrix_world.translation
        near = [ob for ob in obs if (ob.matrix_world.translation - seed).length < 8.0] or obs[:1]
        renders[lid] = _render(scene, cam, near, os.path.join(out, f"render_{lid}.png"), res=(800, 640))
    rep = {"schema": "agr-scene-blend/1", "collections": counts, "missing": missing, "unassigned": sorted(unassigned),
           "dropped": sorted(dropped),
           "nonmesh": nonmesh, "renders": {k: v for k, v in renders.items() if v}, "blend": os.path.basename(blend),
           "fbx": os.path.basename(fbx), "blender": bpy.app.version_string}
    with open(report, "x", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    print("SCENE_BLEND_OK", counts)


main()
