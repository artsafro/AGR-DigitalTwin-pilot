"""new-case: native Blender side of `agr vpm-uv` (#2377): scoped VPM projection + scale, save, reopen, readback.

Runs inside Blender: `blender --background --factory-startup --python THIS -- SCENE PLAN OUT_DIR`.
Uses the existing `vpm_uv.project` (world-metre projection, winding follows the face) and
`vpm_uv.period_local` (whole-period shift, 1/S scale) on the planned faces only. No texel cuts, no
UDIM numbering, no materials. Refuses before writing when a planned face shares a seamless UV edge
with a face outside the plan, when a planned mesh is shared by several objects, or on any unmapped
object/face/layer. Always writes OUT_DIR/native.json; on success also OUT_DIR/uv_master.partial.blend
(the orchestrator renames it only after its own checks).
"""
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vpm_uv  # noqa: E402  (existing module; imports bmesh/mathutils)

UV_TOL = 1e-6        # float32 UV storage
SCALE_TOL = 1e-4     # measured (UV area / world area) * S^2 must be 1
MIN_AREA_M2 = 1e-10


def _open(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    return bpy.context.scene


def _uv(layer, loop_index):
    return tuple(layer.uv[loop_index].vector)


def _signature(scene, skip):
    """Hash of every object, transform, mesh, UV layer and material slot; `skip` = {(mesh name, layer)}."""
    records = []
    for o in sorted(scene.objects, key=lambda o: o.name):
        rec = [o.name, o.type, [list(r) for r in o.matrix_world]]
        if o.type == 'MESH':
            m = o.data
            rec += [m.name, [tuple(v.co) for v in m.vertices], [tuple(p.vertices) for p in m.polygons],
                    [p.material_index for p in m.polygons],
                    [s.material.name if s.material else None for s in o.material_slots],
                    [(lay.name, None if (m.name, lay.name) in skip else [tuple(uv.vector) for uv in lay.uv])
                     for lay in m.uv_layers]]
        records.append(rec)
    return hashlib.sha256(json.dumps(records).encode()).hexdigest()


def _layer_snapshot(scene, meshes, layer_name):
    return {name: [_uv(scene.objects[name].data.uv_layers[layer_name], i)
                   for i in range(len(scene.objects[name].data.loops))] for name in meshes}


def _close(a, b):
    return all(abs(x - y) <= UV_TOL for x, y in zip(a, b))


def _edge_uvs(mesh, layer, poly):
    out = {}
    loops = list(poly.loop_indices)
    for k, li in enumerate(loops):
        a = mesh.loops[li].vertex_index
        nli = loops[(k + 1) % len(loops)]
        b = mesh.loops[nli].vertex_index
        out[frozenset((a, b))] = {a: _uv(layer, li), b: _uv(layer, nli)}
    return out


def _crossing(mesh, layer, planned):
    """Edges where a planned and an unplanned face of one mesh are UV-continuous (same island)."""
    by_edge = {}
    for p in mesh.polygons:
        for edge, uvs in _edge_uvs(mesh, layer, p).items():
            by_edge.setdefault(edge, []).append((p.index, uvs))
    hits = []
    for edge, owners in by_edge.items():
        for i, (fa, ua) in enumerate(owners):
            for fb, ub in owners[i + 1:]:
                if (fa in planned) != (fb in planned) and all(_close(ua[v], ub[v]) for v in edge):
                    hits.append(sorted((fa, fb)))
    return sorted(hits)


def _scope_seams(mesh, layer, planned):
    by_edge = {}
    for idx in planned:
        for edge, uvs in _edge_uvs(mesh, layer, mesh.polygons[idx]).items():
            by_edge.setdefault(edge, []).append(uvs)
    shared = [o for o in by_edge.values() if len(o) == 2]
    seams = sum(1 for a, b in shared if not all(_close(a[v], b[v]) for v in a))
    return dict(shared_edges=len(shared), seam_edges=seams)


def _area2d(pts):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2


def main(scene_path, plan_path, out_dir):
    out = Path(out_dir)
    errors: list = []
    native: dict = dict(schema='agr-vpm-uv-native/1', status='fail', errors=errors, blender=bpy.app.version_string)
    try:
        plan = json.loads(Path(plan_path).read_text(encoding='utf-8'))
        layer_name = plan['uv_layer']
        scene = _open(scene_path)
        units = scene.unit_settings
        if units.system != 'METRIC' or units.scale_length != 1.0:
            errors.append(f'scene units {units.system}/{units.scale_length} are not METRIC/1.0')
        faces = plan['faces']
        by_object = {}
        for f in faces:
            by_object.setdefault(f['object'], {})[f['index']] = f
        for name in sorted(by_object):
            o = scene.objects.get(name)
            if o is None or o.type != 'MESH':
                errors.append(f'object {name}: not a mesh object in the scene')
                continue
            if o.data.users > 1:
                errors.append(f'object {name}: mesh {o.data.name} is shared by {o.data.users} users')
            # UVs are written into the base mesh and every check reads base data, so any
            # evaluated geometry (array copies, mirrored halves, shape keys) would carry
            # projections that no ID evidence covers: refuse before anything is written.
            if len(o.modifiers):
                mods = ', '.join(f'{m.name!r} ({m.type})' for m in o.modifiers)
                errors.append(f'object {name}: has modifiers [{mods}]; apply or remove them first')
            keys = o.data.shape_keys
            if keys is not None and len(keys.key_blocks):
                names = [k.name for k in keys.key_blocks]
                errors.append(f'object {name}: has shape keys {names}; apply or remove them first')
            if layer_name not in o.data.uv_layers:
                errors.append(f'object {name}: UV layer {layer_name!r} missing')
            for idx, f in by_object[name].items():
                if idx >= len(o.data.polygons):
                    errors.append(f'face {f["face_id"]}: index {idx} outside {name} '
                                  f'({len(o.data.polygons)} polygons)')
        if errors:
            raise _Stop
        for name in sorted(by_object):
            mesh = scene.objects[name].data
            for a, b in _crossing(mesh, mesh.uv_layers[layer_name], set(by_object[name])):
                errors.append(f'object {name}: UV island crosses the scope at faces {a}/{b}')
        if errors:
            raise _Stop
        skip = {(scene.objects[n].data.name, layer_name) for n in by_object}
        before_sig = _signature(scene, skip)
        before_uv = _layer_snapshot(scene, by_object, layer_name)

        expected, measures = {}, []
        for name in sorted(by_object):
            o = scene.objects[name]
            mesh, layer = o.data, o.data.uv_layers[layer_name]
            mw = o.matrix_world
            nm = mw.to_3x3().inverted_safe().transposed()
            for idx in sorted(by_object[name]):
                f = by_object[name][idx]
                p = mesh.polygons[idx]
                world = [mw @ mesh.vertices[mesh.loops[li].vertex_index].co for li in p.loop_indices]
                normal = nm @ p.normal
                area = sum(((world[0] - world[k]).cross(world[0] - world[k + 1])).length / 2
                           for k in range(1, len(world) - 1))
                if (not all(math.isfinite(c) for v in world for c in v) or area <= MIN_AREA_M2
                        or normal.length == 0):
                    errors.append(f'face {f["face_id"]}: degenerate or non-finite geometry')
                    continue
                normal.normalize()
                S = f['S']
                t = dict(S=S, P=[S, S], shift=[True, True])
                local, shift = vpm_uv.period_local([vpm_uv.project(c, normal) for c in world], t, 0.0)
                for li, uv in zip(p.loop_indices, local):
                    layer.uv[li].vector = uv
                    expected[(name, li)] = tuple(uv)
                uv_area = _area2d([tuple(u) for u in local])
                measures.append(dict(face_id=f['face_id'], object=name, index=idx, working_id=f['working_id'],
                                     S_m=S, world_area_m2=area, scale_ratio=math.sqrt(uv_area * S * S / area),
                                     shift_m=list(shift)))
        if errors:
            raise _Stop
        master = out / 'uv_master.partial.blend'
        bpy.ops.wm.save_as_mainfile(filepath=str(master), copy=True, compress=False)

        scene = _open(master)  # readback of the saved bytes, not of the session
        after_uv = _layer_snapshot(scene, by_object, layer_name)
        changed, wrong, outside = [], [], []
        for name in sorted(by_object):
            mesh = scene.objects[name].data
            planned_loops = {li for i in by_object[name] for li in mesh.polygons[i].loop_indices}
            for li, (a, b) in enumerate(zip(before_uv[name], after_uv[name])):
                if li in planned_loops:
                    if not _close(after_uv[name][li], expected[(name, li)]):
                        wrong.append(f'{name}:{li}')
                    if not _close(a, b):
                        changed.append(f'{name}:{li}')
                elif a != b:
                    outside.append(f'{name}:{li}')
        if wrong:
            errors.append(f'saved UV differs from the computed projection at loops {wrong[:10]}')
        if outside:
            errors.append(f'saved UV changed outside the scope at loops {outside[:10]}')
        unchanged = _signature(scene, skip) == before_sig
        if not unchanged:
            errors.append('saved master changed geometry, transforms, materials or other UV layers')
        seams = {}
        for name in sorted(by_object):
            mesh = scene.objects[name].data
            seams[name] = _scope_seams(mesh, mesh.uv_layers[layer_name], set(by_object[name]))
        native.update(faces=measures, scope_seams=seams, changed_loops=len(changed),
                      outside_changed_loops=len(outside), out_of_scope_unchanged=not outside and unchanged,
                      master=master.name)
        if not errors:
            native['status'] = 'pass'
    except _Stop:
        pass
    except Exception as exc:  # report, never a silent pass
        errors.append(f'{type(exc).__name__}: {exc}')
    (out / 'native.json').write_text(json.dumps(native, allow_nan=False), encoding='utf-8')


class _Stop(Exception):
    pass


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:]
    main(*argv)
