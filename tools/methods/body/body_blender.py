"""Blender (bpy) side of the building-body variants (#727): write a kernel mesh as FBX, or build the body with
Geometry Nodes from the shared level contours and write it as FBX.

Pattern: new-case: Blender writer + Geometry Nodes extrude/union for the building-body methods class.

    blender --background --factory-startup --python-exit-code 1 --python body_blender.py -- \\
        <mode: export-mesh | gn-union> <input .json> <out .fbx> <object name>

export-mesh: <input> = {"vertices": [[x,y,z]...], "triangles": [[a,b,c]...]} (our kernel's prisms).
gn-union:    <input> = contours.json (tools/methods/body/contours.py); every band polygon becomes a cap face
             at z0 (mathutils polyfill, holes kept), a Geometry Nodes tree extrudes each cap by its band
             height, joins the flipped caps as bottoms, and unions all prisms (Mesh Boolean, Exact,
             self intersection), the modifier is applied; then every opening of the input's opening schedule
             (openings.py: axis-aligned cutter boxes) is cut with a Boolean modifier (Difference, Exact), one
             cutter at a time, and an opening that removes no volume (misses the body) is an error naming it;
             the result is triangulated.
height_domain (gn_union / _gn_tree, default "face"): "face" extrudes by the FACE attribute band_h
             (the previous tree; default until a TOW02 export/readback passes). "point" writes band_h
             also as the POINT attribute band_h_pt, extrudes with offset 0, then Set Position on Top by
             (0, 0, band_h_pt). Unknown height_domain raises ValueError naming it. z0 snap is not applied
             here: contours.contours(..., z0_snap="on") / snap_band_z0 does that before this writer.
Writes <out>.variant.json {ok, wall_time_s (build + export, after the inputs are read), triangles, blender,
openings: [{id, removed_m3}] (gn-union)}.
Refuses (exit 4, nothing written, not even the report) when <out> or its report is or aliases <input> or each
other (safe_write.guard_cli).
"""
import json
import sys
import time
import traceback
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import openings as body_openings  # noqa: E402
from safe_write import Refused, guard_cli  # noqa: E402

CUT_MIN_M3 = 1e-9


def _clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _material(obj, name):
    mat = bpy.data.materials.new(name)
    obj.data.materials.append(mat)


def _export(obj, out: Path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=str(out), use_selection=True, object_types={"MESH"},
                             apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS", mesh_smooth_type="FACE",
                             use_mesh_modifiers=True, add_leaf_bones=False, bake_anim=False)


def export_mesh(data: dict, out: Path, name: str) -> int:
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in data["vertices"]], [], [tuple(t) for t in data["triangles"]])
    me.validate()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    _material(obj, f"M_{name}_1")
    _export(obj, out)
    return len(me.polygons)


_HEIGHT_DOMAINS = ("face", "point")
_TAPS = ("extrude", "weld", "boolean", "merge")


def _check_height_domain(height_domain: str) -> str:
    """``height_domain`` is ``"face"`` (default, previous tree) or ``"point"`` (band_h_pt + Set Position)."""
    if height_domain not in _HEIGHT_DOMAINS:
        raise ValueError(f"unknown height_domain {height_domain!r}; known: face, point")
    return height_domain


def _gn_tree(height_domain: str = "face", tap: str = "merge"):
    """Extrude each cap by its band height and exact-union the prisms.

    height_domain ``"face"`` (default) feeds Extrude Mesh the FACE attribute ``band_h``.
    That is the previous tree and stays the default until a TOW02 export/readback passes.
    ``"point"`` extrudes with offset (0, 0, 0) and Offset Scale 0, then
    Set Position(Selection=Top, Offset=(0, 0, band_h_pt)).

    tap ``"merge"`` (default) is the production output. ``"extrude"``, ``"weld"`` and
    ``"boolean"`` stop earlier; ``"extrude"`` is the moved caps (Set Position when
    height_domain is ``"point"``). Unknown height_domain or tap raises ValueError naming it.
    """
    height_domain = _check_height_domain(height_domain)
    if tap not in _TAPS:
        raise ValueError(f"unknown tap {tap!r}; known: extrude, weld, boolean, merge")
    ng = bpy.data.node_groups.new("BodyExtrudeUnion", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = ng.nodes
    gin, gout = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    attr = n.new("GeometryNodeInputNamedAttribute")
    attr.data_type = "FLOAT"
    attr.inputs["Name"].default_value = "band_h_pt" if height_domain == "point" else "band_h"
    comb = n.new("ShaderNodeCombineXYZ")
    ext = n.new("GeometryNodeExtrudeMesh")
    ext.mode = "FACES"
    ext.inputs["Individual"].default_value = False
    boo = n.new("GeometryNodeMeshBoolean")
    boo.operation = "UNION"
    boo.solver = "EXACT"
    if "Self Intersection" in boo.inputs:
        boo.inputs["Self Intersection"].default_value = True
    flip, join = n.new("GeometryNodeFlipFaces"), n.new("GeometryNodeJoinGeometry")
    weld = n.new("GeometryNodeMergeByDistance")
    weld.inputs["Distance"].default_value = 1e-5
    merge = n.new("GeometryNodeMergeByDistance")
    merge.inputs["Distance"].default_value = 0.001
    links = ng.links
    links.new(attr.outputs[0], comb.inputs["Z"])
    links.new(gin.outputs[0], ext.inputs["Mesh"])
    if height_domain == "face":
        links.new(comb.outputs[0], ext.inputs["Offset"])
        moved = ext.outputs["Mesh"]
    else:
        ext.inputs["Offset"].default_value = (0.0, 0.0, 0.0)
        ext.inputs["Offset Scale"].default_value = 0.0
        sp = n.new("GeometryNodeSetPosition")
        links.new(comb.outputs[0], sp.inputs["Offset"])
        links.new(ext.outputs["Top"], sp.inputs["Selection"])
        links.new(ext.outputs["Mesh"], sp.inputs["Geometry"])
        moved = sp.outputs["Geometry"]
    links.new(gin.outputs[0], flip.inputs["Mesh"])  # the bottom cap: Extrude Mesh moves the caps up, open below
    links.new(flip.outputs[0], join.inputs[0])
    links.new(moved, join.inputs[0])
    links.new(join.outputs[0], weld.inputs[0])
    links.new(weld.outputs[0], boo.inputs["Mesh 2"] if "Mesh 2" in boo.inputs else boo.inputs[0])
    links.new(boo.outputs[0], merge.inputs[0])
    source = {"extrude": moved, "weld": weld.outputs[0], "boolean": boo.outputs[0], "merge": merge.outputs[0]}[tap]
    links.new(source, gout.inputs[0])
    return ng


def _copy_band_h_to_points(me) -> None:
    """Copy the FACE attribute ``band_h`` onto POINT ``band_h_pt`` (one height per cap vertex)."""
    import array

    fh = array.array("f", [0.0]) * len(me.polygons)
    me.attributes["band_h"].data.foreach_get("value", fh)
    ph = array.array("f", [float("nan")]) * len(me.vertices)
    seen = [False] * len(me.vertices)
    conflict = False
    for poly in me.polygons:
        height = fh[poly.index]
        for vi in poly.vertices:
            if seen[vi] and ph[vi] != height:
                conflict = True
            seen[vi] = True
            ph[vi] = height
    if conflict or not all(seen):
        raise ValueError("band_h_pt: a cap vertex belongs to two bands or to none")
    me.attributes.new("band_h_pt", "FLOAT", "POINT").data.foreach_set("value", ph)


def _volume(obj) -> float:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    vol = abs(bm.calc_volume(signed=True))
    bm.free()
    return vol


def cut_openings(obj, schedule: list[dict]) -> list[dict]:
    """Subtract every cutter box from obj (Boolean Difference, Exact), one at a time; error on a miss."""
    done = []
    for o in schedule:
        before = _volume(obj)
        cbm = bmesh.new()
        bmesh.ops.create_cube(cbm, size=1.0)
        lo, hi = Vector(o["min"]), Vector(o["max"])
        for v in cbm.verts:  # unit cube -0.5..0.5 -> the opening box
            v.co = Vector(lo[i] + (v.co[i] + 0.5) * (hi[i] - lo[i]) for i in range(3))
        cme = bpy.data.meshes.new(f"cut_{o['id']}")
        cbm.to_mesh(cme)
        cbm.free()
        cutter = bpy.data.objects.new(f"cut_{o['id']}", cme)
        bpy.context.scene.collection.objects.link(cutter)
        mod = obj.modifiers.new(f"open_{o['id']}", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter)
        bpy.data.meshes.remove(cme)
        removed = before - _volume(obj)
        if removed <= CUT_MIN_M3:
            raise RuntimeError(f"opening {o['id']!r} removes no volume (misses the body)")
        done.append({"id": o["id"], "removed_m3": round(removed, 6)})
    return done


def _build_cap(contours: dict, name: str, height_domain: str = "face"):
    """Cap faces at each band z0. Returns ``(mesh, band id per face)``.

    ``height_domain="point"`` also writes POINT ``band_h_pt`` copied from FACE ``band_h``.
    ``"face"`` (default) writes only the face attribute, as before.
    """
    height_domain = _check_height_domain(height_domain)
    bm = bmesh.new()
    heights, ids = [], []
    for bi, band in enumerate(contours["bands"]):
        z0, h = float(band["z0"]), float(band["z1"]) - float(band["z0"])
        for poly in band["polygons"]:
            rings = [[Vector((x, y, z0)) for x, y in ring] for ring in [poly["exterior"], *poly["holes"]]]
            flat = [v for ring in rings for v in ring]
            verts = [bm.verts.new(v) for v in flat]
            for tri in tessellate_polygon(rings):
                bm.faces.new([verts[i] for i in tri])
                heights.append(h)
                ids.append(bi)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # caps of one polygon share their ring vertices
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:  # cap normal up: Extrude Mesh moves the caps to the top (+Z offset), the flipped copy is the bottom
        if f.normal.z < 0:
            f.normal_flip()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if len(me.polygons) != len(heights):
        raise RuntimeError(f"{len(me.polygons)} cap faces for {len(heights)} heights")
    a = me.attributes.new("band_h", "FLOAT", "FACE")
    a.data.foreach_set("value", heights)
    if height_domain == "point":
        _copy_band_h_to_points(me)
    return me, ids


def gn_union(contours: dict, out: Path, name: str, *, height_domain: str = "face") -> tuple[int, list[dict]]:
    """Build the GN union. ``height_domain`` defaults to ``"face"`` (previous tree)."""
    height_domain = _check_height_domain(height_domain)
    schedule = body_openings.schedule(contours)  # validated before any geometry is built
    me, _ids = _build_cap(contours, name, height_domain=height_domain)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    mod = obj.modifiers.new("BodyExtrudeUnion", "NODES")
    mod.node_group = _gn_tree(height_domain=height_domain)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    for key in list(obj.data.attributes.keys()):
        if key in {"band_h", "band_h_pt"}:
            obj.data.attributes.remove(obj.data.attributes[key])
    cut = cut_openings(obj, schedule)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.dissolve_limit(bm, angle_limit=0.0017, verts=bm.verts, edges=bm.edges)  # coplanar boolean seams
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.materials.clear()
    _material(obj, f"M_{name}_1")
    _export(obj, out)
    return len(obj.data.polygons), cut


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    mode, src, out, name = argv[0], Path(argv[1]), Path(argv[2]), argv[3]
    rep = out.with_name(out.name + ".variant.json")
    try:
        guard_cli([src], [out, rep])
    except Refused as exc:
        print(f"BODY_BLENDER refused: {exc}", file=sys.stderr)
        sys.exit(4)
    sys.path.insert(0, str(HERE.parents[2] / "src"))
    from dt_ai.parts.gate1_host import require_host_write

    require_host_write(src, outputs=(out, rep))
    report = {"ok": False, "mode": mode, "blender": bpy.app.version_string}
    try:
        data = json.loads(src.read_text(encoding="utf-8"))
        _clear()
        t0 = time.perf_counter()
        if mode == "export-mesh":
            tris = export_mesh(data, out, name)
        elif mode == "gn-union":
            tris, cut = gn_union(data, out, name)
            report["openings"] = cut
        else:
            raise ValueError(f"unknown mode {mode!r}; known: export-mesh, gn-union")
        report.update(ok=out.is_file(), wall_time_s=round(time.perf_counter() - t0, 3), triangles=tris)
        if mode == "export-mesh" and "kernel_s" in data:
            report["wall_time_s"] = round(report["wall_time_s"] + float(data["kernel_s"]), 3)
            report["kernel_s"] = data["kernel_s"]
    except Exception as exc:  # noqa: BLE001 - reported, the caller appends no row
        report["error"] = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
    rep.write_text(json.dumps(report), encoding="utf-8")
    print("BODY_BLENDER", json.dumps(report))
    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
