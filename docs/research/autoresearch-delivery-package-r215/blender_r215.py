"""Autoresearch #215 (OBSERVE): Blender headless worker. Pattern: n/a | new-case: research harness.

derive: import a packaged Ground FBX copy, apply one state to the *_Ground mesh, export with the #207 / KPP1 #1416
        export settings, write a JSON report.
  blender -b --factory-startup -noaudio --python blender_r215.py -- derive <in.fbx> <out.fbx> <state> <report.json>
  state: N (no change) | U (marking polygons -> separate object -> Boolean EXACT UNION into the terrain)
         | C (U + weld / dissolve degenerates at 1e-5 m before triangulation; attempt 3)
         | D (marking polygons deleted)
render: import an FBX, render fixed cameras (Workbench, MATERIAL colour), measure surface distances vs a reference FBX.
  blender ... -- render <in.fbx> <out_dir> <cams.json|-> <ref.fbx|->
inventory: material slots + polygon counts of every *_Ground mesh.
  blender ... -- inventory <in.fbx> <report.json>
"""
import hashlib
import json
import os
import sys

import bmesh
import bpy

MARKING_SUFFIX = "_Ground_10"  # #213: pinned assembly config slot 10 Marking_White -> M_<Site>_Ground_10


def meshes():
    return sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name)


def ground_obj():
    g = [o for o in meshes() if o.name.endswith("_Ground")]
    if len(g) != 1:
        raise RuntimeError(f"expected one *_Ground mesh, got {[o.name for o in g]}")
    return g[0]


def mat_name(o, p):
    if p.material_index < len(o.material_slots) and o.material_slots[p.material_index].material:
        return o.material_slots[p.material_index].material.name
    return None


def geom_hash(o):
    h = hashlib.sha256()
    for v in o.data.vertices:
        h.update(("%.6f %.6f %.6f;" % tuple(o.matrix_world @ v.co)).encode())
    for p in o.data.polygons:
        h.update((",".join(map(str, p.vertices)) + ";").encode())
    return h.hexdigest()


def components(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    seen, n = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        n += 1
        st = [v]
        seen.add(v.index)
        while st:
            x = st.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    st.append(y)
    bm.free()
    return n


def is_marking(name):
    return bool(name) and name.endswith(MARKING_SUFFIX)


def select_marking(o):
    for v in o.data.vertices:
        v.select = False
    for e in o.data.edges:
        e.select = False
    for p in o.data.polygons:
        p.select = is_marking(mat_name(o, p))
        if p.select:
            for i in p.vertices:
                o.data.vertices[i].select = True
    return sum(1 for p in o.data.polygons if p.select)


def activate(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def derive(src, out, state, report):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    g = ground_obj()
    rep = {"state": state, "blender": bpy.app.version_string, "ground": g.name,
           "in": {"verts": len(g.data.vertices), "faces": len(g.data.polygons), "components": components(g),
                  "geom": geom_hash(g), "slots": [s.material.name if s.material else None for s in g.material_slots]},
           "others_in": {o.name: geom_hash(o) for o in meshes() if o is not g}}
    state_c = state == "C"  # attempt 3: U + weld/dissolve degenerates at 1e-5 m
    if state in ("U", "D", "C"):
        activate(g)
        rep["marking_polygons"] = select_marking(g)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_mode(type="FACE")
        if state == "D":
            bpy.ops.mesh.delete(type="FACE")
            bpy.ops.object.mode_set(mode="OBJECT")
        else:
            bpy.ops.mesh.separate(type="SELECTED")
            bpy.ops.object.mode_set(mode="OBJECT")
            mark = [o for o in bpy.context.selected_objects if o is not g][0]
            rep["marking_object"] = {"verts": len(mark.data.vertices), "faces": len(mark.data.polygons),
                                     "components": components(mark)}
            activate(g)
            mod = g.modifiers.new("R215Union", "BOOLEAN")
            mod.operation = "UNION"
            mod.solver = "EXACT"
            mod.operand_type = "OBJECT"
            mod.object = mark
            mod.use_self = False
            mod.use_hole_tolerant = True
            if hasattr(mod, "material_mode"):
                mod.material_mode = "TRANSFER"
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(mark, do_unlink=True)
            # attempt 2 (contract amendment): the union leaves quads/n-gons (O SM_Ground is 100 % triangles);
            # triangulate them in place, no vertex added or moved
            bm = bmesh.new()
            bm.from_mesh(g.data)
            if state_c:
                # attempt 3: weld + dissolve degenerates at the readback weld grid (1e-5 m), before triangulation
                rd = bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
                rep["welded_verts"] = len(rd.get("targetmap", {})) if isinstance(rd, dict) else None
                bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges)
            faces = [f for f in bm.faces if len(f.verts) > 3]
            rep["triangulated_faces"] = len(faces)
            bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY", ngon_method="BEAUTY")
            bm.to_mesh(g.data)
            bm.free()
            g.data.update()
    rep["out"] = {"verts": len(g.data.vertices), "faces": len(g.data.polygons), "components": components(g),
                  "geom": geom_hash(g), "slots": [s.material.name if s.material else None for s in g.material_slots],
                  "marking_faces": sum(1 for p in g.data.polygons if is_marking(mat_name(g, p)))}
    rep["others_unchanged"] = all(geom_hash(o) == rep["others_in"].get(o.name) for o in meshes() if o is not g)
    bpy.ops.export_scene.fbx(filepath=out, use_selection=False, object_types={"MESH"},
                             axis_forward="Y", axis_up="Z", apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_UNITS", global_scale=1.0, bake_space_transform=False,
                             use_mesh_modifiers=False, mesh_smooth_type="EDGE", use_triangles=False,
                             use_custom_props=False, add_leaf_bones=False, bake_anim=False,
                             path_mode="COPY", embed_textures=True)
    with open(report, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print("R215-DERIVE-OK", state)


def inventory(src, report):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    out = {}
    for o in meshes():
        if o.name.endswith("_Ground"):
            c = {}
            for p in o.data.polygons:
                k = mat_name(o, p)
                c[k] = c.get(k, 0) + 1
            out[o.name] = {"faces": len(o.data.polygons), "materials": c,
                           "marking_faces": sum(v for k, v in c.items() if is_marking(k))}
    with open(report, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print("R215-INVENTORY-OK")


def world_tris(o):
    import numpy as np
    me = o.data
    me.calc_loop_triangles()
    v = np.array([tuple(o.matrix_world @ x.co) for x in me.vertices], dtype=np.float64)
    return v, [tuple(t.vertices) for t in me.loop_triangles], [t.polygon_index for t in me.loop_triangles]


def surface_stats(o, ref):
    """Nearest-surface distances both ways between Ground meshes; upward XY-projected area per material."""
    import numpy as np
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    v, tris, _ = world_tris(o)
    rv, rtris, rpoly = world_tris(ref)
    tree = BVHTree.FromPolygons([Vector(p) for p in v], tris, epsilon=0.0)
    rtree = BVHTree.FromPolygons([Vector(p) for p in rv], rtris, epsilon=0.0)
    d_out = max(rtree.find_nearest(Vector(p))[3] for p in v)
    top = set()
    for p in ref.data.polygons:
        if is_marking(mat_name(ref, p)) and p.normal.z > 0.5:
            top.update(p.vertices)
    d_top = max((tree.find_nearest(Vector(rv[i]))[3] for i in top), default=None)

    def up_area(obj, vv):
        area = {}
        for p in obj.data.polygons:
            pts = vv[list(p.vertices)]
            a = 0.5 * float(np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1]))
            if a > 0:
                k = mat_name(obj, p)
                k = k.split(".")[0] if k else k  # second import suffixes material names (.001)
                area[k] = area.get(k, 0.0) + a
        return {k: round(x, 4) for k, x in sorted(area.items(), key=lambda t: str(t[0]))}
    return {"max_out_vertex_to_ref_surface_m": d_out, "max_ref_marking_top_vertex_to_out_surface_m": d_top,
            "ref_marking_top_vertices": len(top), "up_area_out": up_area(o, v), "up_area_ref": up_area(ref, rv)}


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


def render(src, out_dir, cams_path, ref_fbx):
    from mathutils import Vector
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rep = {}
    if ref_fbx != "-":
        bpy.ops.import_scene.fbx(filepath=ref_fbx)
        ref = ground_obj()
        ref.name = "R215REF"
        bpy.ops.import_scene.fbx(filepath=src)
        g = ground_obj()
        rep["surface"] = surface_stats(g, ref)
        bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=src)
    os.makedirs(out_dir, exist_ok=True)
    objs = meshes()
    g = ground_obj()
    if cams_path == "-":
        cams = cams_for([g])
        with open(os.path.join(out_dir, "cams.json"), "w", encoding="utf-8") as f:
            json.dump(cams, f)
    else:
        with open(cams_path, encoding="utf-8") as f:
            cams = json.load(f)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    if os.environ.get("R215_FLAT_MATCOLOR") == "1":
        # post-hoc calibration view: flat light, one distinct colour per material name (marking slot = white)
        sc.display.shading.light = "FLAT"
        for m in bpy.data.materials:
            base = m.name.split(".")[0]
            if is_marking(base):
                m.diffuse_color = (1.0, 1.0, 1.0, 1.0)
            else:
                h = hashlib.sha256(base.encode()).digest()
                m.diffuse_color = (h[0] / 400, h[1] / 400, h[2] / 400, 1.0)
    sc.render.resolution_x, sc.render.resolution_y = 1200, 900
    sc.render.image_settings.file_format = "PNG"
    cam = bpy.data.objects.new("Cam215", bpy.data.cameras.new("Cam215"))
    sc.collection.objects.link(cam)
    cam.data.lens = 35
    cam.data.clip_start = 0.05
    cam.data.clip_end = 100000
    sc.camera = cam
    for subset, keep in (("ground", {g.name}), ("all", {o.name for o in objs})):
        for o in objs:
            o.hide_render = o.name not in keep
        for cull in (True, False):
            sc.display.shading.show_backface_culling = cull
            for name, (loc, tgt) in cams.items():
                cam.location = loc
                cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
                sc.render.filepath = os.path.join(out_dir, f"{subset}_{'cull' if cull else 'two'}_{name}.png")
                bpy.ops.render.render(write_still=True)
    rep["meshes"] = [o.name for o in objs]
    with open(os.path.join(out_dir, "render.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print("R215-RENDER-OK")


def main():
    a = sys.argv[sys.argv.index("--") + 1:]
    if a[0] == "derive":
        derive(a[1], a[2], a[3], a[4])
    elif a[0] == "render":
        render(a[1], a[2], a[3], a[4])
    elif a[0] == "inventory":
        inventory(a[1], a[2])
    else:
        raise SystemExit(f"unknown mode {a[0]}")


main()
