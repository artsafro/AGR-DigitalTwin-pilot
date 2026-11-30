"""Fresh scoped native GroundEl import; not a full validator invocation."""

import hashlib
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / 'src'))
from run import dump, flat_down, signatures  # noqa: E402
from twinqa.geometry.maf_surface import surface_facts  # noqa: E402
from twinqa.maf_checks import maf_findings  # noqa: E402



def main(src, out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=str(src), use_image_search=False)
    only, = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.endswith('_GroundEl')]
    mesh = only.data
    coords = [list(only.matrix_world @ v.co) for v in mesh.vertices]
    polygons = [list(p.vertices) for p in mesh.polygons]
    xform = only.matrix_world.to_3x3().inverted_safe().transposed()
    world_normals = [list((xform @ n.vector).normalized()) for n in mesh.corner_normals]
    normals = [world_normals[p.loop_start:p.loop_start + p.loop_total] for p in mesh.polygons]
    facts = surface_facts(coords, polygons, normals)
    candidate = flat_down(coords, polygons)
    native = {k: facts[k] for k in ('components', 'undetermined_components', 'flipped_faces', 'inconsistent_edges')}
    for k in ('components', 'undetermined_components'):
        if native[k] != candidate[k]:
            raise RuntimeError(f'{src.name}: component parity mismatch: {k}')
    findings = maf_findings([{'name': only.name, 'maf_surface': facts}], 'ground', src.name)
    points, faces = signatures({'vertices': coords, 'polygons': polygons})
    (out / 'faces.bin').write_bytes(b''.join(d + bytes([s]) for d, s in sorted(faces)))
    dump(out / 'finding.json', {
        'candidate': candidate, 'native': native, 'groundel': only.name, 'n_vertices': len(points),
        'position_sha256': hashlib.sha256(b''.join(sorted(points))).hexdigest(),
        'indexed_position_sha256': hashlib.sha256(b''.join(points)).hexdigest(),
        'maf_findings': {f.name: f.status for f in findings}, 'blender': bpy.app.version_string,
    })


if __name__ == '__main__':
    main(*map(Path, sys.argv[sys.argv.index('--') + 1:]))
