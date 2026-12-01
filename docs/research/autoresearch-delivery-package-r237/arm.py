"""R237 Blender arm builder (OBSERVE). Opens the archived assembled.blend READ-ONLY (never saved), optionally
applies the shared MAF cleanup of tools/blender/maf_site_set_build.py to GroundEl, exports with the archived
assembly's FBX arguments and writes facts.json.

    blender -b --factory-startup BLEND --python arm.py -- ARM OUT_DIR REPO_ROOT

ARM: P (null round trip), C (cleanup), K (cleanup + every 997th GroundEl face reversed).
The two cleanup functions are taken verbatim from the shared build script by AST (no copy, no edit).
"""
import ast
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector, kdtree

arm, out_dir, root = sys.argv[sys.argv.index('--') + 1:]
out_dir, root = Path(out_dir), Path(root)
out_dir.mkdir(parents=True, exist_ok=True)
A = 'MoskovskySosh1200'
EL = f'SM_{A}_GroundEl'

spec = importlib.util.spec_from_file_location('maf_site_set', root / 'tools/library/maf_site_set.py')
mss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mss)
src = (root / 'tools/blender/maf_site_set_build.py').read_text(encoding='utf-8')
tree = ast.parse(src)
ns = {'mss': mss, 'math': math, 'bpy': bpy}
picked = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('cleanup', 'flatten_soft_violations')]
assert len(picked) == 2
exec(compile(ast.Module(body=picked, type_ignores=[]), 'maf_site_set_build.py', 'exec'), ns)


def mesh_facts(ob):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    return {'verts': len(me.vertices), 'polys': len(me.polygons),
            'tris': sum(len(p.vertices) - 2 for p in me.polygons),
            'smooth_polys': sum(1 for p in me.polygons if p.use_smooth),
            'co_sha256': hashlib.sha256(co.tobytes()).hexdigest()}


meshes = sorted((o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(f'SM_{A}_')),
                key=lambda o: o.name)
assert [o.name for o in meshes] == sorted([f'SM_{A}_Flora', f'SM_{A}_Ground', EL, f'SM_{A}_GroundElGlass'])
facts = {'arm': arm, 'blender': bpy.app.version_string, 'before': {o.name: mesh_facts(o) for o in meshes}}


def render(tag):
    """Workbench proxy of the look: 4 oblique ortho cameras over the scene bbox."""
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.show_backface_culling = True
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    centre, diag = (lo + hi) / 2, (hi - lo).length
    cam_data = bpy.data.cameras.get('R237') or bpy.data.cameras.new('R237')
    cam_data.type, cam_data.ortho_scale, cam_data.clip_end = 'ORTHO', diag * 0.6, diag * 4
    cam = bpy.data.objects.get('R237') or bpy.data.objects.new('R237', cam_data)
    if cam.name not in scene.collection.objects:
        scene.collection.objects.link(cam)
    scene.camera = cam
    files = []
    for i, (dx, dy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        d = Vector((dx, dy, 0.8)).normalized()
        cam.location = centre + d * diag
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        path = out_dir / f'look_{tag}_{i}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        files.append(path)
    return files


def pixels(path):
    img = bpy.data.images.load(str(path))
    a = np.array(img.pixels[:], dtype=np.float32).reshape(img.size[1], img.size[0], 4)[..., :3]
    bpy.data.images.remove(img)
    return a


if arm in ('C', 'K'):
    el = bpy.data.objects[EL]
    before_look = render('P') if arm == 'C' else None
    co0 = [el.matrix_world @ v.co for v in el.data.vertices]
    flipped = ns['cleanup'](el)
    flat = ns['flatten_soft_violations'](el, 40)
    kd = kdtree.KDTree(len(el.data.vertices))
    for i, v in enumerate(el.data.vertices):
        kd.insert(el.matrix_world @ v.co, i)
    kd.balance()
    facts['cleanup'] = {'faces_reversed_outward': flipped, 'faces_flat_shaded': flat,
                        'max_vertex_move_m': max(kd.find(p)[2] for p in co0)}
    if arm == 'K':
        bm = bmesh.new()
        bm.from_mesh(el.data)
        bm.faces.ensure_lookup_table()
        bad = [bm.faces[i] for i in range(0, len(bm.faces), 997)]
        bmesh.ops.reverse_faces(bm, faces=bad)
        bm.to_mesh(el.data)
        bm.free()
        facts['injected_reversed_faces'] = len(bad)
    if arm == 'C':
        after_look = render('C')
        diffs = []
        for p, c in zip(before_look, after_look):
            a, b = pixels(p), pixels(c)
            diffs.append(float((np.abs(a - b).max(axis=2) > 8 / 255).mean() * 100))
        facts['look_diff_pct'] = diffs

facts['after'] = {o.name: mesh_facts(o) for o in meshes}
bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
fbx = out_dir / f'0000_{A}_Ground.fbx'
# Archived assemble_site_npm.py export arguments, unchanged.
bpy.ops.export_scene.fbx(filepath=str(fbx), use_selection=True, object_types={'MESH'}, apply_unit_scale=True,
                         apply_scale_options='FBX_SCALE_UNITS', global_scale=1.0, bake_anim=False,
                         use_triangles=True, path_mode='COPY', embed_textures=True,
                         axis_forward='Y', axis_up='Z', use_custom_props=False)
facts['fbx_sha256'] = hashlib.sha256(fbx.read_bytes()).hexdigest()
(out_dir / 'facts.json').write_text(json.dumps(facts, indent=1), encoding='utf-8')
print('R237_ARM_DONE', arm)
