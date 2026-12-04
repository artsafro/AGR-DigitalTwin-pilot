"""Native copy, saved-scene QA and lightweight previews for DEC-06 (new-case)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    _step, *_paths = sys.argv[sys.argv.index('--') + 1:]
    if _step == 'apply':
        _source, _body, _packet, _out = map(Path, _paths)
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'src'))
        from dt_ai.parts.gate1_host import require_host_write

        require_host_write(_source, _body, _packet, outputs=(_out, *(_out / name for name in (
            'body.blend', 'overview.png', 'source.png', 'detail.png', 'readback.json'))))

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'blender'))
from stage2_review import workbench


def _open(path):
    if 'FINISHED' not in bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False):
        raise ValueError(f'Cannot read scene {path}')
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    if abs(scene.unit_settings.scale_length - 1.) > 1e-8:
        raise ValueError('DEC-06 needs world units in metres')
    return scene


def _mesh(scene, name):
    obj = scene.objects.get(name)
    if (obj is None or obj.type != 'MESH' or not len(obj.data.polygons) or obj.modifiers
            or obj.constraints or obj.animation_data or obj.data.shape_keys or obj.instance_type != 'NONE'):
        raise ValueError(f'Required static mesh missing or unsupported: {name}')
    return obj


def _world(obj):
    v = np.array([tuple(p.co) for p in obj.data.vertices])
    matrix = np.array(obj.matrix_world)
    return v @ matrix[:3, :3].T + matrix[:3, 3]


def _triangles(obj, coords):
    obj.data.calc_loop_triangles()
    return coords[np.array([tuple(p.vertices) for p in obj.data.loop_triangles])]


def extract(source, packet, destination):
    scene = _open(source)
    names = json.loads(packet.read_bytes())
    meshes = [_mesh(scene, name) for name in names]
    np.savez_compressed(destination, **{f'm{i}': _triangles(o, _world(o)) for i, o in enumerate(meshes)})


def _digest(obj):
    mesh = obj.data
    h = hashlib.sha256()
    for domain, prop, dtype, width in ((mesh.vertices, 'co', 'f4', 3),
                                        (mesh.edges, 'vertices', 'i4', 2),
                                        (mesh.loops, 'vertex_index', 'i4', 1),
                                        (mesh.polygons, 'loop_total', 'i4', 1),
                                        (mesh.polygons, 'material_index', 'i4', 1),
                                        (mesh.polygons, 'use_smooth', '?', 1)):
        data = np.empty(len(domain) * width, dtype=dtype)
        domain.foreach_get(prop, data)
        h.update(data.tobytes())
    for layer in mesh.uv_layers:
        uv = np.empty(2 * len(mesh.loops), dtype='f4')
        layer.uv.foreach_get('vector', uv)
        h.update(layer.name.encode())
        h.update(uv.tobytes())
    h.update(json.dumps([(s.link, s.material.name if s.material else None) for s in obj.material_slots]).encode())
    return h.hexdigest()


def _snapshot(scene):
    return {o.name: [o.type, o.parent.name if o.parent else None,
                     tuple(map(tuple, o.matrix_world)), sorted(c.name for c in o.users_collection),
                     o.hide_viewport, o.hide_render, _digest(o) if o.type == 'MESH' else None]
            for o in scene.objects}


def _bvh(meshes):
    verts, polys = [], []
    for o in meshes:
        offset = len(verts)
        verts.extend(map(tuple, _world(o)))
        polys.extend(tuple(offset + i for i in p.vertices) for p in o.data.polygons)
    return BVHTree.FromPolygons(verts, polys)


def _gaps(obj, xyz, bvh, sections):
    edges = np.array([tuple(e.vertices) for e in obj.data.edges])
    a, b = xyz[edges[:, 0]], xyz[edges[:, 1]]
    if not sections:
        raise ValueError(f'Missing approved sections: {obj.name}')
    for sec in sections:
        z, expected = sec['z_m'], sec['air_gap_mm']
        normal = Vector((*sec['support']['normal_xy'], 0))
        if not .999 <= normal.length <= 1.001 or not np.isfinite(expected) or expected <= .6:
            raise ValueError(f'Invalid detached section: {obj.name}@{z}')
        mask = ((a[:, 2] <= z) & (b[:, 2] > z)) | ((b[:, 2] <= z) & (a[:, 2] > z))
        lo, hi = a[mask], b[mask]
        if not len(lo):
            raise ValueError(f'Readback strip does not cross accepted section: {obj.name}@{z}')
        cut = lo + (hi - lo) * ((z - lo[:, 2]) / (hi[:, 2] - lo[:, 2]))[:, None]
        depths = cut @ np.array(normal)
        # Probe both extremal lateral points of the rear edge and its midpoint.
        rear = cut[np.abs(depths - depths.min()) < 1e-6]
        readings = []
        for sample in [*rear, rear.mean(axis=0)]:
            point = Vector(sample)
            drift = abs(float(sample @ np.array(normal)) - sec['support']['plane_m'] - expected / 1000)
            if drift > .0006:
                raise ValueError(f'Readback strip differs from source section: {obj.name}@{z}')
            hit, face, _, _ = bvh.ray_cast(point + normal * .35, -normal, .35 + expected / 1000 + .001)
            gap = None if hit is None else 1000 * (point - hit).dot(normal)
            if gap is None or normal.dot(face) < .98 or gap <= 0 or abs(gap - expected) > .6:
                raise ValueError(f'Body clearance differs at {obj.name}@{z}: {gap}, expected {expected} mm')
            readings.append(gap)
        yield dict(z_m=z, support_id=sec['support']['id'], source_gap_mm=expected,
                   body_gaps_mm=readings, max_delta_mm=max(abs(g - expected) for g in readings))


def _preview(scene, visible, approved, detail, target, direction, width, path, size):
    workbench(scene, *size, percent=100, cavity=True)
    shading = scene.display.shading
    shading.color_type = 'OBJECT'
    shading.background_type = 'VIEWPORT'
    shading.background_color = (.78, .84, .88)
    scene.render.use_stamp = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.threads_mode = 'FIXED'
    scene.render.threads = 2
    scene.render.film_transparent = False
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.view_settings.use_curve_mapping = False
    scene.view_settings.use_white_balance = False
    for collection in bpy.data.collections:
        collection.hide_render = False
    for obj in scene.objects:
        obj.hide_render = obj.name not in visible
        if not obj.hide_render:
            obj.color = ((1., .28, .035, 1.) if obj.name == detail else
                         (.12, .69, .31, 1.) if obj.name in approved else (.56, .64, .69, 1.))
    cam = bpy.data.objects.new('DEC-06 review camera', bpy.data.cameras.new('DEC-06 review camera'))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.rotation_euler = (-direction).to_track_quat('-Z', 'Y').to_euler()
    cam.location = target + direction.normalized() * (200 + width)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = width
    cam.data.clip_end = 1000 + width
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def apply(source, base, packet, out):
    req = json.loads(packet.read_bytes())
    rows, detail = {r['id']: r for r in req['rows']}, req['detail']
    names, deferred = set(rows), set(req['deferred_ids'])
    scene = _open(source)
    objs = [_mesh(scene, n) for n in sorted(names)]
    world = {o.name: _world(o) for o in objs}
    digests = {o.name: _digest(o) for o in objs}
    points = world[detail]
    target = Vector((points.min(axis=0) + points.max(axis=0)) / 2)
    section = max(rows[detail]['sections'], key=lambda s: s['projection_mm'])
    normal = Vector((*section['support']['normal_xy'], 0))
    lateral = Vector((-normal.y, normal.x, 0))
    close = normal + .32 * lateral + Vector((0, 0, .12))
    width = max(4.25, 2.1 * float(np.ptp(points[:, 2])))
    detail_size = (820, 580)
    transfer = out / 'transfer.blend'
    for obj in objs:
        transform = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = transform
    bpy.context.view_layer.update()
    bpy.data.libraries.write(str(transfer), set(objs), path_remap='ABSOLUTE', compress=True)
    context = set(req['context'])
    _preview(scene, context | names | deferred, names, detail, target, close, width, out / 'source.png', detail_size)
    scene = _open(base)
    before = _snapshot(scene)
    if (names | deferred) & before.keys():
        raise ValueError('Accepted body already contains strip IDs')
    base_meshes = {o.name for o in scene.objects if o.type == 'MESH'}
    if not base_meshes:
        raise ValueError('Accepted body has no mesh')
    group = bpy.data.collections.new('DEC-06 / approved strips')
    scene.collection.children.link(group)
    with bpy.data.libraries.load(str(transfer), link=False) as (available, selected):
        if set(available.objects) != names:
            raise ValueError('Unexpected objects in transfer library')
        selected.objects = sorted(names)
    for obj in selected.objects:
        group.objects.link(obj)
        obj.hide_render = obj.hide_viewport = False
        obj.hide_set(False)
    bpy.context.view_layer.update()
    target_scene = out / 'body.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(target_scene), compress=True, relative_remap=True)
    scene = _open(target_scene)
    after = _snapshot(scene)
    if set(after) != set(before) | names or any(after[n] != value for n, value in before.items()):
        raise ValueError('Saved copy changed accepted objects or added unexpected IDs')
    bvh = _bvh([_mesh(scene, n) for n in sorted(base_meshes)])
    errors, clearances = {}, {}
    for name in sorted(names):
        obj = _mesh(scene, name)
        xyz = _world(obj)
        err = float(np.linalg.norm(xyz - world[name], axis=1).max())
        if not np.isfinite(err) or err > 1e-5 or _digest(obj) != digests[name]:
            raise ValueError(f'Saved mesh, materials, UVs or placement changed for {name}: {err} m')
        errors[name] = err
        clearances[name] = list(_gaps(obj, xyz, bvh, rows[name]['sections']))
    visible = base_meshes | names
    _preview(scene, visible, names, detail, target, close, width, out / 'detail.png', detail_size)
    all_points = np.concatenate([_world(scene.objects[n]) for n in sorted(visible)])
    center = Vector((all_points.min(axis=0) + all_points.max(axis=0)) / 2)
    direction = normal + .75 * lateral + Vector((0, 0, .76))
    rotation = np.array((-direction).to_track_quat('-Z', 'Y').to_matrix())
    projected = (all_points - np.array(center)) @ rotation
    overview = (1140, 640)
    half = max(abs(projected[:, 0]).max(), abs(projected[:, 1]).max() * overview[0] / overview[1])
    _preview(scene, visible, names, detail, center, direction, float(2.15 * half), out / 'overview.png', overview)
    receipt = dict(added_ids=sorted(names), deferred_present=sorted(deferred & after.keys()),
                   base_unchanged=True, base_meshes=sorted(base_meshes), coordinates_error_m=errors,
                   source_mesh_sha256=digests, gaps=clearances, blender=bpy.app.version_string,
                   comparison_camera=dict(target_m=list(target), direction=list(close), width_m=width))
    (out / 'readback.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


if __name__ == '__main__':
    step, *args = sys.argv[sys.argv.index('--') + 1:]
    {'extract': extract, 'apply': apply}[step](*map(Path, args))
