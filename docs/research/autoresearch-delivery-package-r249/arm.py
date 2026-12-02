"""R249 Blender arm builder (OBSERVE). Opens the archived assembled.blend READ-ONLY (never saved), swaps the

Pattern: new-case: docs/research/autoresearch-delivery-package-r249 - R249 OBSERVE harness (one-off research).
packed bytes of named images for candidate PNG files, renders a textured look proxy, exports with the archived
assemble_site_npm.py FBX arguments and writes facts.json.

    blender -b --factory-startup BLEND --python arm.py -- ARM OUT_DIR SWAP_JSON

SWAP_JSON maps image name (as packed in the blend, e.g. T_MoskovskySosh1200_Ground_d_4.png) -> candidate PNG path.
An empty map is the null round trip (arm P). Geometry is never touched; vertex move is 0 m by construction and is
re-measured from the coordinate hashes.
"""
import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

arm, out_dir, swap_json = sys.argv[sys.argv.index('--') + 1:]
out_dir = Path(out_dir)
out_dir.mkdir(parents=True, exist_ok=True)
swap = json.loads(Path(swap_json).read_text(encoding='utf-8'))
A = 'MoskovskySosh1200'


def mesh_facts(ob):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', co)
    return {'verts': len(me.vertices), 'polys': len(me.polygons), 'co_sha256': hashlib.sha256(co.tobytes()).hexdigest()}


def image_facts():
    rows = {}
    for img in bpy.data.images:
        if img.packed_file:
            data = bytes(img.packed_file.data)
        elif img.filepath and Path(bpy.path.abspath(img.filepath)).is_file():
            data = Path(bpy.path.abspath(img.filepath)).read_bytes()
        else:
            continue
        rows[img.name] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                          'packed': bool(img.packed_file)}
    return rows


meshes = sorted((o for o in bpy.data.objects if o.type == 'MESH' and o.name.startswith(f'SM_{A}_')),
                key=lambda o: o.name)
facts = {'arm': arm, 'blender': bpy.app.version_string, 'before': {o.name: mesh_facts(o) for o in meshes},
         'images_before': image_facts(), 'swapped': {}}


def render(tag):
    """Textured workbench proxy of the look: 4 oblique ortho cameras over the scene bbox + 1 top-down close-up."""
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.light = 'FLAT'
    scene.display.shading.color_type = 'TEXTURE'
    scene.display.shading.show_backface_culling = True
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    centre, diag = (lo + hi) / 2, (hi - lo).length
    cam_data = bpy.data.cameras.get('R249') or bpy.data.cameras.new('R249')
    cam_data.type, cam_data.clip_end = 'ORTHO', diag * 4
    cam = bpy.data.objects.get('R249') or bpy.data.objects.new('R249', cam_data)
    if cam.name not in scene.collection.objects:
        scene.collection.objects.link(cam)
    scene.camera = cam
    views = [((1, 1, 0.8), 0.6), ((-1, 1, 0.8), 0.6), ((-1, -1, 0.8), 0.6), ((1, -1, 0.8), 0.6), ((0, 0.001, 1), 0.08)]
    files = []
    for i, (d, scale) in enumerate(views):
        d = Vector(d).normalized()
        cam_data.ortho_scale = diag * scale
        cam.location = centre + d * diag
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        path = out_dir / f'look_{tag}_{i}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        files.append(str(path))
    return files


for name, path in sorted(swap.items()):
    img = bpy.data.images[name]
    assert not img.packed_file and Path(path).name == name, name   # the _tex maps are file references
    old = hashlib.sha256(Path(bpy.path.abspath(img.filepath)).read_bytes()).hexdigest()
    img.filepath = str(path)   # same basename in a per-arm folder: the FBX keeps the delivered texture name
    img.reload()
    facts['swapped'][name] = {'old_sha256': old, 'new_sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest()}

facts['look'] = render(arm)
facts['images_after'] = image_facts()
facts['after'] = {o.name: mesh_facts(o) for o in meshes}
facts['geometry_unchanged'] = facts['after'] == facts['before']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
fbx = out_dir / f'0000_{A}_Ground.fbx'
# Archived assemble_site_npm.py export arguments, unchanged (same as R237 arm.py).
bpy.ops.export_scene.fbx(filepath=str(fbx), use_selection=True, object_types={'MESH'}, apply_unit_scale=True,
                         apply_scale_options='FBX_SCALE_UNITS', global_scale=1.0, bake_anim=False,
                         use_triangles=True, path_mode='COPY', embed_textures=True,
                         axis_forward='Y', axis_up='Z', use_custom_props=False)
facts['fbx_sha256'] = hashlib.sha256(fbx.read_bytes()).hexdigest()
(out_dir / 'facts.json').write_text(json.dumps(facts, indent=1), encoding='utf-8')
print('R249_ARM_DONE', arm)
