"""Post-hoc readback of frozen #203 facts (repeat 1): where C1 measures its minimum / why it refuses.

Diagnosis only (not part of the H203 verdict): reads ``<series>/<tag>-1.facts.json``.
"""
from collections import Counter
import json
from pathlib import Path
import sys

import core
from twinqa import scene


def c1_detail(mesh):
    shape = mesh['face_geometry']
    verts, polys = shape['vertices'], shape['polygons']
    top = core._extend(verts, polys, core.top_faces(shape))
    boundary, _ = core.top_boundary(polys, top)
    flat = {(a, b) for a, b in boundary if core._xy_len(verts, a, b) <= core.TOL}
    result = {'c1_surface_faces': len(top), 'c1_boundary_edges': len(boundary), 'c1_flat_edges': len(flat)}
    rings = core._rings(verts, boundary)
    if rings is None:
        # rerun the refusal scan on the contracted edge list that C1 hands to the ring walk
        parent = {}

        def find(x):
            while parent.get(x, x) != x:
                x = parent[x]
            return x
        for a, b in flat:
            parent[find(a)] = find(b)
        mapped = [(find(a), find(b)) for a, b in boundary if (a, b) not in flat]
        dup = [e for e, n in Counter(mapped).items() if n > 1]
        kinds = core.scan(verts, mapped)
        result['c1_refusal'] = {'contraction_duplicates': len(dup), **{k: len(v) for k, v in kinds.items()}}
        claims = kinds.get('claim', [])[:3]
        result['c1_claim_head'] = [{'v': v, 'w': w, 'xyz_v': verts[v], 'xyz_w': verts[w]} for v, w in claims]
        return result
    records = []
    namespace_drop = scene._skirt_edge_drop

    def recording(vi, vj, segs):
        d = namespace_drop(vi, vj, segs)
        records.append((d, vi, vj))
        return d
    core_ns = dict(vars(scene))
    core_ns.update(_R203_EXTEND=core._extend, _R203_RINGS=core._rings, _skirt_edge_drop=recording)
    exec(compile(core._C1_SRC, '<r203-c1-posthoc>', 'exec'), core_ns)
    status = core_ns['_r203_c1'](mesh)
    below = sorted(r for r in records if r[0] < scene.SKIRT_MIN_M)
    result.update({'c1': list(status), 'perimeter_edges_measured': len(records),
                   'edges_below_1m': len(below),
                   'edges_at_0m': sum(1 for r in records if r[0] <= 1e-9),
                   'below_xy_length_m': round(sum(core._xy_len([r[1], r[2]], 0, 1) for r in below), 3),
                   'min_edges_head': [{'drop_m': d, 'a': list(a), 'b': list(b)} for d, a, b in below[:3]]})
    return result


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    out = {}
    for tag in ('kppnpm', 'starnpm', 'starvpm'):
        data = json.loads((folder / f'{tag}-1.facts.json').read_text(encoding='utf-8'))
        out[tag] = [c1_detail(m) for m in data['meshes']]
    text = json.dumps(out, indent=2, sort_keys=True)
    (folder / 'posthoc.json').write_text(text + '\n', encoding='utf-8')
    print(text[:3000])
