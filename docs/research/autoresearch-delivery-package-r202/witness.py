"""Post-series witness readback from the frozen native facts; no fresh trial."""
from itertools import pairwise
import json
import math
from pathlib import Path
import sys

from run import CASES, digest, write
from twinqa import scene


def witness(mesh):
    captured = {}

    def trace(frame, event, arg):
        if frame.f_code is not scene._boundary_rings.__code__:
            return None
        if event == 'return' and arg is None and {'p', 'v', 'w', 'cw'}.issubset(frame.f_locals):
            turn = frame.f_locals['cw']
            if min(turn, math.tau - turn) <= scene._RING_TURN_EPS:
                captured.update({key: frame.f_locals[key] for key in ('p', 'v', 'w', 'cw')})
        return trace

    old = sys.gettrace()
    sys.settrace(trace)
    try:
        scene._ground_skirt_finding([mesh], [], 'witness')
    finally:
        sys.settrace(old)
    if not captured:
        return None
    shape = mesh['face_geometry']
    p, v, w = (captured[k] for k in ('p', 'v', 'w'))
    a, b, c = (shape['vertices'][i] for i in (p, v, w))
    dx, dy, dz = (x - y for x, y in zip(a, b))
    ex, ey, ez = (x - y for x, y in zip(c, b))
    first, second = math.hypot(dx, dy), math.hypot(ex, ey)
    cross = dx * ey - dy * ex
    dot = dx * ex + dy * ey
    if dot <= 0 or not math.isclose(math.atan2(abs(cross), dot), min(captured['cw'], math.tau - captured['cw']), abs_tol=1e-14):
        return None  # a different or unverified ring refusal, not this ray witness
    overlap = min(first, second)
    def adjacent(u, v):
        key = {u, v}
        return [i for i, poly in enumerate(shape['polygons'])
                if any({s, t} == key for s, t in pairwise(poly + poly[:1]))]
    return {'indices': [p, v, w], 'world_m': [a, b, c], 'overlap_xy_m': overlap,
            'abs_angle_rad': math.atan2(abs(cross), dot),
            'separation_at_overlap_end_z_m': abs(dz * overlap / first - ez * overlap / second),
            'incident_faces_pv': adjacent(p, v), 'incident_faces_vw': adjacent(v, w)}


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    inputs = json.loads((folder / 'inputs.json').read_text(encoding='utf-8'))
    result = {}
    for tag in CASES:
        if tag not in inputs:
            continue
        result[tag] = []
        for repeat in range(1, 4):
            source = folder / f'{tag}-{repeat}.facts.json'
            data = json.loads(source.read_text(encoding='utf-8'))
            result[tag].append({'repeat': repeat, 'facts_sha256': digest(source),
                                'witnesses': [witness(mesh) for mesh in data['meshes']]})
    write(folder / 'rays.json', result)
