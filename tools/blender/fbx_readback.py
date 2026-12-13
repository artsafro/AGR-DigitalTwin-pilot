# Ported from AGR max/AGR_Workbench/check_fbx.py (sha256 e8c032b17279) and
# tools/profile_snapshot_common.py (sha256 cbb176e2b241) object/image facts on 2026-10-06; changes: one standalone
# script, no RunRecord/config files, adds triangles, polygon degrees, UV channels, UDIM tiles,
# mirrored UV triangles, transforms, face geometry, embedded image facts, UCX world-space hulls, regulatory topology counts and GroundEl maf_surface
# (corner normals for smoothing and flipped faces) for the V002-V013 scene stages.
# material image maps by BSDF socket (2026-10-16, #191 Flora maps, V005).
"""Structural FBX readback in an isolated factory Blender process.

    blender --background --factory-startup --python-exit-code 1 \
        --python tools/blender/fbx_readback.py -- <model.fbx> <report.json>

Readback facts only; it does not judge the delivery (twinqa.scene does). The report path
must be new and cannot alias the input. Exit 2 when the file imports but holds no non-empty mesh.

Development only: append --dev-topology-cache <private folder> to a structural
readback to reuse topology counts. Never consume this cache for delivery.
Append --observe-uv-input with an FBX or a saved .blend to export base-mesh loop
triangles in world metres for vpm_uv_policy.py instead of the structural report.
"""
import hashlib
import importlib.util
import json
import math
import os
import sys
import tempfile
from array import array
from itertools import chain
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_TOPOLOGY = None
_UCX = None


# Private development readback only. Keep the cache out of the regulatory counter.
_FIELDS = frozenset(
    [
        "duplicate_vertices",
        "duplicate_edges",
        "duplicate_polygons",
        "self_intersections",
        "isolated_vertices",
        "isolated_edges",
        "isolated_polygons",
        "zero_length_edges",
        "duplicates_and_self_intersections",
        "pieces",
        "intra_piece_self_intersections",
        "inter_piece_self_intersections",
        "inter_piece_piece_pairs",
        "duplicates_and_intra_piece_self_intersections",
    ]
)


def cache_namespace(paths, blender, numpy, tolerance, indexed):
    """Bind the key to all code, runtime and mode inputs to the narrow phase."""
    versions = (
        blender,
        numpy,
        sys.version,
        sys.platform,
        sys.byteorder,
        tolerance,
        indexed,
    )
    h = hashlib.sha256(json.dumps(versions, allow_nan=False).encode())
    for path in paths:
        h.update(hashlib.sha256(Path(path).read_bytes()).digest())
    return h.digest()


def mesh_key(seed, vertices, polygons, edges):
    """Ordered binary coordinates and connectivity, including loose edges and face boundaries."""
    h = hashlib.sha256(seed)
    for kind, rows in (("d", vertices), ("q", polygons), ("q", edges)):
        h.update(len(rows).to_bytes(8, "little"))
        h.update(array("q", map(len, rows)))
        h.update(array(kind, chain.from_iterable(rows)))
    return h.hexdigest()


def _valid(counts, tolerance):
    return (
        isinstance(counts, dict)
        and counts.keys() == _FIELDS | {"tol_m"}
        and counts["tol_m"] == tolerance
        and all(type(counts[k]) is int and counts[k] >= 0 for k in _FIELDS)
    )


def _payload(key, counts):
    return json.dumps([key, counts], sort_keys=True, allow_nan=False).encode()


def cached_counts(folder, key, tolerance, compute):
    """Return counts and hit flag. A missing or damaged entry always takes the fresh path."""
    path = folder / (key + ".json")
    try:
        with path.open("rb") as stream:
            raw = stream.read(8193)
        if len(raw) <= 8192:
            digest, data = raw.split(b"\n", 1)
            if hashlib.sha256(data).hexdigest().encode() == digest:
                stored, counts = json.loads(data)
                if stored == key and _valid(counts, tolerance):
                    return counts, True
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    counts = compute()
    if _valid(counts, tolerance):
        data = _payload(key, counts)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
                temp = Path(stream.name)
                try:
                    stream.write(
                        hashlib.sha256(data).hexdigest().encode() + b"\n" + data
                    )
                    stream.close()
                    os.replace(temp, path)
                finally:
                    temp.unlink(missing_ok=True)
        except OSError:
            pass
    return counts, False


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _topology_module():
    """Load the regulatory counter by path. Blender runs this file as a script, not a package."""
    global _TOPOLOGY
    if _TOPOLOGY is None:
        _TOPOLOGY = _load_module("regulatory_topology", "src/twinqa/geometry/topology.py")
    return _TOPOLOGY


def _ucx_module():
    global _UCX
    if _UCX is None:
        _UCX = _load_module("ucx_audit", "src/twinqa/geometry/ucx_audit.py")
    return _UCX


def _loop_normals(mesh):
    """Per-loop normals: corner_normals on Blender 4.1+, split normals on older builds."""
    count = len(mesh.loops)
    try:
        corners = mesh.corner_normals
        if len(corners) != count:
            raise RuntimeError("corner_normals length")
        return [corners[i].vector.copy() for i in range(count)]
    except (AttributeError, RuntimeError, TypeError):
        mesh.calc_normals_split()
        return [mesh.loops[i].normal.copy() for i in range(count)]


def udim(u, v):
    """UDIM tile of a UV point via udimtile_core (#1337, #1376); None outside u in [0, 10), v >= 0 or not finite."""
    try:
        return _udimtile.udim_tile(u, v)
    except _udimtile.UdimDomainError:
        return None


def mesh_facts(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    world = [obj.matrix_world @ v.co for v in mesh.vertices]
    if any(not math.isfinite(c) for p in world for c in p):
        raise ValueError("non-finite vertex coordinates: " + obj.name)
    degrees = {}
    for poly in mesh.polygons:
        degrees[len(poly.vertices)] = degrees.get(len(poly.vertices), 0) + 1
    facts = {
        "name": obj.name,
        "vertices": len(mesh.vertices),
        "polygons": len(mesh.polygons),
        "triangles": len(mesh.loop_triangles),
        "polygon_degrees": {str(k): v for k, v in sorted(degrees.items())},
        "bounds_m": [[min(p[i] for p in world) for i in range(3)],
                     [max(p[i] for p in world) for i in range(3)]] if world else None,
        "local_bounds_xy": [[fn(p[i] for p in obj.bound_box) for i in (0, 1)]
                            for fn in (min, max)] if world else None,
        "location": list(obj.location),
        "rotation_euler_deg": [math.degrees(a) for a in obj.rotation_euler],
        "scale": list(obj.scale),
        "world_scale": list(obj.matrix_world.to_scale()),
        "parent": obj.parent.name if obj.parent else None,
        "uv_channels": len(mesh.uv_layers),
        # SINTEZ 4.1.1 / lp_color_attributes: every color attribute layer, plus the legacy vertex_colors count
        "color_attributes": [{"name": a.name, "domain": a.domain, "data_type": a.data_type}
                             for a in getattr(mesh, "color_attributes", [])],
        "legacy_vertex_colors": len(getattr(mesh, "vertex_colors", [])),
        "materials": [s.material.name if s.material else None for s in obj.material_slots],
        "udim_tiles": [],
        "mirrored_uv_triangles": 0,
        # Keep native coordinate precision: SINTEZ compares UV and 3D thinness on each face.
        "face_geometry": {"vertices": [list(point) for point in world],
                          "polygons": [list(poly.vertices) for poly in mesh.polygons],
                          # material name of each polygon's slot (same order as polygons); None = no material
                          "polygon_material": [obj.material_slots[poly.material_index].material.name
                                               if poly.material_index < len(obj.material_slots)
                                               and obj.material_slots[poly.material_index].material else None
                                               for poly in mesh.polygons]},
    }
    uv = mesh.uv_layers.active
    if uv:
        # Per-vertex UV stays one pair per vertex (first loop) for mirrored-island / UDIM
        # consumers. polygon_uv is one [u, v] per corner, same order as polygons, so a seam
        # that reuses a vertex keeps every loop. A non-finite loop UV aborts readback.
        per_vertex: list[list[float] | None] = [None] * len(mesh.vertices)
        polygon_uv = []
        for poly in mesh.polygons:
            corners = []
            for loop_index in range(poly.loop_start, poly.loop_start + poly.loop_total):
                vert_index = int(mesh.loops[loop_index].vertex_index)
                pair = uv.data[loop_index].uv
                u, v = float(pair.x), float(pair.y)
                if not math.isfinite(u) or not math.isfinite(v):
                    raise ValueError(f"non-finite UV coordinates: {obj.name} vertex {vert_index}")
                # Python floats round-trip Blender's float32 values through JSON without
                # the decimal rounding that can turn collapsed UVs into non-zero areas.
                corner = [u, v]
                corners.append(corner)
                if per_vertex[vert_index] is None:
                    per_vertex[vert_index] = corner
            polygon_uv.append(corners)
        facts["face_geometry"]["uv"] = per_vertex
        facts["face_geometry"]["polygon_uv"] = polygon_uv
        if args[2:] == ["--local-uv"] and not obj.name.upper().startswith("UCX_"):
            # Float32 world transforms can collapse a sliver that is valid in mesh space.
            facts["face_geometry"]["local_vertices"] = [list(v.co) for v in mesh.vertices]
        tiles, mirrored = set(), 0
        for tri in mesh.loop_triangles:
            a, b, c = (uv.data[i].uv for i in tri.loops)
            area = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y)
            mirrored += area < 0  # negative winding in UV = mirrored island (reg p.31)
            tiles.add(udim((a.x + b.x + c.x) / 3, (a.y + b.y + c.y) / 3))
        facts["udim_tiles"] = sorted(t for t in tiles if t is not None)
        facts["uv_outside_udim_grid"] = None in tiles
        facts["mirrored_uv_triangles"] = mirrored
    try:
        from mathutils.bvhtree import BVHTree

        coords = [[float(p.x), float(p.y), float(p.z)] for p in world]
        polys = [list(p.vertices) for p in mesh.polygons]
        edge_ix = [tuple(int(i) for i in e.vertices) for e in mesh.edges]

        def compute():
            tree = BVHTree.FromPolygons(world, polys, epsilon=0.0)
            overlaps = tree.overlap(tree) or []
            pairs = [(int(a), int(b)) for a, b in overlaps if a != b]
            return _topology_module().count_defects(
                coords, polys, edge_ix, candidate_pairs=pairs, batch_triangles=args[2:] == ["--local-uv"])

        if cache_dir is None:
            facts["topology"] = compute()
        else:
            key = mesh_key(cache_seed, coords, polys, edge_ix)
            facts["topology"], hit = cached_counts(cache_dir, key, topology.TOL_M, compute)
            print("AGR_DEV_TOPOLOGY", "hit" if hit else "miss", obj.name)
    except Exception as exc:  # record, never hide, never crash the readback
        facts["topology"] = {"error": f"{type(exc).__name__}: {exc}"}
    if obj.name.endswith("_GroundEl"):
        try:
            xform = obj.matrix_world.to_3x3().inverted_safe().transposed()
            loops = _loop_normals(mesh)
            world_loops = []
            for normal in loops:
                transformed = xform @ normal
                length = transformed.length
                if length:
                    transformed /= length
                world_loops.append([transformed.x, transformed.y, transformed.z])
            coords = [[c for c in p] for p in world]
            polys = [list(p.vertices) for p in mesh.polygons]
            corner_normals = [world_loops[p.loop_start:p.loop_start + p.loop_total] for p in mesh.polygons]
            facts["maf_surface"] = surface_facts(coords, polys, corner_normals)
        except Exception as exc:
            facts["maf_surface"] = {"error": f"{type(exc).__name__}: {exc}"}
    if obj.name.upper().startswith("UCX_"):
        facts["hull"] = {"verts": [[float(p[i]) for i in range(3)] for p in world],
                         "tris": [[int(i) for i in tri.vertices] for tri in mesh.loop_triangles]}
        facts["body_count"] = _ucx_module().body_count(facts["hull"])
    return facts


def image_facts():
    sys.path.insert(0, str(ROOT / "src"))
    from twinqa.png import png_facts

    images = []
    for image in bpy.data.images:
        if image.type != "IMAGE":
            continue
        packed = bytes(image.packed_file.data) if image.packed_file else None
        png = None
        if packed and len(image.packed_files) == 1:
            try:
                facts = png_facts(image.name, packed)
                if facts.complete:
                    png = {"has_alpha": facts.has_alpha, "color_type": facts.color_type, "bit_depth": facts.bit_depth}
            except ValueError:
                pass  # unsupported/truncated data is not evidence of missing alpha
        images.append({"name": image.name, "size": list(image.size), "packed": packed is not None,
                       "packed_bytes": len(packed) if packed else 0,
                       "packed_sha256": hashlib.sha256(packed).hexdigest() if packed else None,
                       "packed_png": png, "filepath": image.filepath})
    return images


def material_facts():
    """Per material: image maps as the BSDF input socket they reach (e.g. Base Color, Alpha, Normal)."""
    materials = []
    for mat in bpy.data.materials:
        maps = []
        tree = mat.node_tree if mat.use_nodes else None
        for node in (tree.nodes if tree else []):
            if node.type != "TEX_IMAGE" or node.image is None:
                continue
            todo, seen = [(link, link.from_socket.name) for out in node.outputs for link in out.links], set()
            while todo:
                link, output = todo.pop()
                if link.as_pointer() in seen:
                    continue
                seen.add(link.as_pointer())
                if link.to_node.type.startswith("BSDF_"):
                    maps.append({"image": node.image.name, "output": output, "socket": link.to_socket.name})
                else:
                    todo.extend((nxt, output) for out in link.to_node.outputs for nxt in out.links)
        unique = {(m["socket"], m["image"], m["output"]): m for m in maps}
        materials.append({"name": mat.name, "maps": [unique[k] for k in sorted(unique)]})
    return materials


def light_import_compat():
    """Blender 5.1.2's FBX importer sets `lamp.cycles.cast_shadow`, which Cycles no longer has, so any FBX with a
    light fails to import (team audit T04; lab job 20261105-015046-6f7cf91b). Give the Cycles light settings that
    property back (a no-op flag) before importing; returns what was done."""
    probe = bpy.data.lights.new("__twinqa_probe", "POINT")
    try:
        cyc = getattr(probe, "cycles", None)
        if cyc is None or hasattr(cyc, "cast_shadow"):
            return None
        type(cyc).cast_shadow = bpy.props.BoolProperty(default=True)
        return "Cycles light settings: cast_shadow added for the FBX importer"
    finally:
        bpy.data.lights.remove(probe)


LIGHT_TYPES = ("LIGHT", "EMPTY")
IDENTITY_ANGLE_DEG, IDENTITY_SCALE = 1e-3, 1e-4  # same tolerances as twinqa.scene V004


def _identity(rotation_deg, scale):
    return all(abs(a) <= IDENTITY_ANGLE_DEG for a in rotation_deg) and all(abs(s - 1) <= IDENTITY_SCALE for s in scale)


def baked_transforms(meshes, path):
    """V004 needs the transform the FILE carries, but the importer folds its axis/unit correction into object
    transforms (bake off) or into the mesh data (bake on); measured on Max and Blender FBX (lab job
    20261105-015151-c6e23463, team audit T04). When a mesh is not identity in the default import, import again with
    bake_space_transform=True and record that transform too: identity in either mode = transforms applied."""
    if all(_identity(m["rotation_euler_deg"], m["scale"]) for m in meshes):
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    light_import_compat()
    bpy.ops.import_scene.fbx(filepath=str(path), bake_space_transform=True, use_image_search=False)
    baked = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
    for m in meshes:
        o = baked.get(m["name"])
        if o is not None:
            m["baked_rotation_euler_deg"] = [math.degrees(a) for a in o.rotation_euler]
            m["baked_scale"] = list(o.scale)


def structural_readback(report):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    report["compat"] = light_import_compat()
    bpy.ops.import_scene.fbx(filepath=str(source), use_image_search=False)
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH":
            report["meshes"].append(mesh_facts(obj))
        else:
            report["other_objects"].append({"name": obj.name, "type": obj.type})
    report["images"] = image_facts()
    report["materials"] = material_facts()
    if args[2:] == ["--observe-passages"]:
        try:
            passages = _load_module("ucx_passages", "tools/blender/ucx_passages.py")
            report["passages"] = passages.observe([o for o in bpy.context.scene.objects if o.type == "MESH"],
                                                  audit=_ucx_module())
        except Exception as exc:
            report["passages"] = {"status": "not_measured", "reason": f"{type(exc).__name__}: {exc}"}
    baked_transforms(report["meshes"], source)
    lights_only = (not report["meshes"] and bool(report["other_objects"])
                   and all(o["type"] in LIGHT_TYPES for o in report["other_objects"]))
    report["readback_ok"] = lights_only or (bool(report["meshes"]) and all(m["polygons"] > 0 for m in report["meshes"]))
    if not report["readback_ok"]:
        report["error"] = "no non-empty meshes"


def uv_input_readback(report):
    report.update(schema="uv-shell-input-v1", scope="base-mesh UV loop triangles; not a delivery verdict")
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if source.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    elif source.suffix.lower() == ".fbx":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        light_import_compat()
        bpy.ops.import_scene.fbx(filepath=str(source), use_image_search=False)
    else:
        raise ValueError("UV input needs a saved .blend or .fbx model")
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    unit_scale = scene.unit_settings.scale_length
    if not math.isfinite(unit_scale) or unit_scale <= 0:
        raise ValueError("invalid scene metre scale")
    report["metres_per_scene_unit"] = unit_scale
    for obj in scene.objects:
        if obj.type != "MESH":
            report["other_objects"].append({"name": obj.name, "type": obj.type})
            continue
        mesh = obj.data
        item = {"name": obj.name, "polygons": len(mesh.polygons)}
        report["meshes"].append(item)
        if obj.name.upper().startswith("UCX_"):
            continue
        if not mesh.polygons:
            raise ValueError(f"{obj.name}: empty mesh")
        mesh.calc_loop_triangles()
        uv = mesh.uv_layers.active
        materials = [slot.material.name if slot.material else None for slot in obj.material_slots]
        per_face = [materials[p.material_index] if p.material_index < len(materials) else None
                    for p in mesh.polygons]
        matrix = [tuple(row) for row in obj.matrix_world]
        # Python double precision after the native read, including object scale and units.
        item["vertices"] = [[unit_scale * math.fsum([row[3], *(row[i] * vert.co[i] for i in range(3))])
                             for row in matrix[:3]] for vert in mesh.vertices]
        item["polygon_degrees"] = [p.loop_total for p in mesh.polygons]
        item["triangles"] = [[tri.polygon_index, per_face[tri.polygon_index], list(tri.vertices),
                              [list(uv.data[i].uv) for i in tri.loops] if uv else None]
                             for tri in mesh.loop_triangles]
    with source.open("rb") as stream:
        if digest != hashlib.file_digest(stream, "sha256").hexdigest():
            raise ValueError("source changed during Blender readback")
    report["source_sha256"] = digest
    if not any("triangles" in item for item in report["meshes"]):
        raise ValueError("no non-empty render mesh")
    report["readback_ok"] = True


if __name__ == "__main__":
    import bpy

    surface_facts = _load_module("maf_surface", "src/twinqa/geometry/maf_surface.py").surface_facts

    args = sys.argv[sys.argv.index("--") + 1:]
    cache_dir = None
    if len(args) >= 4 and args[-2] == "--dev-topology-cache":
        cache_dir = Path(args[-1]).resolve()
        args = args[:-2]
    if len(args) < 2 or args[2:] not in ([], ["--observe-passages"], ["--observe-uv-input"], ["--local-uv"]):
        raise SystemExit("usage: ... -- <model.fbx|blend> <report.json> [--observe-passages|--observe-uv-input|--local-uv] [--dev-topology-cache DIR]")
    source, out = Path(args[0]).resolve(), Path(args[1])
    if cache_dir is not None:
        if args[2:] not in ([], ["--local-uv"]) or cache_dir in (source, out.resolve()):
            raise ValueError("development cache requires a separate folder and structural readback")
        import numpy as np

        topology = _topology_module()
        cache_seed = cache_namespace(
            [__file__, topology.__file__],
            (bpy.app.version_string, str(bpy.app.build_hash)), np.__version__, topology.TOL_M,
            args[2:] == ["--local-uv"])
    uv_input = args[2:] == ["--observe-uv-input"]
    if out.resolve() == source or out.exists() or out.is_symlink():
        raise FileExistsError(f"readback report path must be new and distinct from the input: {out}")
    _ownspec = importlib.util.spec_from_file_location("udimtile_core_readback",
                                                      ROOT / "adapters/max/agr_tools/udimtile_core.py")
    _udimtile = importlib.util.module_from_spec(_ownspec)
    _ownspec.loader.exec_module(_udimtile)
    report = {"source": str(source), "readback_ok": False, "blender": bpy.app.version_string,
              "scope": "structural readback only; not a delivery verdict", "meshes": [], "other_objects": []}

    try:
        (uv_input_readback if uv_input else structural_readback)(report)
    except Exception as exc:  # report, never hide
        report["error"] = f"{type(exc).__name__}: {exc}"
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, ensure_ascii=False)
    # Refuse a report or input hardlink created after the preflight as well.
    with out.open("x", encoding="utf-8") as report_file:
        report_file.write(payload)
    print("TWINQA_READBACK", report["readback_ok"])
    if not report["readback_ok"]:
        sys.exit(2)
