"""new-case: Blender "assign smoothing" tool - hard edges + FBX smoothing groups for MAF/NPM meshes (#2252).

The rule lives in src/dt_ai/geometry/smoothing_rule.py (pure Python). This file applies it in Blender:
every face smooth-shaded, custom normals cleared [D259] and the rule's hard edges marked sharp. Inspect
the Blender mesh and save a new .blend [D465]. Optional .fbx output checks group bitmasks diagnostically.

Headless (one Blender process; exit 0 pass, 1 face drop or round-trip/shading mismatch, 2 refused input/paths):
  blender --background --factory-startup --disable-autoexec --python-exit-code 1 \
      --python tools/blender/assign_smoothing.py -- \
      (--input IN.fbx|IN.blend | --fixtures) --output OUT.blend --report REPORT.json \
      [--mode member|rule|angle] [--angle 30] [--param thin_width_m=0.08 ...]
Default mode `member` is fitted on Artem's NPM truth groundel_npm_v002 [D458].
UI: run this file from the Text editor (or install it as an add-on) -> 3D View sidebar "AGR" tab ->
"Assign smoothing" (selected meshes) and "Check FBX round-trip".
"""
from __future__ import annotations

import argparse
from dataclasses import fields
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import bpy  # noqa: E402

from dt_ai.geometry import smoothing_rule as sr  # noqa: E402

bl_info = {"name": "AGR assign smoothing", "blender": (5, 1, 0), "category": "Mesh",
           "description": "Hard edges and FBX smoothing groups by the AGR member rule [D458] (#2252)"}

SPLIT_TOL_DEG = 1.0  # corner normals further apart than this make an edge visibly hard


# ---------------------------------------------------------------- mesh data
def mesh_arrays(me):
    return [tuple(v.co) for v in me.vertices], [tuple(p.vertices) for p in me.polygons]


def blender_edge_faces(me):
    ef = {}
    for p in me.polygons:
        for k in p.edge_keys:
            ef.setdefault(sr.edge_key(*k), []).append(p.index)
    return ef


def effective_hard(me):
    """Raw-topology edges (two faces) whose corner normals split at either end - what a renderer shows."""
    corner = {}
    normals = me.corner_normals
    for p in me.polygons:
        for li in p.loop_indices:
            corner[(p.index, me.loops[li].vertex_index)] = normals[li].vector.copy()
    out = set()
    for e, fs in blender_edge_faces(me).items():
        if len(fs) != 2:
            continue
        for v in e:
            a, b = corner[(fs[0], v)], corner[(fs[1], v)]
            if a.length and b.length and abs(a.angle(b, 0.0)) * 57.29577951308232 > SPLIT_TOL_DEG:
                out.add(e)
                break
    return out


def classify_mesh(me, mode, params, angle, *, fbx_groups=False):
    verts, faces = mesh_arrays(me)
    wv, wf, remap = sr.weld(verts, faces, params.weld)
    # Weld preserves face order, so these indices still identify the original Blender polygons.
    collapsed = {i for i, face in enumerate(wf) if len(set(face)) < 3}
    wf = [face for i, face in enumerate(wf) if i not in collapsed]
    if not wf:
        hard_w, info = set(), {"dropped": {}}
    elif mode == "member":
        hard_w, info = sr.classify_member(wv, wf, params)
    elif mode == "rule":
        hard_w, info = sr.classify_rule(wv, wf, params)
    else:
        hard_w, info = sr.classify_angle(wv, wf, angle)
    ef = blender_edge_faces(me)
    raw2 = {e for e, fs in ef.items() if len(fs) == 2}
    joined = {e: sr.edge_key(remap[e[0]], remap[e[1]]) for e in raw2 if collapsed.isdisjoint(ef[e])}
    hard_raw = {e for e, welded_edge in joined.items() if welded_edge in hard_w}
    opened = []
    if fbx_groups:
        raw_manifold = {e: tuple(ef[e]) for e in raw2}
        hard_raw, opened = sr.close_hard_edges(faces, hard_raw, raw_manifold)
    manifold_w, _, _ = sr.topology(wv, wf)
    seams = set(manifold_w) - set(joined.values())  # welded-manifold edges the raw mesh keeps split
    return {"hard_w": hard_w, "hard_raw": hard_raw, "raw2": raw2, "seams": seams, "info": info,
            "remap": remap, "opened": opened,
            "dropped": [{"face": i, "reason": "collapsed-by-weld"} for i in sorted(collapsed)]}


def clear_custom_normals(obj):
    me = obj.data
    if getattr(me, "has_custom_normals", False):
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                                       selected_editable_objects=[obj]):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()


def apply_smoothing(obj, mode="member", params=None, angle=30.0, *, fbx_groups=False):
    """Assign the rule to one mesh object (its mesh datablock); returns a per-mesh report row."""
    params = params or (sr.MemberParams() if mode == "member" else sr.RuleParams())
    me = obj.data
    if not me.polygons:
        raise ValueError(f"{obj.name}: mesh has no faces")
    res = classify_mesh(me, mode, params, angle, fbx_groups=fbx_groups)
    clear_custom_normals(obj)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.edges.foreach_set("use_edge_sharp", [sr.edge_key(*e.vertices) in res["hard_raw"] for e in me.edges])
    me.update()
    shown = effective_hard(me)
    row = {"name": obj.name, "mesh": me.name, "faces": len(me.polygons), "edges": len(res["raw2"]),
           "hard": len(res["hard_raw"]), "open_hard_smoothed": len(res["opened"]), "seams_split": len(res["seams"]),
           "shading_mismatch": len(shown ^ res["hard_raw"]), "chains": res["info"].get("chains", []),
           "dropped": res["dropped"], "dropped_edges": len(res["info"]["dropped"])}
    return row, res


# ---------------------------------------------------------------- FBX round-trip
def read_fbx_groups(path):
    """{geometry name: (polygons, smoothing groups)} parsed by Blender's own FBX reader."""
    from io_scene_fbx import parse_fbx

    root, _version = parse_fbx.parse(str(path))
    out = {}
    for top in root.elems:
        if top.id != b"Objects":
            continue
        for g in top.elems:
            if g.id != b"Geometry" or g.props[2] != b"Mesh":
                continue
            name = g.props[1].split(b"\x00\x01")[0].decode("utf-8", "replace")
            pvi = smoothing = mapping = None
            for c in g.elems:
                if c.id == b"PolygonVertexIndex":
                    pvi = list(c.props[0])
                elif c.id == b"LayerElementSmoothing":
                    for s in c.elems:
                        if s.id == b"Smoothing":
                            smoothing = [int(x) for x in s.props[0]]
                        elif s.id == b"MappingInformationType":
                            mapping = s.props[0]
            polys, cur = [], []
            for idx in pvi or []:
                if idx < 0:
                    cur.append(~idx)
                    polys.append(tuple(cur))
                    cur = []
                else:
                    cur.append(idx)
            out[name] = {"polys": polys, "groups": smoothing, "mapping": mapping}
    return out


def roundtrip_check(fbx_path, expected):
    """expected: {mesh name: (polygons, raw hard edge set)}. Every mesh must come back with ByPolygon groups
    whose shared-bit test gives exactly the expected hard edges on the same polygons."""
    got = read_fbx_groups(fbx_path)
    rows = {}
    for name, (polys, hard) in expected.items():
        g = got.get(name)
        if g is None:
            rows[name] = {"equal": False, "error": "geometry missing in FBX"}
            continue
        if g["mapping"] != b"ByPolygon" or g["groups"] is None or len(g["groups"]) != len(g["polys"]):
            rows[name] = {"equal": False, "error": f"no ByPolygon smoothing groups ({g['mapping']!r})"}
            continue
        if [tuple(p) for p in g["polys"]] != [tuple(p) for p in polys]:
            rows[name] = {"equal": False, "error": "polygon list changed in export"}
            continue
        ef = {}
        for fi, p in enumerate(polys):
            for e in sr.face_edges(p):
                ef.setdefault(e, []).append(fi)
        manifold = {e: tuple(fs) for e, fs in ef.items() if len(fs) == 2}
        back = sr.hard_edges_from_groups(g["groups"], manifold)
        rows[name] = {"equal": back == hard, "hard_expected": len(hard), "hard_fbx": len(back),
                      "lost": len(hard - back), "invented": len(back - hard),
                      "groups_used": len({x for x in g["groups"]})}
    return rows


def export_fbx(objs, path):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={"MESH"},
                             mesh_smooth_type="SMOOTH_GROUP", use_mesh_modifiers=False, add_leaf_bones=False,
                             bake_anim=False, axis_forward="-Z", axis_up="Y")


# ---------------------------------------------------------------- headless CLI
def _fixture_objects():
    from dt_ai.geometry.smoothing_fixtures import FIXTURES

    objs = []
    for i, (name, build) in enumerate(FIXTURES.items()):
        verts, faces = build()
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], [list(f) for f in faces])
        me.update()
        ob = bpy.data.objects.new(name, me)
        ob.location.x = 3.0 * i
        bpy.context.scene.collection.objects.link(ob)
        objs.append(ob)
    return objs


def parse_params(pairs, mode="member"):
    cls = sr.MemberParams if mode == "member" else sr.RuleParams
    names = {f.name: f.type for f in fields(cls)}
    kw = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep or key not in names:
            raise ValueError(f"unknown {mode} parameter {key!r}; known: {sorted(names)}")
        kw[key] = int(value) if key == "min_segments" else float(value)
    p = cls(**kw)
    p.validate()
    return p


def preflight(args):
    """Refuse aliasing paths or existing outputs before anything is written (exit 2)."""
    out = Path(args.output).resolve()
    report = Path(args.report).resolve()
    partial = out.with_name(out.stem + ".partial" + out.suffix)
    paths = {"output": out, "report": report, "partial": partial}
    if args.dump:
        paths["dump"] = Path(args.dump).resolve()
        if paths["dump"].exists():
            return f"dump already exists (refusing to overwrite): {paths['dump']}"
    if args.input:
        paths["input"] = Path(args.input).resolve()
        if not paths["input"].is_file():
            return f"input not found: {paths['input']}"
        if paths["input"].suffix.lower() not in (".blend", ".fbx"):
            return f"input must be .blend or .fbx: {paths['input']}"
    seen = {}
    for k, v in paths.items():
        key = os.path.normcase(str(v)).casefold()
        if key in seen:
            return f"{k} and {seen[key]} are the same file: {v}"
        seen[key] = k
    if out.suffix.lower() not in (".blend", ".fbx"):
        return f"output must be .blend or .fbx: {out}"
    for k in ("output", "partial", "report"):
        if paths[k].exists():
            return f"{k} already exists (refusing to overwrite): {paths[k]}"
    return None


def save_native_copy(out):
    """Stage beside the destination for relative paths; publish without replacing a file."""
    with tempfile.NamedTemporaryFile(dir=out.parent, suffix=".blend", delete=False) as stage:
        staged = Path(stage.name)
    try:
        bpy.context.preferences.filepaths.save_version = 0
        result = bpy.ops.wm.save_as_mainfile(filepath=str(staged), copy=True, relative_remap=True)
        if result != {"FINISHED"} or not staged.stat().st_size:
            raise RuntimeError(f"Blender did not save a native copy: {result}")
        os.link(staged, out)
    finally:
        staged.unlink(missing_ok=True)


def main(argv):
    ap = argparse.ArgumentParser(prog="assign_smoothing")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--input")
    src.add_argument("--fixtures", action="store_true")
    ap.add_argument("--output", required=True)
    ap.add_argument("--report", required=True)
    ap.add_argument("--mode", choices=("member", "rule", "angle"), default="member")
    ap.add_argument("--angle", type=float, default=30.0)
    ap.add_argument("--param", action="append")
    ap.add_argument("--dump", help="optional JSONL: world-space verts, polygons and hard edges per object")
    args = ap.parse_args(argv)
    err = preflight(args)
    if err:
        print("assign_smoothing: " + err, file=sys.stderr)
        return 2
    params = parse_params(args.param, args.mode)
    if args.mode == "angle":
        sr.classify_angle([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)], args.angle)  # validates the angle
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args.fixtures:
        objs = _fixture_objects()
    elif args.input.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=args.input)
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    else:
        bpy.ops.import_scene.fbx(filepath=args.input)
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not objs:
        print("assign_smoothing: no mesh objects in input", file=sys.stderr)
        return 2
    out = Path(args.output).resolve()
    fbx_groups = out.suffix.lower() == ".fbx"
    rows, expected, done = [], {}, {}
    for o in objs:
        if o.data.name in done:  # instances share one mesh: classified once
            rows.append(dict(done[o.data.name], name=o.name, instance_of=o.data.name))
            continue
        row, res = apply_smoothing(o, args.mode, params, args.angle, fbx_groups=fbx_groups)
        if args.fixtures and o.name.startswith("fx_arch"):
            from dt_ai.geometry.smoothing_fixtures import arch

            inside = arch(int(o.name[len("fx_arch"):]))[2]
            remap = res["remap"]
            row["hard_inside_curve"] = len({sr.edge_key(remap[a], remap[b]) for a, b in res["hard_raw"]} & inside)
        rows.append(row)
        done[o.data.name] = row
        expected[o.data.name] = ([tuple(p.vertices) for p in o.data.polygons], res["hard_raw"])
    rt = {}
    if fbx_groups:
        partial = out.with_name(out.stem + ".partial" + out.suffix)
        with partial.open("xb"):
            pass
        try:
            export_fbx(objs, partial)
            rt = roundtrip_check(partial, expected)
            os.link(partial, out)
        finally:
            partial.unlink(missing_ok=True)
    else:
        save_native_copy(out)
    for r in rows:
        r["roundtrip"] = (rt.get(r.get("instance_of", r["mesh"]), {"equal": False, "error": "not checked"})
                          if fbx_groups else {"status": "not_requested"})
    ok = all(not r["dropped"] and r["shading_mismatch"] == 0
             and (not fbx_groups or r["roundtrip"]["equal"]) for r in rows)
    if args.dump:
        with open(args.dump, "x", encoding="utf-8") as fh:
            for o in objs:
                mw = o.matrix_world
                fh.write(json.dumps({"name": o.name, "verts": [list(mw @ v.co) for v in o.data.vertices],
                                     "faces": [list(p.vertices) for p in o.data.polygons],
                                     "hard": sorted(expected[o.data.name][1])}) + "\n")
    report = {"status": "pass" if ok else "fail", "mode": args.mode, "angle": args.angle,
              "params": sr.asdict(params), "blender": bpy.app.version_string, "input": args.input,
              "output": str(out), "objects": rows}
    with Path(args.report).open("x", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
    print(f"assign_smoothing: {report['status']} - {len(rows)} objects -> {out}")
    return 0 if ok else 1


# ---------------------------------------------------------------- UI (button)
class AGR_OT_assign_smoothing(bpy.types.Operator):
    bl_idname = "agr.assign_smoothing"
    bl_label = "Assign smoothing"
    bl_description = "Assign Blender sharp edges by the AGR member rule [D465]; clears imported custom normals"
    bl_options = {"REGISTER", "UNDO"}

    mode: bpy.props.EnumProperty(items=[("member", "Member rule (Artem v002 truth)", ""),
                                        ("rule", "Crease-chain rule", ""), ("angle", "By angle", "")],
                                 default="member")
    angle: bpy.props.FloatProperty(name="Angle", default=30.0, min=0.1, max=179.9)
    smooth_below_deg: bpy.props.FloatProperty(name="Always smooth below", default=20.0, min=0.1, max=179.9)
    hard_above_deg: bpy.props.FloatProperty(name="Always hard above", default=50.0, min=0.1, max=179.9)
    width_ratio: bpy.props.FloatProperty(name="Segment width ratio", default=2.0, min=1.0, max=10.0)
    min_segments: bpy.props.IntProperty(name="Min curve segments", default=2, min=1, max=64)

    def execute(self, context):
        params = sr.MemberParams() if self.mode == "member" else sr.RuleParams(
            smooth_below_deg=self.smooth_below_deg, hard_above_deg=self.hard_above_deg,
            width_ratio=self.width_ratio, min_segments=self.min_segments)
        meshes = {}
        for o in context.selected_objects:
            if o.type == "MESH" and o.data.name not in meshes:
                meshes[o.data.name] = apply_smoothing(o, self.mode, params, self.angle)[0]
        bad = [r["name"] for r in meshes.values() if r["shading_mismatch"]]
        dropped = sum(len(r["dropped"]) for r in meshes.values())
        self.report({"WARNING" if bad or dropped else "INFO"},
                    f"{len(meshes)} meshes, {sum(r['hard'] for r in meshes.values())} hard edges"
                    + (f"; {dropped} faces collapsed by analysis weld" if dropped else "")
                    + (f"; shading mismatch on {bad}" if bad else ""))
        return {"FINISHED"}


class AGR_OT_smoothing_roundtrip(bpy.types.Operator):
    bl_idname = "agr.smoothing_roundtrip"
    bl_label = "Check FBX round-trip"
    bl_description = "Export the selected meshes to a temporary FBX and compare its smoothing groups with the sharp edges"

    def execute(self, context):
        objs = [o for o in context.selected_objects if o.type == "MESH"]
        if not objs:
            self.report({"ERROR"}, "select mesh objects")
            return {"CANCELLED"}
        expected = {}
        for o in objs:
            me = o.data
            sharp = {sr.edge_key(*e.vertices) for e in me.edges if e.use_edge_sharp}
            flat = {p.index for p in me.polygons if not p.use_smooth}
            ef = blender_edge_faces(me)
            hard = {e for e, fs in ef.items() if len(fs) == 2 and (e in sharp or flat & set(fs))}
            expected[me.name] = ([tuple(p.vertices) for p in me.polygons], hard)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "roundtrip.fbx"
            export_fbx(objs, path)
            rows = roundtrip_check(path, expected)
        bad = [n for n, r in rows.items() if not r["equal"]]
        self.report({"ERROR" if bad else "INFO"}, f"round-trip {'FAIL ' + str(bad) if bad else 'equal'}")
        return {"FINISHED"}


class AGR_PT_smoothing(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "AGR"
    bl_label = "Smoothing groups"

    def draw(self, context):
        self.layout.operator(AGR_OT_assign_smoothing.bl_idname)
        self.layout.operator(AGR_OT_smoothing_roundtrip.bl_idname)


CLASSES = (AGR_OT_assign_smoothing, AGR_OT_smoothing_roundtrip, AGR_PT_smoothing)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    if "--" in sys.argv:
        sys.exit(main(sys.argv[sys.argv.index("--") + 1:]))
    register()
