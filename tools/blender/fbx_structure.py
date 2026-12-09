"""FBX structure facts for the parts list, in an isolated factory Blender process [D110, D111] (#339).

    blender --background --factory-startup --python-exit-code 1 \\
        --python tools/blender/fbx_structure.py -- <model.fbx> <structure.json>

For first intake (no Blender required):

    python tools/blender/fbx_structure.py <model.fbx> <new-index.json> --inventory-limit N
    python tools/blender/fbx_structure.py <model.fbx> <new-measurement.json> --measure-index INDEX --model-id ID

The fbx_source_mesh_index/1 receipt covers source Mesh Model records and their direct FBX
Geometry/parent links. It skips geometry payloads, so it is not an imported geometry census,
Revit family/level schedule, or PartsList input. Import for world elevation, material,
topology and contact facts. Use an external deadline when importing large FBX files.

Facts only, no judgement: per object its type, parent, collections (layers), mesh data (shared = component),
material slots with per-face and per-triangle material index counts, triangles, world bounding box in metres and
connected components (vertex connectivity); bbox contacts within 2 mm; the FBX sha256, Blender version and units.
FBX carries no sections (`sections: "not_in_fbx"`). `src/dt_ai/parts/readers/fbx.py` turns the facts into a draft
parts list. Nothing is written on failure: exit 1 when the FBX does not import, exit 2 when it imports but holds no
non-empty mesh (like fbx_readback.py), exit 1 when the output path is the input.
Pattern: n/a | new-case: headless FBX structure facts for the gate-1 parts list (#339).
"""
import argparse
import hashlib
import importlib.util
import json
import math
import platform
import re
import struct
import sys
from pathlib import Path
from time import perf_counter
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[2]
TOLERANCE_M = 0.002


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_geometry = _load("parts_geometry", "src/dt_ai/parts/readers/geometry.py")
_header = _load("fbx_header", "src/twinqa/fbx_header.py")
_publish = _load("parts_publish", "src/dt_ai/parts/readers/publish.py")


def fail(code, message) -> NoReturn:
    print("FBX_STRUCTURE_ERROR", message, file=sys.stderr)
    print("FBX_STRUCTURE_ERROR", message)
    sys.stdout.flush()
    sys.exit(code)


def connected_components(mesh) -> int:
    parent = list(range(len(mesh.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for edge in mesh.edges:
        a, b = find(edge.vertices[0]), find(edge.vertices[1])
        if a != b:
            parent[a] = b
    return len({find(i) for i in range(len(parent))})


def object_facts(obj, scene, scale):
    facts = {"name": obj.name, "type": obj.type, "parent": obj.parent.name if obj.parent else None,
             "collections": sorted(c.name for c in obj.users_collection if c != scene.collection)}
    if obj.type != "MESH":
        return facts
    mesh = obj.data
    mesh.calc_loop_triangles()
    faces, tris = {}, {}
    for poly in mesh.polygons:
        faces[str(poly.material_index)] = faces.get(str(poly.material_index), 0) + 1
    for tri in mesh.loop_triangles:
        tris[str(tri.material_index)] = tris.get(str(tri.material_index), 0) + 1
    world = [obj.matrix_world @ v.co for v in mesh.vertices]
    if any(not math.isfinite(c) for p in world for c in p):
        raise ValueError("non-finite vertex coordinates: " + obj.name)
    if world:
        lo = [min(p[k] for p in world) * scale for k in range(3)]
        hi = [max(p[k] for p in world) * scale for k in range(3)]
    else:
        lo = hi = [0.0, 0.0, 0.0]
    facts.update({
        "mesh": mesh.name,
        "material_slots": [s.material.name if s.material else None for s in obj.material_slots],
        "face_material_counts": dict(sorted(faces.items(), key=lambda kv: int(kv[0]))),
        "triangle_material_counts": dict(sorted(tris.items(), key=lambda kv: int(kv[0]))),
        "triangles": len(mesh.loop_triangles), "polygons": len(mesh.polygons),
        "bbox": {"min": [round(c, 9) for c in lo], "max": [round(c, 9) for c in hi]},
        "connected_components": connected_components(mesh) if mesh.vertices else 0,
    })
    return facts


def index_nodes(data, start, end, version, *, root=False):
    """Walk headers only; a null sentinel must close the section being indexed."""
    while start < end:
        node = _header._read_header(data, start, end, version)
        if node is None:
            if not root and start + _header._header_len(version) != end:
                raise ValueError(f"early FBX terminator at offset {start}")
            return
        yield node
        start = node["end_offset"]
    raise ValueError(f"missing FBX terminator at offset {start}")


def array_span(data, node, formats):
    start, end = node["props_at"], node["props_end"]
    code = chr(data[start]) if start < end else ""
    if node["num_props"] != 1 or end - start < 13 or code not in formats or node["end_offset"] != end:
        raise ValueError(f"invalid FBX {node['name']} array header at offset {start}")
    count, compression, size = struct.unpack_from("<III", data, start + 1)
    if (size != end - start - 13 or not size or compression not in (0, 1)
            or (compression == 0 and size != count * formats[code])):
        raise ValueError(f"invalid FBX {node['name']} array span at offset {start}")
    return code, count, compression, start + 13, end


def index_facts(data, limit, *, capture=None):
    encoding, version = _header.fbx_header(data)
    if encoding != "binary" or version is None or not 7400 <= version <= 7700:
        raise ValueError("mesh index requires binary FBX 7.4–7.7")
    footer_magic = bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b")
    if (len(data) < 140 or not data.endswith(footer_magic) or
            data[-140:-16] != struct.pack("<I", version) + bytes(120)):
        raise ValueError("missing or invalid binary FBX footer")

    def children(node):
        return index_nodes(data, node["props_end"], node["end_offset"], version)

    def props(node):
        return _header._parse_props(data, node["props_at"], node["props_end"], node["num_props"])

    sections = {}
    required = {"Objects", "Connections"}
    wanted = required if capture is None else required | {"GlobalSettings", "Definitions"}
    for node in index_nodes(data, 27, len(data) - 140, version, root=True):
        name = node["name"]
        if name in wanted:
            if name in sections or node["num_props"] or node["props_at"] != node["props_end"]:
                raise ValueError(f"invalid or duplicate FBX section: {name}")
            sections[name] = node
    if not required <= sections.keys():
        raise ValueError("FBX index needs Objects and Connections sections")

    models, geometries, object_ids = {}, {}, set()
    model_nodes, geometry_arrays, other_objects = {}, {}, {}
    asset_proxies = set()
    for node in children(sections["Objects"]):
        kind = node["name"]
        if kind not in ("Model", "Geometry"):
            if capture is not None:
                obj_id, label, is_asset_proxy = auxiliary_object(data, node, props, children)
                if obj_id == 0 or obj_id in object_ids:
                    raise ValueError(f"invalid or duplicate FBX object ID {obj_id}")
                object_ids.add(obj_id)
                other_objects[obj_id] = label
                if is_asset_proxy:
                    asset_proxies.add(obj_id)
            continue
        record = props(node)
        if [code for code, _ in record] != ["L", "S", "S"]:
            raise ValueError(f"unsupported FBX {kind} record at offset {node['props_at']}")
        obj_id, label, subtype = (value for _, value in record)
        if obj_id == 0 or obj_id in object_ids:
            raise ValueError(f"invalid or duplicate FBX object ID {obj_id}")
        object_ids.add(obj_id)
        if kind == "Model":
            raw_name, sep, raw_kind = label.partition("\x00\x01")
            if not raw_name or not sep or raw_kind != "Model" or not subtype:
                raise ValueError(f"invalid FBX Model label/type for {obj_id}")
            models[obj_id] = (raw_name.encode("latin-1").decode("utf-8"), subtype)
            if capture is not None:
                model_nodes[obj_id] = node
        elif subtype == "Mesh":
            arrays = {}
            spans = {}
            for child in children(node):
                field = child["name"]
                if field in ("Vertices", "PolygonVertexIndex"):
                    if field in arrays:
                        raise ValueError(f"duplicate {field} for FBX geometry {obj_id}")
                    span = array_span(data, child, {"d": 8, "f": 4} if field == "Vertices" else {"i": 4})
                    arrays[field] = span[1]
                    if capture is not None:
                        spans[field] = span
            coords, corners = arrays.get("Vertices", 0), arrays.get("PolygonVertexIndex", 0)
            if coords < 9 or coords % 3 or corners < 3:
                raise ValueError(f"missing or invalid mesh arrays for FBX geometry {obj_id}")
            geometries[obj_id] = (coords // 3, corners)
            if capture is not None:
                geometry_arrays[obj_id] = spans
        elif capture is not None:
            other_objects[obj_id] = f"Geometry/{subtype}"

    links, parents = {}, {}
    extra_links, proxy_targets, proxy_extra = {}, {}, {}
    mesh_ids = {key for key, (_, subtype) in models.items() if subtype == "Mesh"}
    for node in children(sections["Connections"]):
        record = props(node)
        if node["name"] != "C" or not record or record[0][0] != "S":
            raise ValueError(f"unsupported FBX connection at offset {node['props_at']}")
        if record[0][1] != "OO":
            if capture is not None:
                if [code for code, _ in record] != ["S", "L", "L", "S"] or record[0][1] != "OP":
                    raise ValueError(f"unsupported FBX connection {record[0][1]!r} at offset {node['props_at']}")
                src, dst = record[1][1], record[2][1]
                prop = record[3][1]
                for endpoint in (src, dst):
                    if endpoint in models or endpoint in geometries:
                        extra_links.setdefault(endpoint, set()).add(f"OP {prop}")
                    if endpoint in asset_proxies:
                        proxy_extra.setdefault(endpoint, set()).add(f"OP {prop} {src} -> {dst}")
            continue  # property connections are not hierarchy or mesh links
        if [code for code, _ in record] != ["S", "L", "L"]:
            raise ValueError(f"invalid FBX OO connection at offset {node['props_at']}")
        src, dst = record[1][1], record[2][1]
        if src in asset_proxies:
            if dst in models:
                proxy_targets.setdefault(src, set()).add(dst)
                continue  # qualify the whole proxy after all its incident links are seen
            target = other_objects.get(dst)
            proxy_extra.setdefault(src, set()).add(f"outgoing OO {src} -> {target + ' ' if target else ''}{dst}")
        if dst in asset_proxies:
            source = other_objects.get(src)
            proxy_extra.setdefault(dst, set()).add(f"incoming OO {source + ' ' if source else ''}{src} -> {dst}")
        if src in geometries and dst in models:
            if dst not in mesh_ids or dst in links:
                raise ValueError(f"duplicate/ambiguous geometry link for FBX Model {dst}")
            links[dst] = src
        elif src in models and (dst == 0 or dst in models):
            if src in parents or src == dst:
                raise ValueError(f"invalid/ambiguous parent link for FBX Model {src}")
            parents[src] = dst
        elif capture is not None:
            incoming = other_objects.get(src, f"ID {src}")
            if dst in geometries or (dst in models and incoming not in
                    {"Material", "NodeAttribute/Null", "ObjectMetaData"}):
                extra_links.setdefault(dst, set()).add(f"incoming {incoming}")
            if src in models or src in geometries:
                extra_links.setdefault(src, set()).add(f"outgoing {other_objects.get(dst, f'ID {dst}')}")
    for proxy, offending in proxy_extra.items():
        if targets := proxy_targets.get(proxy):
            reasons = {f"{link} via {other_objects[proxy]}" for link in offending}
            for target in targets:
                extra_links.setdefault(target, set()).update(reasons)
    if not mesh_ids:
        fail(2, "FBX index holds no Mesh Model records")
    missing_geometry = mesh_ids - links.keys()
    if missing_geometry:
        raise ValueError(f"missing geometry link for FBX Mesh Model {min(missing_geometry)}")
    verified = {0}
    for key in models:
        seen = set()
        while key not in verified:
            if key in seen or key not in parents:
                raise ValueError(f"cyclic or missing parent link for FBX Model {key}")
            seen.add(key)
            key = parents[key]
        verified.update(seen)

    rows = []
    for key in sorted(mesh_ids, key=lambda key: (models[key][0], key))[:limit]:
        name, subtype = models[key]
        geometry, parent = links[key], parents[key]
        vertices, corners = geometries[geometry]
        rows.append({"model_id": str(key), "name": name, "fbx_type": subtype, "geometry_id": str(geometry),
                     "parent": {"model_id": str(parent), "name": models[parent][0]} if parent else None,
                     "declared_vertex_count": vertices, "declared_polygon_index_count": corners})
    if capture is not None:
        capture.update(sections=sections, children=children, props=props, models=models, model_nodes=model_nodes,
                       parents=parents, geometry_arrays=geometry_arrays, extra_links=extra_links,
                       units={"fbx": _header.fbx_units(data)})
    return {
        "format": "fbx_source_mesh_index/1", "fbx_version": version, "python": platform.python_version(),
        "geometry_payloads_validated": False,
        "unlinked_mesh_geometries": len(geometries.keys() - set(links.values())),
        "coverage": {"scope": "binary_fbx_mesh_model_records", "order": "name_then_model_id", "limit": limit,
                     "total": len(mesh_ids), "returned": len(rows), "omitted_by_limit": len(mesh_ids) - len(rows),
                     "non_mesh_models": len(models) - len(mesh_ids), "complete": len(mesh_ids) == len(rows)},
        "objects": rows,
    }


def auxiliary_object(data, node, props, children):
    """Classify connection endpoints without decoding unrelated object payloads."""
    start = node["props_at"]
    if node["props_end"] - start < 9 or data[start] != ord("L"):
        raise ValueError(f"unsupported FBX {node['name']} object identity at offset {start}")
    kind = node["name"]
    is_asset_proxy = False
    if kind in {"NodeAttribute", "Object"} and node["props_end"] - start < 1024:
        record = props(node)
        if [code for code, _ in record] == ["L", "S", "S"]:
            if kind == "NodeAttribute":
                kind += "/" + record[2][1]
            else:
                label, subtype = (value for _, value in record[1:])
                is_asset_proxy = (label.startswith("ProxyObject_") and not subtype
                                  and is_revit_asset_reference(node, props, children))
                label = label.encode("latin-1").decode("utf-8", errors="backslashreplace")
                if is_asset_proxy:
                    kind = f"Object/ProxyObject {label!r}"
                else:
                    kind = f"Object/{label!r} subtype={subtype!r}"
    return struct.unpack_from("<q", data, start + 1)[0], kind, is_asset_proxy


def is_revit_asset_reference(node, props, children):
    """Recognize the observed Properties70-only ADSK material asset reference, not a name alone."""
    if node["end_offset"] == node["props_end"]:
        return False
    fields = children(node)
    field = next(fields, None)
    if (field is None or next(fields, None) is not None or
            field["name"] != "Properties70" or field["num_props"] or
            field["props_at"] != field["props_end"] or field["end_offset"] == field["props_end"]):
        return False
    properties = children(field)
    prop = next(properties, None)
    if (prop is None or next(properties, None) is not None or
            prop["name"] != "P" or prop["num_props"] != 5 or prop["end_offset"] != prop["props_end"] or
            prop["props_end"] - prop["props_at"] >= 1024):
        return False
    record = props(prop)
    return (record[:4] == [("S", "ADSKAssetReferenceID"), ("S", "KString"), ("S", ""), ("S", "")]
            and record[4][0] == "S"
            and re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", record[4][1]) is not None)


def full_facts(scene, scale):
    objects = [object_facts(o, scene, scale) for o in sorted(scene.objects, key=lambda o: o.name)]
    meshes = [o for o in objects if o["type"] == "MESH"]
    if not any(o["triangles"] for o in meshes):
        fail(2, "FBX imports but holds no non-empty mesh")
    users = {}
    for o in meshes:
        users.setdefault(o["mesh"], []).append(o["name"])
    boxes = {o["name"]: (o["bbox"]["min"], o["bbox"]["max"]) for o in meshes if o["triangles"]}
    print("FBX_STRUCTURE_STAGE contacts", flush=True)
    return {
        "format": "fbx_structure/1", "sections": "not_in_fbx",
        "contact_tolerance_m": TOLERANCE_M, "objects": objects,
        "components": [{"mesh": m, "objects": sorted(n)} for m, n in sorted(users.items()) if len(n) > 1],
        "contacts": _geometry.contacts(boxes, TOLERANCE_M),
    }


def check_alias(source, out):
    if out.resolve() == source or (out.exists() and out.samefile(source)):
        fail(1, "the output path resolves to the input FBX")


def source_stamp(source):
    stat = source.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inventory-limit", type=int)
    mode.add_argument("--measure-index", type=Path)
    parser.add_argument("--model-id", action="append", default=[])
    opts = parser.parse_args(args)
    if opts.measure_index is not None:
        meter = _load("fbx_selected_geometry", "tools/blender/fbx_selected_geometry.py")
        code = meter.run(opts.source, opts.measure_index, opts.output, opts.model_id,
                         index_facts=index_facts, stamp=source_stamp, publish=_publish.publish)
        if code:
            sys.exit(code)
        return
    if opts.model_id:
        parser.error("--model-id requires --measure-index")
    if opts.inventory_limit is not None and opts.inventory_limit < 1:
        fail(1, "--inventory-limit must be a positive integer")
    source = opts.source.resolve()
    out = opts.output.absolute() if opts.inventory_limit is not None else opts.output.resolve()
    check_alias(source, out)
    stamp = source_stamp(source)
    data = source.read_bytes()
    identity = {"name": source.name, "path": str(source), "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data)}
    fbx_units = _header.fbx_units(data)
    if source_stamp(source) != stamp:
        fail(1, "input FBX changed while reading: " + str(source))
    started = perf_counter()
    if opts.inventory_limit is not None:
        facts = index_facts(data, opts.inventory_limit)
        for value in (fbx_units["unit_scale_factor"], fbx_units["original_unit_scale_factor"]):
            if value is not None and not math.isfinite(value):
                fail(1, "non-finite FBX unit metadata")
        facts.update(source=identity, units={"fbx": fbx_units}, timings_s={"import": None,
                     "index": perf_counter() - started})
        publish_facts(source, out, stamp, facts, "FBX_MESH_INDEX_OK", new=True)
        return

    del data
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("FBX_STRUCTURE_STAGE import legacy", flush=True)
    started = perf_counter()
    try:
        result = bpy.ops.import_scene.fbx(filepath=str(source))
    except Exception as exc:  # report, never hide
        fail(1, f"FBX import failed: {type(exc).__name__}: {exc}")
    if "FINISHED" not in result:
        fail(1, f"FBX import returned {sorted(result)}")
    import_seconds = perf_counter() - started
    scene = bpy.context.scene
    scale = float(scene.unit_settings.scale_length)
    if not math.isfinite(scale) or scale <= 0:
        fail(1, "invalid Blender scene scale")
    print("FBX_STRUCTURE_STAGE inventory", f"import_seconds={import_seconds:.6f}", flush=True)
    started = perf_counter()
    facts = full_facts(scene, scale)
    inventory_seconds = perf_counter() - started
    units = {"system": scene.unit_settings.system, "scale_length": scale,
             "length_unit": scene.unit_settings.length_unit, "bbox_unit": "m",
             "fbx": fbx_units}
    facts.update(source=identity, blender=bpy.app.version_string, units=units)
    print("FBX_STRUCTURE_STAGE publish", f"inventory_seconds={inventory_seconds:.6f}", flush=True)
    publish_facts(source, out, stamp, facts, "FBX_STRUCTURE_OK")


def publish_facts(source, out, stamp, facts, tag, *, new=False):
    started = perf_counter()
    payload = json.dumps(facts, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    check_alias(source, out)
    if source_stamp(source) != stamp:
        fail(1, "input FBX changed during inspection: " + str(source))
    _publish.publish(out, payload, replace=not new)
    elapsed = f"serialize_publish_seconds={perf_counter() - started:.6f}"
    if new:
        print(tag, elapsed, flush=True)
    else:
        print("FBX_STRUCTURE_STAGE done", elapsed, flush=True)
        print(tag, sum(o["type"] == "MESH" for o in facts["objects"]), "meshes",
              len(facts["components"]), "components", len(facts["contacts"]), "contacts", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # report, never hide; nothing written
        fail(1, f"{type(exc).__name__}: {exc}")
