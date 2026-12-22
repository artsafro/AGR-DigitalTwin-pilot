"""Pattern: new-case. Snapshot tagged objects or apply reviewed moves to a fresh sibling .blend."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    if (scene.unit_settings.scale_length != 1 or scene.unit_settings.system == "IMPERIAL"
            or bpy.data.libraries or len(bpy.data.scenes) != 1):
        raise ValueError("expected one local metre scene")
    bpy.context.view_layer.update()
    parts = {}
    for obj in scene.objects:
        if "agr_id" not in obj:
            continue
        key = obj["agr_id"]
        if (not isinstance(key, str) or not key.strip() or key in parts or obj.type != "MESH"
                or obj.mode != "OBJECT" or obj.name not in bpy.context.view_layer.objects):
            raise ValueError("expected unique visible-layer agr_id mesh objects in object mode")
        parts[key] = obj
    if not parts:
        raise ValueError("no tagged components")
    return parts


def dependent(objects):
    """A cutter, constraint target or instanced collection can affect other objects."""
    users = bpy.data.user_map()
    protected = set()
    for obj in objects.values():
        stack = [obj]
        seen = set()
        while stack:
            item = stack.pop()
            if item in seen:
                continue
            seen.add(item)
            for ref in users.get(item, ()):
                if isinstance(ref, bpy.types.Collection):
                    stack.append(ref)
                elif not isinstance(ref, bpy.types.Scene):
                    protected.add(obj.name)
    return protected


def locked(obj, protected):
    return bool(obj.name in protected or obj.get("agr_lock") or obj.parent or obj.children or obj.animation_data
                or obj.constraints or obj.modifiers or obj.data.shape_keys or obj.data.animation_data
                or any(obj.lock_location) or obj.rigid_body or obj.is_instancer)


def snapshot(objects, scene_hash):
    protected = dependent(objects)
    parts = []
    for key, obj in sorted(objects.items()):
        mesh = obj.data
        slots = [s.material.name if s.material else "unassigned" for s in obj.material_slots]
        parts.append(dict(id=key, kind=obj.get("agr_kind", "unclassified"), locked=locked(obj, protected),
                          vertices=[list(obj.matrix_world @ v.co) for v in mesh.vertices],
                          faces=[list(p.vertices) for p in mesh.polygons],
                          materials=[slots[p.material_index] if slots else "unassigned" for p in mesh.polygons]))
    data = dict(schema="agr-review-mesh/1", units="m", scene_sha256=scene_hash, parts=parts)
    return (json.dumps(data, allow_nan=False, sort_keys=True) + "\n").encode()


def moves(args, objects, scene_hash):
    raw = args.report.read_bytes()
    if sha256(raw).hexdigest() != args.sha256:
        raise ValueError("report hash mismatch")
    report = json.loads(raw)
    if (report["schema"] != "agr-twin-review/1" or report.get("mode") != "revision"
            or report["units"] != "m" or report["scene_sha256"] != scene_hash
            or report["inputs"][report["sources"]["working"]["path"]] != sha256(snapshot(objects, scene_hash)).hexdigest()):
        raise ValueError("stale or mismatched working scene")
    protected = dependent(objects)
    result = {}
    for row in report["components"]:
        if row["action"] != "translate":
            continue
        obj = objects[row["id"]]
        xyz = row["translation_m"]
        if (locked(obj, protected) or obj.name in result or len(xyz) != 3 or row["source_changes"] != ["vertices"]
                or set(row["local_changes"]) - {"materials"}
                or any(type(n) not in (float, int) or not math.isfinite(n) for n in xyz)):
            raise ValueError("invalid or protected translation")
        result[obj.name] = xyz
    if not result or len(result) != report["counts"]["translate"]:
        raise ValueError("no consistent moves")
    return result


def apply(args, objects, scene_hash):
    output = args.output
    if output.suffix != ".blend" or output.parent != args.scene.parent:
        raise ValueError("expected fresh sibling .blend")
    changes = moves(args, objects, scene_hash)
    expected = {obj.name: [list(r) for r in obj.matrix_world] for obj in bpy.context.scene.objects}
    world = {}
    for name, delta in changes.items():
        obj = bpy.data.objects[name]
        world[name] = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
        for i, value in enumerate(delta):
            expected[name][i][3] += value
            obj.location[i] += value
    bpy.context.view_layer.update()
    with TemporaryDirectory(dir=output.parent) as tmp:
        draft = Path(tmp) / output.name
        bpy.ops.wm.save_as_mainfile(filepath=str(draft), copy=True, relative_remap=False)
        load(draft)
        actual = {obj.name: obj.matrix_world for obj in bpy.context.scene.objects}
        if expected.keys() != actual.keys() or any(
                not math.isfinite(actual[name][i][j]) or abs(value - actual[name][i][j]) > 1e-6
                for name, matrix in expected.items() for i, row in enumerate(matrix) for j, value in enumerate(row)):
            raise ValueError("unexpected object transform after reopening")
        # Blender stores single-precision coordinates. A changed transform can
        # still leave the evaluated world vertices unmoved at a large origin.
        for name, prior in world.items():
            obj = bpy.data.objects[name]
            for point, vertex in zip(prior, obj.data.vertices, strict=True):
                position = obj.matrix_world @ vertex.co
                for before, after, delta in zip(point, position, changes[name], strict=True):
                    if not math.isfinite(after) or abs((after-before)-delta) > 1e-6:
                        raise ValueError("translation lost precision in world coordinates")
        if digest(args.scene) != scene_hash:
            raise ValueError("scene changed during update")
        os.link(draft, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    if (args.scene.suffix != ".blend" or args.scene.resolve() != args.scene or args.output.exists()
            or args.output.parent.resolve() != args.output.parent or bool(args.report) != bool(args.sha256)):
        raise ValueError("use absolute ordinary paths and a fresh output")
    scene_hash = digest(args.scene)
    objects = load(args.scene)
    if args.report:
        apply(args, objects, scene_hash)
    elif args.output.suffix == ".json" and scene_hash == digest(args.scene):
        data = snapshot(objects, scene_hash)
        with args.output.open("xb") as f:
            f.write(data)
    else:
        raise ValueError("expected snapshot JSON or reviewed report and digest")


if __name__ == "__main__":
    main()
