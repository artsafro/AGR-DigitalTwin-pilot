"""New-case: isolated Blender native seam weld, draft UV, material binding and readback."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

import bpy
import bmesh
import numpy as np
from mathutils.kdtree import KDTree

WELD_M = 1e-6  # measured seam-recovery distance in the five #2253 Forma imports
SMOOTH_DEG = 40.0


def done(status, operation):
    if status != {'FINISHED'}:
        raise ValueError(f'{operation} did not finish: {status}')


def select(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def mesh_objects():
    objects = list(bpy.context.scene.objects)
    if not objects or any(o.type != 'MESH' or o.parent or o.modifiers or o.animation_data for o in objects):
        raise ValueError('expected flat static mesh objects only')
    return objects


def weld_and_smooth(obj):
    mesh = obj.data
    if not mesh.polygons or mesh.validate(verbose=False):
        raise ValueError(f'{obj.name}: invalid or empty mesh')
    if any(not math.isfinite(x) for v in mesh.vertices for x in v.co):
        raise ValueError(f'{obj.name}: nonfinite position')
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        before = len(bm.verts)
        bm.verts.index_update()
        face_count = len(bm.faces)
        # Operate only within one mesh on open split-seam vertices. Never weld
        # different parts or unrelated closed components near each other.
        boundary = [v for v in bm.verts if v.is_boundary]
        mapping = bmesh.ops.find_doubles(bm, verts=boundary, dist=WELD_M)['targetmap'] if boundary else {}
        canonical = [mapping.get(v, v) for v in bm.verts]
        displacement = max(((v.co - w.co).length for v, w in mapping.items()), default=0.0)
        if displacement >= WELD_M:
            raise ValueError(f'{obj.name}: weld displacement at or above limit: {displacement}')
        sharp = set()
        for edge in mesh.edges:
            if edge.use_edge_sharp:
                sharp.add(frozenset(canonical[i] for i in edge.vertices))
        # GLB can encode a hard edge as split vertices with distinct corner
        # normals but no Blender sharp flag. Record that before collapsing it.
        normals = defaultdict(list)
        if mesh.has_custom_normals:
            for polygon in mesh.polygons:
                loops = list(polygon.loop_indices)
                for a, b in zip(loops, loops[1:] + loops[:1], strict=True):
                    ia, ib = [canonical[mesh.loops[i].vertex_index] for i in (a, b)]
                    key = frozenset((ia, ib))
                    sample = {ia: mesh.corner_normals[a].vector, ib: mesh.corner_normals[b].vector}
                    if any(any(sample[v].dot(row[v]) < 0.99999 for v in key) for row in normals[key]):
                        sharp.add(key)
                    normals[key].append(sample)
        if mapping:
            bmesh.ops.weld_verts(bm, targetmap=mapping)
        bm.normal_update()
        if (len(bm.faces) != face_count or any(len(f.verts) != 3 or f.calc_area() <= 0 for f in bm.faces)
                or any(not e.is_manifold or not e.is_contiguous for e in bm.edges)
                or any(not v.is_manifold for v in bm.verts)):
            raise ValueError(f'{obj.name}: weld did not preserve all faces in closed, oriented mesh parts')
        for face in bm.faces:
            face.smooth = True
        for edge in bm.edges:
            edge.smooth = (frozenset(edge.verts) not in sharp
                           and edge.calc_face_angle() < math.radians(SMOOTH_DEG))
        removed = before - len(bm.verts)
        sharp_count = sum(not e.smooth for e in bm.edges)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    if mesh.has_custom_normals:
        select(obj)
        done(bpy.ops.mesh.customdata_custom_splitnormals_clear(), 'clear stale custom normals')
    return {'before': before, 'after': before - removed, 'removed_vertices': removed,
            'max_displacement_m': displacement, 'sharp_edges': sharp_count}


def unwrap(obj):
    select(obj)
    for layer in list(obj.data.uv_layers):
        obj.data.uv_layers.remove(layer)
    obj.data.uv_layers.new(name='UVMap')
    done(bpy.ops.object.mode_set(mode='EDIT'), 'edit mode')
    done(bpy.ops.mesh.select_all(action='SELECT'), 'select UV faces')
    done(bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02), 'draft smart UV')
    done(bpy.ops.object.mode_set(mode='OBJECT'), 'object mode')


def _bind_materials(objects, mapping):
    source = {m.name: m for o in objects for m in o.data.materials if m is not None}
    if set(source) != set(mapping):
        raise ValueError(f'GLB importer material keys differ: {sorted(set(source) ^ set(mapping))}')
    for key, material in source.items():
        material.name = 'Forma_source_' + key
    final = {}
    for key, target in sorted(mapping.items()):
        if target not in final:
            final[target] = source[key].copy()
            final[target].name = target
            if final[target].name != target:
                raise ValueError(f'material ID name collision: {target}')
    for obj in objects:
        mesh = obj.data
        indices = {m: i for i, m in enumerate(source.values())}
        targets = [final[mapping[key]] for key in source]
        assigned = []
        for face in mesh.polygons:
            try:
                assigned.append(targets[indices[mesh.materials[face.material_index]]])
            except (IndexError, KeyError) as exc:
                raise ValueError(f'{obj.name}: unmapped material slot {face.material_index}') from exc
        slots = sorted(set(assigned), key=lambda m: m.name)
        mesh.materials.clear()
        for mat in slots:
            mesh.materials.append(mat)
        for face, mat in zip(mesh.polygons, assigned, strict=True):
            face.material_index = slots.index(mat)


def inventory(objects):
    points, materials, parts = [], Counter(), {}
    for obj in objects:
        mesh = obj.data
        if len(mesh.uv_layers) != 1 or not mesh.polygons or not all(len(p.vertices) == 3 for p in mesh.polygons):
            raise ValueError(f'{obj.name}: missing draft UV or nontriangle mesh')
        world = [tuple(obj.matrix_world @ v.co) for v in mesh.vertices]
        points.extend(world)
        uv = mesh.uv_layers[0].uv
        faces = Counter()
        for face in mesh.polygons:
            if not 0 <= face.material_index < len(mesh.materials) or mesh.materials[face.material_index] is None:
                raise ValueError(f'{obj.name}: unmapped FBX polygon material {face.material_index}')
            m = mesh.materials[face.material_index].name
            faces[m] += 1
            a, b, c = [uv[i].vector for i in face.loop_indices]
            if (not all(math.isfinite(x) for p in (a, b, c) for x in p) or abs((b-a).cross(c-a)) <= 1e-12
                    or min((*a, *b, *c)) < -1e-6 or max((*a, *b, *c)) > 1+1e-6):
                raise ValueError(f'{obj.name}: degenerate or invalid UV triangle {face.index}')
        materials.update(faces)
        parts[obj.name] = dict(faces)
    if not points or not all(math.isfinite(x) for v in points for x in v):
        raise ValueError('empty or nonfinite readback')
    bounds = [f(axis) for f in (min, max) for axis in zip(*points, strict=True)]
    return {'triangles': sum(materials.values()), 'bounds_m': bounds, 'face_materials': dict(materials),
            'parts': parts, 'uv_layers': 1}


def snapshot(obj, original=None):
    """Bind positions, winding, corner UVs, per-face IDs and sharp edges by mesh vertex identity."""
    mesh = obj.data
    points = [obj.matrix_world @ v.co for v in mesh.vertices]
    if original is None:
        indices = list(range(len(points)))
    else:
        expected = original[0]
        kd = KDTree(len(expected))
        for i, point in enumerate(expected):
            kd.insert(point, i)
        kd.balance()
        indices = []
        for point in points:
            _, i, error = kd.find(point)
            if error >= 3e-6:
                raise ValueError(f'{obj.name}: moved vertex in fresh FBX readback ({error} m)')
            indices.append(i)
        if len(indices) != len(expected) or len(set(indices)) != len(expected):
            raise ValueError(f'{obj.name}: FBX vertex correspondence is not one-to-one')
    uv = mesh.uv_layers[0].uv
    faces = {}
    for face in mesh.polygons:
        verts = tuple(indices[i] for i in face.vertices)
        shift = verts.index(min(verts))
        key = verts[shift:] + verts[:shift]
        if key in faces:
            raise ValueError(f'{obj.name}: duplicate oriented face {key}')
        corners = list(face.loop_indices)
        faces[key] = (mesh.materials[face.material_index].name,
                      tuple(float(c) for loop in corners[shift:] + corners[:shift] for c in uv[loop].vector))
    sharp = {frozenset(indices[i] for i in e.vertices) for e in mesh.edges if e.use_edge_sharp}
    if original is not None:
        _, former, previous_sharp = original
        if faces.keys() != former.keys() or sharp != previous_sharp:
            raise ValueError(f'{obj.name}: FBX changed oriented faces or sharp-edge inventory')
        for key, (material, values) in faces.items():
            old_mat, old_uv = former[key]
            if material != old_mat or any(abs(a-b) >= 2e-6 for a, b in zip(values, old_uv, strict=True)):
                raise ValueError(f'{obj.name}: FBX changed material ID or UV on face {key}')
    return points, faces, sharp


def main():
    if not bpy.app.background:
        raise RuntimeError('headless Blender is required')
    glb, cfg, fbx, report, geometry = map(Path, sys.argv[sys.argv.index('--') + 1:])
    if len({p.resolve() for p in (glb, cfg, fbx, report, geometry)}) != 5 or any(
            p.exists() or p.is_symlink() for p in (fbx, report, geometry)):
        raise ValueError('native inputs and fresh outputs must be distinct')
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
    from dt_ai.parts.gate1_host import require_host_write

    require_host_write(glb, cfg, outputs=(fbx, report, geometry))
    settings = json.loads(cfg.read_text(encoding='utf-8'))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.scene.unit_settings.scale_length = 1.0
    done(bpy.ops.import_scene.gltf(filepath=str(glb), merge_vertices=False, import_shading='NORMALS'), 'import GLB')
    objects = mesh_objects()
    if len({o.data for o in objects}) != len(objects):
        raise ValueError('shared mesh data is unsupported')
    for obj in objects:
        select(obj)
        done(bpy.ops.object.transform_apply(location=True, rotation=True, scale=True), 'apply metric transforms')
    seams = {o.name: weld_and_smooth(o) for o in objects}
    for obj in objects:
        unwrap(obj)
    _bind_materials(objects, settings['materials'])
    before = inventory(objects)
    if before['triangles'] != settings['triangles']:
        raise ValueError(f'GLB triangle conservation mismatch: {before["triangles"]} vs {settings["triangles"]}')
    pre_export = {o.name: snapshot(o) for o in objects}
    done(bpy.ops.export_scene.fbx(filepath=str(fbx), object_types={'MESH'}, mesh_smooth_type='EDGE',
                                 bake_anim=False, apply_unit_scale=True, axis_forward='-Z', axis_up='Y'),
         'write draft FBX')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    done(bpy.ops.import_scene.fbx(filepath=str(fbx), use_custom_normals=True), 'fresh FBX import')
    readback = sorted(mesh_objects(), key=lambda o: o.name)
    after = inventory(readback)
    if (any(before[k] != after[k] for k in ('triangles', 'parts', 'face_materials', 'uv_layers'))
            or any(not math.isclose(a, b, abs_tol=2e-6, rel_tol=1e-6)
                   for a, b in zip(before['bounds_m'], after['bounds_m'], strict=True))):
        raise ValueError(f'FBX changed part/material/UV inventory or bounds: {before!r} != {after!r}')
    points, faces, ranges = [], [], {}
    for obj in readback:
        snapshot(obj, pre_export[obj.name])
        offset = len(points)
        points.extend(tuple(obj.matrix_world @ v.co) for v in obj.data.vertices)
        faces.extend(tuple(offset + i for i in p.vertices) for p in obj.data.polygons)
        ranges[obj.name] = [offset, len(points)]
    with geometry.open('xb') as stream:
        np.savez_compressed(stream, vertices=np.asarray(points, dtype=np.float64), faces=np.asarray(faces, dtype=np.int32))
    result = {'schema': 'forma-maf-readback/1', 'status': 'pass', 'manual_fixes': 0, 'blender': bpy.app.version_string,
              'readback': after, 'drop_list': [], 'smoothing_deg': SMOOTH_DEG, 'face_binding_preserved': True,
              'uv_method': 'draft-smart-project/no-atlas', 'readback_vertex_ranges': ranges,
              'weld': {'tolerance_m': WELD_M, 'removed_vertices': sum(s['removed_vertices'] for s in seams.values()),
                       'parts': seams}}
    with report.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2, allow_nan=False)


if __name__ == '__main__':
    main()
