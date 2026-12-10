"""new-case: read-only master geometry dump for the OKS mesh quality score (#1616).

Blender 5.1.2; launched by tools/qa/mesh_quality_score.py (autoexec disabled).
Writes world-space vertices, polygon vertex indices and polygon material names of every
evaluated mesh object BEFORE triangulation. Active triangulation modifiers are refused.
Non-mesh objects are reported in ``dropped`` with their reason; nothing is saved.
Opt-in --rejoin-rectangles reconstructs coplanar rectangle-like triangle pairs within
1 degree for calibration only (#1634); material boundaries stay, UV delimiters do not.
"""
from collections import Counter
import json
import math
import re
import sys
from pathlib import Path

import bpy


_OBJ_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
_OBJ_FIELD_SEPARATOR = re.compile(r'[ \t]+')
# Blender's OBJ parser reads float32 and can substitute zero on overflow.
_OBJ_FLOAT32_MAX = float.fromhex('0x1.fffffep+127')


def dump(rejoin_rectangles=False):
    rows, dropped = [], []
    normalized = []
    dg = bpy.context.evaluated_depsgraph_get()
    for obj in sorted(bpy.context.scene.objects, key=lambda o: o.name):
        if obj.type != 'MESH':
            dropped.append({'name': obj.name, 'type': obj.type, 'reason': 'not a mesh object'})
            continue
        for mod in obj.modifiers:
            if mod.type == 'TRIANGULATE' and mod.show_viewport:
                raise ValueError(f'{obj.name}: active triangulation modifier {mod.name}')
        evaluated = obj.evaluated_get(dg)
        mesh = evaluated.to_mesh()
        try:
            world_mesh = rejoin_rectangles and any(len(p.vertices) == 3 for p in mesh.polygons)
            if world_mesh:
                # Same diagnostic representation as #1618; never edits the source object.
                import bmesh
                bm = bmesh.new()
                try:
                    bm.from_mesh(mesh)
                    bm.transform(obj.matrix_world)
                    before = len(bm.faces)
                    bmesh.ops.join_triangles(
                        bm, faces=bm.faces[:], angle_face_threshold=math.radians(1),
                        angle_shape_threshold=math.radians(1), cmp_seam=False, cmp_sharp=False,
                        cmp_uvs=False, cmp_vcols=False, cmp_materials=True)
                    normalized.append({'name': obj.name, 'faces_before': before,
                                       'faces_after': len(bm.faces)})
                    bm.to_mesh(mesh)
                finally:
                    bm.free()
            mw = obj.matrix_world
            verts = []
            for v in mesh.vertices:
                co = v.co if world_mesh else mw @ v.co
                if not all(math.isfinite(c) for c in co):
                    raise ValueError('non-finite master vertex: ' + obj.name)
                verts.append([round(co.x, 6), round(co.y, 6), round(co.z, 6)])
            slots = [s.material.name if s.material else '' for s in obj.material_slots]
            mats = []
            for p in mesh.polygons:
                mats.append(slots[p.material_index] if p.material_index < len(slots) else '')
            rows.append({'name': obj.name, 'verts': verts,
                         'faces': [list(p.vertices) for p in mesh.polygons], 'materials': mats})
        finally:
            evaluated.to_mesh_clear()
    result = {'objects': rows, 'dropped': dropped, 'blender': bpy.app.version_string}
    if rejoin_rectangles:
        result['normalization'] = {'mode': 'rejoin_rectangles_1deg', 'objects': normalized,
                                   'material_boundaries': 'preserved',
                                   'uv_boundaries': 'ignored for geometry diagnostics only'}
    return result


def obj_face_inventory(path):
    """Validate the supported, self-contained polygon subset before a permissive import."""
    dimensions = {'v': 3, 'vt': 2, 'vn': 3}
    seen = Counter()
    faces = Counter()
    with Path(path).open(encoding='utf-8-sig') as stream:
        for number, line in enumerate(stream, 1):
            # Match OBJ delimiters, not Python's broader Unicode whitespace.
            record = line.rstrip('\n').partition('#')[0].strip(' \t')
            if not record:
                continue
            tag, *fields = _OBJ_FIELD_SEPARATOR.split(record)
            try:
                if record.endswith('\\'):
                    raise ValueError('unsupported line continuation')
                if tag in dimensions:
                    # float() alone accepts Python-only spellings such as 2_000.
                    if len(fields) != dimensions[tag] or not all(
                            _OBJ_NUMBER.fullmatch(x) and abs(float(x)) <= _OBJ_FLOAT32_MAX for x in fields):
                        raise ValueError(f'invalid {tag} coordinates')
                    seen[tag] += 1
                elif tag == 'f':
                    if len(fields) < 3:
                        raise ValueError('face has fewer than three corners')
                    for token in fields:
                        if not re.fullmatch(r'-?[0-9]+(?:(?:/-?[0-9]+)(?:/-?[0-9]+)?|//-?[0-9]+)?', token):
                            raise ValueError(f'invalid face corner {token!r}')
                        for kind, value in zip(('v', 'vt', 'vn'), token.split('/')):
                            if value and not 1 <= abs(int(value)) <= seen[kind]:
                                raise ValueError(f'{kind} index {value} is out of range')
                    faces[len(fields)] += 1
                elif tag not in {'o', 'g', 's', 'usemtl'}:
                    raise ValueError(f'unsupported record {tag!r}')
            except ValueError as exc:
                raise ValueError(f'OBJ line {number}: {exc}') from None
    return faces


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    strict = args[:1] == ['--strict-native']
    if strict:
        args = args[1:]
    src, dest = args[:2]
    if args[2:] not in ([], ['--rejoin-rectangles']) or (strict and args[2:]):
        raise ValueError('unsupported dump arguments: ' + repr(args[2:]))
    low = src.lower()
    expected_faces = None
    if low.endswith('.blend'):
        outcome = bpy.ops.wm.open_mainfile(filepath=src, load_ui=False)
        if strict:
            scale = bpy.context.scene.unit_settings.scale_length
            if scale != 1.0:
                raise ValueError(f'unsupported Blender scale_length={scale:g}; expected 1 metre per unit')
            external = bpy.utils.blend_paths(packed=False)
            if external:
                raise ValueError(f'.blend is not self-contained; unpinned external dependency: {external[0]}')
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if low.endswith('.fbx') and not strict:
            outcome = bpy.ops.import_scene.fbx(filepath=src)
        elif low.endswith('.obj'):
            if strict:
                expected_faces = obj_face_inventory(src)
            outcome = bpy.ops.wm.obj_import(filepath=src, forward_axis='Y', up_axis='Z')
        else:
            raise ValueError('unsupported master format: ' + src)
    if strict and outcome != {'FINISHED'}:
        raise ValueError(f'native mesh read did not finish: {outcome}')
    result = dump(rejoin_rectangles=bool(args[2:]))
    if expected_faces is not None:
        imported_faces = Counter(len(face) for row in result['objects'] for face in row['faces'])
        if imported_faces != expected_faces:
            raise ValueError('OBJ import incomplete: polygon counts by degree do not match the source')
    with open(dest, 'x', encoding='utf-8') as fh:
        json.dump(result, fh, allow_nan=False)


if __name__ == '__main__':
    main()
