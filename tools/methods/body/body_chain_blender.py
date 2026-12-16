"""new-case: native copy and world-triangle readback for the bounded wall review chain."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, allow_nan=False)


def new_path(path):
    if path.exists() or path.is_symlink():
        raise ValueError(f"Refusing to replace {path}")
    return str(path)


def open_meshes(blend):
    bpy.ops.wm.open_mainfile(filepath=str(blend), load_ui=False, use_scripts=False)
    return {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}


def triangles(obj):
    if obj.modifiers or obj.data.shape_keys:
        raise ValueError(f"Unsupported evaluated geometry: {obj.name}")
    mesh = obj.data
    mesh.calc_loop_triangles()
    xyz = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", xyz)
    matrix = np.asarray(obj.matrix_world, dtype=float)
    world = xyz.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]
    idx = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", idx)
    if not idx.size or not np.isfinite(world).all():
        raise ValueError(f"Empty or non-finite mesh: {obj.name}")
    return world[idx.reshape(-1, 3)].tolist()


def apply_copy(blend, config, out):
    manifest = read(config)
    objects = open_meshes(blend)
    if set(objects) != set(manifest["inventory"]):
        raise ValueError(f"Scene/census mesh mismatch: {sorted(set(objects) ^ set(manifest['inventory']))[:20]}")
    scene = bpy.context.scene
    for layer, names in manifest["layers"].items():
        if not names:
            continue
        label = f"AGR_{layer}"
        if bpy.data.collections.get(label) or bpy.data.objects.get(label):
            raise ValueError(f"Layer already exists: {label}")
        col = bpy.data.collections.new(label)
        scene.collection.children.link(col)
        parent = bpy.data.objects.new(label, None)
        col.objects.link(parent)
        for name in names:
            obj = objects[name]
            matrix = obj.matrix_world.copy()
            col.objects.link(obj)
            for old in list(obj.users_collection):
                if old != col:
                    old.objects.unlink(obj)
            obj.parent = parent
            obj.matrix_parent_inverse.identity()
            obj.matrix_world = matrix
    bpy.context.view_layer.update()
    result = bpy.ops.wm.save_as_mainfile(filepath=new_path(out / "scene_layers.blend"), copy=True)
    if result != {"FINISHED"}:
        raise ValueError(f"Blend save: {result}")
    result = bpy.ops.export_scene.fbx(filepath=new_path(out / "split_CORRECTED.fbx"), object_types={"MESH", "EMPTY"},
                                      apply_unit_scale=True, bake_anim=False, add_leaf_bones=False)
    if result != {"FINISHED"}:
        raise ValueError(f"FBX export: {result}")


def dump_geometry(blend, config, out):
    layers = read(config)["layers"]
    meshes = open_meshes(blend)
    groups = {}
    for key in ("BODY", "WINDOWS"):
        names = layers[key]
        collection = bpy.data.collections.get(f"AGR_{key}")
        actual = {obj.name for obj in collection.objects if obj.type == "MESH"} if collection else set()
        if not actual or len(actual) != len(names) or actual != set(names):
            raise ValueError(f"AGR_{key} membership mismatch: {sorted(set(names) ^ actual)}")
        groups[key] = {}
        for name in names:
            groups[key][name] = triangles(meshes[name])
    write(out, groups)


def dump_body(blend, out):
    objects = open_meshes(blend)
    if set(objects) != {"SM_Body_Main"}:
        raise ValueError(f"Expected only a new body mesh, found {sorted(objects)}")
    write(out, triangles(objects["SM_Body_Main"]))


def component_copy(blend, config, out, report):
    """Create and reopen a review-only copy. Keep all components separate from the body."""
    objects = open_meshes(blend)
    if set(objects) != {"SM_Body_Main"}:
        raise ValueError("expected only the measured body")
    original = triangles(objects["SM_Body_Main"])
    packet = read(config)
    if packet["schema"] != "agr-component-copy/1" or packet["status"] != "review_copy":
        raise ValueError("unexpected component packet")
    collection = bpy.data.collections.new("AGR_COMPONENT_REVIEW")
    bpy.context.scene.collection.children.link(collection)
    materials = {}
    for item in packet["meshes"]:
        mesh = bpy.data.meshes.new(item["name"])
        mesh.from_pydata(item["vertices"], [], item["triangles"])
        if mesh.validate():
            raise ValueError("component geometry changed on import")
        obj = bpy.data.objects.new(item["name"], mesh)
        collection.objects.link(obj)
        obj["agr_type"] = item["type_id"]
        obj["agr_target"] = item["target"]
        ids = sorted(set(item["material_ids"]))
        for mid in ids:
            if mid not in materials:
                mat = bpy.data.materials.new(f"AGR_Review_{mid}")
                mat["agr_id"] = mid
                mat.diffuse_color = {1: (.055, .08, .1, 1), 10: (.16, .4, .57, 1),
                                     3: (.5, .23, .09, 1), 6: (.1, .12, .14, 1)}.get(mid, (.4, .36, .3, 1))
                materials[mid] = mat
            mesh.materials.append(materials[mid])
        for face, mid in zip(mesh.polygons, item["material_ids"], strict=True):
            face.material_index = ids.index(mid)
    if bpy.ops.wm.save_as_mainfile(filepath=new_path(out), copy=True) != {"FINISHED"}:
        raise ValueError("component copy save failed")
    reopened = open_meshes(out)
    if triangles(reopened.pop("SM_Body_Main")) != original or len(reopened) != len(packet["meshes"]):
        raise ValueError("body or inventory changed")
    worst = 0.
    for item in packet["meshes"]:
        obj = reopened.pop(item["name"])
        expected = np.asarray(item["vertices"])[item["triangles"]]
        actual = np.asarray(triangles(obj))
        mids = [obj.data.materials[p.material_index]["agr_id"] for p in obj.data.polygons]
        if (actual.shape != expected.shape or mids != item["material_ids"]
                or obj["agr_type"] != item["type_id"] or obj["agr_target"] != item["target"]):
            raise ValueError("component readback mismatch")
        worst = max(worst, float(np.max(np.abs(expected - actual))))
    if worst > .001:
        raise ValueError("component coordinates drifted by more than 1 mm")
    write(report, dict(blender=bpy.app.version_string, body_unchanged=True, meshes=len(packet["meshes"]),
                       max_coordinate_error_m=worst, version_sha256=packet["version_sha256"]))


if __name__ == "__main__":
    command, *args = sys.argv[sys.argv.index("--") + 1:]
    {"apply": apply_copy, "geometry": dump_geometry, "body": dump_body, "components": component_copy}[command](*map(Path, args))
