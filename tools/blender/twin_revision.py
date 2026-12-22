"""Pattern: new-case. Snapshot tagged objects or apply reviewed changes to a fresh sibling .blend."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from tempfile import mkstemp

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from dt_ai.geometry import twin_resize, twin_texture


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


def dependent(objects, edges=None):
    """A cutter, constraint target or instanced collection can affect other objects."""
    users = bpy.data.user_map()
    managed = {obj: key for key, obj in objects.items()}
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
                    if edges is not None and isinstance(ref, bpy.types.Object) and ref in managed:
                        edges[managed[ref]].add(managed[obj])
    return protected


def locked(obj, protected):
    return bool(obj.name in protected or obj.get("agr_lock") or obj.parent or obj.children or obj.animation_data
                or obj.constraints or obj.modifiers or obj.data.shape_keys or obj.data.animation_data
                or any(obj.lock_location) or obj.rigid_body or obj.is_instancer)


def repeat_surface(obj):
    """Only explicitly declared diffuse repeat tiles on a single isolated quad."""
    tile = obj.get("agr_repeat_udim")
    mesh = obj.data
    if (type(tile) is not int or len(mesh.uv_layers) != 1 or len(mesh.polygons) != 1
            or len(mesh.loops) != 4 or len(obj.material_slots) != 1):
        return None
    mat = obj.material_slots[0].material
    if not mat or not mat.use_nodes or not mat.node_tree:
        return None
    shaders = [n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"]
    if len(shaders) != 1:
        return None
    links = shaders[0].inputs["Base Color"].links
    if len(links) != 1 or links[0].from_node.type != "TEX_IMAGE":
        return None
    tex = links[0].from_node
    outputs = [n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL"]
    if len(outputs) != 1 or not outputs[0].is_active_output or outputs[0].target != "ALL":
        return None
    surface = outputs[0].inputs["Surface"].links
    if (len(surface) != 1 or surface[0].from_node != shaders[0] or len(mat.node_tree.links) != 2
            or any(n.mute for n in (tex, shaders[0], outputs[0]))
            or any(not link.is_valid or link.is_muted for link in mat.node_tree.links)):
        return None
    image = tex.image
    if (not image or not image.size[0] or tex.projection != "FLAT" or tex.inputs["Vector"].is_linked
            or image.size[0] != image.size[1] or links[0].from_socket.name != "Color"):
        return None
    if image.source == "TILED":
        if not image.tiles.active or image.tiles.active.number != tile:
            return None
    elif tile != 1001 or image.source not in ("FILE", "GENERATED") or tex.extension != "REPEAT":
        return None
    layer = mesh.uv_layers[0]
    return dict(tile=tile, size=image.size[0], layer=layer.name, uv=[list(p.uv) for p in layer.data])


def snapshot(objects, scene_hash):
    edges = {k: set() for k in objects}
    protected = dependent(objects, edges)
    parts = []
    for key, obj in sorted(objects.items()):
        mesh = obj.data
        declared = json.loads(obj.get("agr_depends_on", "[]"))
        if not isinstance(declared, list) or any(not isinstance(k, str) or k == key for k in declared):
            raise ValueError("agr_depends_on must be a JSON array of other IDs")
        edges[key].update(declared)
        slots = [s.material.name if s.material else "unassigned" for s in obj.material_slots]
        parts.append(dict(id=key, kind=obj.get("agr_kind", "unclassified"), locked=locked(obj, protected),
                          vertices=[list(obj.matrix_world @ v.co) for v in mesh.vertices],
                          faces=[list(p.vertices) for p in mesh.polygons],
                          materials=[slots[p.material_index] if slots else "unassigned" for p in mesh.polygons]))
        if "agr_repeat_udim" in obj:
            parts[-1]["repeat_udim"] = repeat_surface(obj)
        if edges[key]:
            parts[-1]["depends_on"] = sorted(edges[key])
    data = dict(schema="agr-review-mesh/1", units="m", scene_sha256=scene_hash, parts=parts)
    return (json.dumps(data, allow_nan=False, sort_keys=True) + "\n").encode()


def appearance(obj, cache):
    """Fingerprint loop correspondence, hand-authored UVs, slots and direct texture bindings."""
    mesh = obj.data
    materials = []
    for slot in obj.material_slots:
        mat = slot.material
        if not mat:
            materials.append([slot.link, None])
            continue
        if mat in cache:
            materials.append([slot.link, cache[mat]])
            continue
        images, links = [], []
        if mat.node_tree:
            for node in mat.node_tree.nodes:
                image = getattr(node, "image", None)
                if image:
                    images.append((node.name, image.name, image.filepath,
                                   [sha256(p.packed_file.data).hexdigest() for p in image.packed_files]))
            links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                            l.to_socket.identifier) for l in mat.node_tree.links)
        cache[mat] = [mat.name, sorted(images), links]
        materials.append([slot.link, cache[mat]])
    data = [materials, [(list(p.vertices), p.material_index) for p in mesh.polygons],
            [(list(e.vertices), e.use_seam) for e in mesh.edges], mesh.uv_layers.active_index,
            [(uv.name, uv.active_render, [list(loop.uv) for loop in uv.data]) for uv in mesh.uv_layers]]
    return sha256(json.dumps(data, allow_nan=False).encode()).hexdigest()


def changes_for(args, objects, scene_hash):
    raw = args.report.read_bytes()
    if sha256(raw).hexdigest() != args.sha256:
        raise ValueError("report hash mismatch")
    report = json.loads(raw)
    if (report["schema"] != "agr-twin-review/1" or report.get("mode") != "revision"
            or report["units"] != "m" or report["scene_sha256"] != scene_hash
            or report["inputs"][report["sources"]["working"]["path"]] != sha256(snapshot(objects, scene_hash)).hexdigest()):
        raise ValueError("stale or mismatched working scene")
    protected = dependent(objects)
    graph = report.get("graph", {})
    held = set(graph.get("held", []))
    order = {key: i for i, key in enumerate(graph.get("order", []))}
    result = {}
    for row in report["components"]:
        if row["action"] not in ("translate", "resize"):
            continue
        obj = objects[row["id"]]
        if (locked(obj, protected) or obj.name in result or row["id"] in held
                or row["source_changes"] != ["vertices"] or set(row["local_changes"]) - {"materials"}):
            raise ValueError("invalid or protected update")
        if row["action"] == "translate":
            xyz = row["translation_m"]
            if len(xyz) != 3 or any(type(n) not in (float, int) or not math.isfinite(n) for n in xyz):
                raise ValueError("invalid translation")
        elif any(obj.lock_scale) or obj.data.has_custom_normals:
            raise ValueError("scale lock or custom split normals require manual review")
        result[obj.name] = row
    if not result or any(sum(r["action"] == action for r in result.values()) != report["counts"].get(action, 0)
                         for action in ("translate", "resize")):
        raise ValueError("no consistent updates")
    return sorted(result.items(), key=lambda pair: order.get(pair[1]["id"], len(order)))


def resize(obj, points, spec):
    after = twin_resize.targets(points, [list(p.vertices) for p in obj.data.polygons], spec)
    inverse = obj.matrix_world.inverted()
    # A shared mesh may also be used by unmanaged assets. Detach just this instance.
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    for vertex, point in zip(obj.data.vertices, after, strict=True):
        vertex.co = inverse @ Vector(point)
    obj.data.update()
    return after


def update_uv(obj, points, after, proposal):
    face = list(obj.data.polygons[0].vertices)
    expected = twin_texture.adapt([points[i] for i in face], [after[i] for i in face],
                                  repeat_surface(obj), proposal["limits"])
    if expected is None or expected != {k:v for k,v in proposal.items() if k != "preserved_uv_ratio"}:
        raise ValueError("incompatible UV proposal")
    for corner, uv in zip(obj.data.uv_layers[0].data, expected["target_uv"], strict=True):
        corner.uv = uv


def apply(args, objects, scene_hash):
    output = args.output
    if output.suffix != ".blend" or output.parent != args.scene.parent:
        raise ValueError("expected fresh sibling .blend")
    changes = changes_for(args, objects, scene_hash)
    expected = {obj.name: [list(r) for r in obj.matrix_world] for obj in bpy.context.scene.objects}
    world, surfaces, cache, repeats = {}, {}, {}, {}
    for name, row in changes:
        obj = bpy.data.objects[name]
        points = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
        surfaces[name] = appearance(obj, cache)
        if row["action"] == "resize":
            spec = row["resize"]
            if "texture" in row:
                if spec["uv"] != "vpm-repeat" or spec["edge_density_ratio"] != [1., 1.]:
                    raise ValueError("inconsistent adaptive texture plan")
                spec = dict(spec, uv="preserve", edge_density_ratio=row["texture"]["preserved_uv_ratio"])
            world[name] = resize(obj, points, spec)
            if "texture" in row:
                repeats[name] = row["texture"]
                update_uv(obj, points, world[name], repeats[name])
                surfaces[name] = appearance(obj, cache)
        else:
            delta = row["translation_m"]
            world[name] = [[x+d for x, d in zip(p, delta)] for p in points]
            for i, value in enumerate(delta):
                expected[name][i][3] += value
                obj.location[i] += value
    bpy.context.view_layer.update()
    # A nested draft changes the meaning of Blender's //relative texture paths.
    fd, name = mkstemp(dir=output.parent, suffix=".blend", prefix=".agr-")
    os.close(fd)
    draft = Path(name)
    try:
        prefs = bpy.context.preferences.filepaths
        backups = prefs.save_version
        try:
            prefs.save_version = 0
            bpy.ops.wm.save_as_mainfile(filepath=str(draft), copy=True, relative_remap=False)
        finally:
            prefs.save_version = backups
        cache.clear()
        load(draft)
        actual = {obj.name: obj.matrix_world for obj in bpy.context.scene.objects}
        if expected.keys() != actual.keys() or any(
                not math.isfinite(actual[name][i][j]) or abs(value - actual[name][i][j]) > 1e-6
                for name, matrix in expected.items() for i, row in enumerate(matrix) for j, value in enumerate(row)):
            raise ValueError("unexpected object transform after reopening")
        for name, targets in world.items():
            obj = bpy.data.objects[name]
            if appearance(obj, cache) != surfaces[name]:
                raise ValueError("UVs, seams, materials or texture bindings changed")
            vertices = [list(obj.matrix_world @ v.co) for v in obj.data.vertices]
            if name in repeats:
                proposal = repeats[name]
                actual = repeat_surface(obj)
                poly = [vertices[i] for i in obj.data.polygons[0].vertices]
                if not actual or not twin_texture.check_readback(poly, actual, proposal):
                    raise ValueError("reopened UV density or tile differs from the plan")
            if not twin_resize.consistent(targets, vertices, [list(p.vertices) for p in obj.data.polygons]):
                raise ValueError("collapsed or inverted face after reopening")
            for point, position in zip(targets, vertices, strict=True):
                for target, after in zip(point, position, strict=True):
                    if not math.isfinite(after) or abs(after-target) > 1e-6:
                        raise ValueError("update lost precision in world coordinates")
        if digest(args.scene) != scene_hash:
            raise ValueError("scene changed during update")
        os.link(draft, output)
    finally:
        draft.unlink(missing_ok=True)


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
