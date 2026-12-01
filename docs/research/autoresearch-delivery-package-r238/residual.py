"""Report-only research variant; do not install into the package pipeline."""
import hashlib
import importlib.util
from collections import defaultdict


def surface_module(root):
    spec = importlib.util.spec_from_file_location('surface', root / 'src/twinqa/geometry/maf_surface.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def indexed_hash(ob):
    me = ob.data
    h = hashlib.sha256()
    for seq in (me.vertices, me.polygons, me.uv_layers, ob.material_slots):
        h.update(str(len(seq)).encode() + b'\n')
    for v in me.vertices:
        h.update(repr(tuple(v.co)).encode() + b'\n')
    for p in me.polygons:
        h.update(repr((tuple(p.vertices), p.material_index)).encode() + b'\n')
    for uv in me.uv_layers:
        h.update(repr((uv.name, [tuple(v.uv) for v in uv.data])).encode() + b'\n')
    for slot in ob.material_slots:
        h.update(repr(slot.name).encode() + b'\n')
    return h.hexdigest()


def apply(ob, root):
    ms = surface_module(root)
    me = ob.data
    coords = [tuple(ob.matrix_world @ v.co) for v in me.vertices]
    weld = ms._weld_ids(coords, 1e-5)
    normals, edges = {}, defaultdict(list)
    xform = ob.matrix_world.to_3x3().inverted_safe().transposed()
    cn = [tuple((xform @ c.vector).normalized()) for c in me.corner_normals]
    for p in me.polygons:
        normal = ms._newell([coords[i] for i in p.vertices])
        if ms._len2(normal) <= 1e-24:
            continue
        normals[p.index] = normal
        for k, v in enumerate(p.vertices):
            a, b = weld[v], weld[p.vertices[(k + 1) % p.loop_total]]
            if a != b:
                i, j = p.loop_start + k, p.loop_start + (k + 1) % p.loop_total
                edges[min(a, b), max(a, b)].append((p.index, a < b, i if a < b else j, j if a < b else i))
    faces, hits = set(), []
    for occ in edges.values():
        if len(occ) != 2 or occ[0][0] == occ[1][0]:
            continue
        (f, forward, a, b), (g, other, c, d) = occ
        n = normals[g] if forward != other else tuple(-x for x in normals[g])
        angle = ms._angle_deg(normals[f], n)
        if angle > 40.0 + 1e-6 and all(ms._angle_deg(cn[i], cn[j]) <= 1.0 for i, j in ((a, c), (b, d))):
            faces.update((f, g))
            hits.append([f, g, angle])
    changed = sorted(i for i in faces if me.polygons[i].use_smooth)
    for i in changed:
        me.polygons[i].use_smooth = False
    me.update()
    return {'hits': hits, 'changed_smooth_faces': changed}
