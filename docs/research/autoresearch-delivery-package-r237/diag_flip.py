"""R237 diagnosis: why orient_outward reverses 0 faces while the readback counts 220 flipped (OBSERVE, read-only).

    blender -b --factory-startup BLEND --python diag_flip.py -- FBX REPO_ROOT OUT_JSON
"""
import importlib.util
import json
import sys
from pathlib import Path

import bpy

fbx, root, out = sys.argv[sys.argv.index('--') + 1:]
root = Path(root)


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, root / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ms = load('maf_surface', 'src/twinqa/geometry/maf_surface.py')
mss = load('maf_site_set', 'tools/library/maf_site_set.py')


def facts(ob):
    me = ob.data
    coords = [list(ob.matrix_world @ v.co) for v in me.vertices]
    polys = [list(p.vertices) for p in me.polygons]
    cn = [c.vector[:] for c in me.corner_normals]
    corner = [[cn[i] for i in range(p.loop_start, p.loop_start + p.loop_total)] for p in me.polygons]
    f = ms.surface_facts(coords, polys, corner)
    welded = ms._weld_ids(coords, 1e-5)
    wpolys = [[welded[j] for j in p] for p in polys]
    return {'verts': len(coords), 'polys': len(polys), 'flipped_faces': f['flipped_faces'],
            'undetermined': f['undetermined_components'], 'components': f['components'],
            'orient_outward_raw_ids': len(mss.orient_outward(coords, polys)),
            'orient_outward_grid_welded_ids': len(mss.orient_outward(coords, wpolys)),
            'bbox_min': [min(c[i] for c in coords) for i in range(3)]}


res = {'blend': facts(bpy.data.objects['SM_MoskovskySosh1200_GroundEl'])}
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=fbx, bake_space_transform=True, use_image_search=False)
res['fbx_readback_import'] = facts(bpy.data.objects['SM_MoskovskySosh1200_GroundEl'])
Path(out).write_text(json.dumps(res, indent=1), encoding='utf-8')
print(json.dumps(res))
