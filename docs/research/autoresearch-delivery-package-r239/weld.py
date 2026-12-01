"""R239 report-only research variant (OBSERVE); do not install into the package pipeline.

Regulatory weld on the validator's own 0.002 m clusters (twinqa.geometry.topology._cluster_ids, loaded unedited).
"""
import importlib.util
from collections import defaultdict

import bmesh
import numpy as np

TOL_M = 0.002


def topology_module(root):
    spec = importlib.util.spec_from_file_location('r239_topology', root / 'src/twinqa/geometry/topology.py')
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def world_coords(ob):
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get('co', co)
    co = co.reshape(-1, 3)
    m = np.array(ob.matrix_world, dtype=np.float64)
    return co @ m[:3, :3].T + m[:3, 3]


def duplicate_count(ob, topo):
    w = world_coords(ob)
    if not len(w):
        return 0
    return int(len(w) - len(np.unique(topo._cluster_ids(w, TOL_M))))


def weld(ob, root):
    topo = topology_module(root)
    me = ob.data
    w = world_coords(ob)
    labels = topo._cluster_ids(w, TOL_M) if len(w) else np.zeros(0, dtype=np.int64)
    rep = {}
    for i, lab in enumerate(labels.tolist()):
        rep.setdefault(lab, i)
    pairs = [(i, rep[lab]) for i, lab in enumerate(labels.tolist()) if rep[lab] != i]
    max_move = max((float(np.linalg.norm(w[i] - w[r])) for i, r in pairs), default=0.0)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    faces0, edges0 = len(bm.faces), len(bm.edges)
    boundary_marked = 0
    for e in bm.edges:
        if e.is_boundary and e.smooth:
            e.smooth = False
            boundary_marked += 1
    bmesh.ops.weld_verts(bm, targetmap={bm.verts[i]: bm.verts[r] for i, r in pairs})
    groups = defaultdict(list)
    for f in bm.faces:
        groups[frozenset(v.index for v in f.verts)].append(f)
    extra = [f for fs in groups.values() for f in fs[1:]]
    opposite = 0
    for fs in groups.values():
        for f in fs[1:]:
            if f.normal.dot(fs[0].normal) < 0:
                opposite += 1
    if extra:
        bmesh.ops.delete(bm, geom=extra, context='FACES_ONLY')
    loose = [v for v in bm.verts if not v.link_edges]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    faces1, edges1 = len(bm.faces), len(bm.edges)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return {'welded_vertices': len(pairs), 'max_vertex_move_m': max_move, 'boundary_edges_marked_sharp': boundary_marked,
            'faces_before': faces0, 'faces_after_weld_and_dedup': faces1, 'edges_before': edges0, 'edges_after': edges1,
            'duplicate_faces_removed': len(extra), 'duplicate_faces_opposite_winding': opposite,
            'loose_vertices_removed': len(loose), 'duplicate_vertices_after': duplicate_count(ob, topo)}


def inject(ob, n=150):
    """Known-bad control: split n evenly spaced interior (2-face) edges -> coincident duplicate vertices."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    interior = [e for e in bm.edges if len(e.link_faces) == 2]
    step = max(1, len(interior) // n)
    picked = interior[::step][:n]
    bmesh.ops.split_edges(bm, edges=picked)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return {'split_edges': len(picked), 'interior_edges': len(interior)}
