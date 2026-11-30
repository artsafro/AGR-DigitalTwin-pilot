"""Read-only local topology diagnosis over fresh #203 Ground operands."""
from collections import defaultdict
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time

from twinqa import scene

HARNESS = 'dcccd6915c1f8fc77f60a8b268bed42c8f2f3d81'
BASE = 'b3e5d21840673b0f5926774756e7cd17a3be05c3'


def fans(faces, aliases, origin, remap):
    """Face components joined by radial edges, after discarding collapsed edges."""
    by_ray = defaultdict(set)
    nearby = {i for i, p in faces.items() if aliases.intersection(p)}
    for i in nearby:
        p = faces[i]
        for a, b in zip(p, (*p[1:], p[0])):
            a, b = remap(a), remap(b)
            if b == origin:
                a, b = b, a
            if a == origin and b != origin:
                by_ray[b].add(i)
    neighbors = defaultdict(set)
    for group in by_ray.values():
        for i in group:
            neighbors[i].update(group)
    components = []
    while nearby:
        pending = [min(nearby)]
        component = []
        while pending:
            i = pending.pop()
            if i in nearby:
                nearby.remove(i)
                component.append(i)
                pending.extend(neighbors[i] & nearby)
        components.append(sorted(component))
    return components


def choices(verts, edges, origin):
    """Read back both the selected and competing turns at one known site."""
    def angle(w):
        x, y = (verts[w][i] - verts[origin][i] for i in range(2))
        return math.atan2(y, x) if x or y else None

    targets = sorted(b for a, b in edges if a == origin)
    rows = []
    for p in sorted(a for a, b in edges if b == origin):
        back = angle(p)
        turns = sorted(((back - azimuth) % math.tau, w) for w in targets
                       if back is not None and (azimuth := angle(w)) is not None)
        eps = scene._RING_TURN_EPS
        valid = (len(turns) == len(targets) and turns and
                 all(eps < t < math.tau - eps for t, _ in turns) and
                 (len(turns) == 1 or turns[1][0] - turns[0][0] > eps))
        chosen = targets[0] if len(targets) == 1 else turns[0][1] if valid else None
        rows.append({'incoming': p, 'selected': chosen, 'turns_rad': turns})
    return rows


def local(verts, faces, edges, origin, target, remap):
    ids = {v for edge in edges for v in edge}
    distances = {v: math.dist(verts[v][:2], verts[origin][:2]) for v in ids - {origin}}
    aliases = {v for v in range(len(verts)) if remap(v) == origin}
    turns = choices(verts, edges, origin)
    predecessors = [r['incoming'] for r in turns if target is not None and r['selected'] == target]
    if target is not None and len(predecessors) < 2:
        raise ValueError(f'Claim parity failed at {origin, target}')
    return {
        'origin': origin,
        'claimed_edge': [origin, target] if target is not None else None,
        'predecessor_ids': predecessors,
        'turns': turns,
        'xyz': verts[origin],
        'contraction_members': sorted(aliases),
        'indexed_fans': fans(faces, aliases, origin, remap),
        'raw_id_fans': {str(v): fans(faces, {v}, v, lambda x: x) for v in sorted(aliases)},
        'coincident_boundary_ids': sorted(v for v, d in distances.items() if d == 0),
        'min_nonzero_xy_m': min((d for d in distances.values() if d > 0), default=None),
    }


def discriminants():
    variants = {}
    for name, degrees in [('pinch', (0, 60, 30, 90)), ('split_origin', (0, 60, 30, 90)),
                          ('disjoint_sectors', (0, 20, 90, 110))]:
        verts = [[0, 0, 0]] + [[math.cos(math.radians(d)), math.sin(math.radians(d)), 0]
                                for d in degrees]
        other = 0
        if name == 'split_origin':
            other = len(verts)
            verts.append(verts[0][:])
        faces = {0: (0, 1, 2), 1: (other, 3, 4)}
        edges = [(a, b) for p in faces.values() for a, b in zip(p, (*p[1:], p[0]))]
        if (scene._boundary_rings(verts, edges) is None) != (name == 'pinch'):
            raise ValueError(f'Ring control drift: {name}')
        rows = [local(verts, faces, edges, v, 3 if name == 'pinch' else None, lambda x: x)
                for v in sorted({0, other})]
        expected = (2, 0) if not other else (1, 1)
        for row in rows:
            if (len(row['indexed_fans']), len(row['coincident_boundary_ids'])) != expected:
                raise ValueError(f'Fan control drift: {name}')
            selected = [r['selected'] for r in row['turns']]
            if (len(set(selected)) < len(selected)) != (name == 'pinch'):
                raise ValueError(f'Selection control drift: {name}')
        variants[name] = rows
    return variants


def evaluate(mesh, core):
    shape = mesh['face_geometry']
    verts, polys = shape['vertices'], shape['polygons']
    top = core._extend(verts, polys, core.top_faces(shape))
    faces = {i: polys[i] for i in top}
    boundary, _ = core.top_boundary(polys, top)
    flat = {(a, b) for a, b in boundary if core._xy_len(verts, a, b) <= core.TOL}
    parent = {}

    def find(v):
        while v in parent:
            v = parent[v]
        return v

    for a, b in flat:  # identical order and orientation to C1
        if find(a) != find(b):
            parent[find(a)] = find(b)
    edges = [(find(a), find(b)) for a, b in boundary if (a, b) not in flat]
    claims = sorted(core.scan(verts, edges).get('claim', []))
    if len(edges) != len(set(edges)) or len(claims) != 3 or core._rings(verts, boundary) is not None:
        raise ValueError('Did not reproduce the #203 residual claim boundary')
    rows = [local(verts, faces, edges, a, b, find) for a, b in claims]
    sites = {r['origin']: r for r in rows}
    return {'claims': rows, 'sites': len(sites), 'qualifying': sum(
        len(r['indexed_fans']) > 1 and not r['coincident_boundary_ids'] for r in sites.values())}


def blob(commit, path):
    return subprocess.check_output(['git', 'show', f'{commit}:{path}'])


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main(harness, output, receipt):
    engine = Path(scene.__file__).resolve()
    expected = blob(BASE, 'src/twinqa/scene.py')
    if engine.read_bytes().replace(b'\r\n', b'\n') != expected:
        raise ValueError('Validator source differs from the frozen base')
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    subprocess.run(['git', 'diff', '--quiet', BASE, '--', 'src', 'tools', 'standards',
                    'uv.lock', 'pyproject.toml'], check=True)
    for directory in sorted(harness.iterdir()):
        for p in sorted(directory.iterdir()):
            if p.is_file() and p.read_bytes() != blob(HARNESS, f'docs/research/{directory.name}/{p.name}'):
                raise ValueError(f'Harness drift: {p}')
    folder = harness / 'autoresearch-delivery-package-r203'
    spec = importlib.util.spec_from_file_location('r203_replay', folder / 'run.py')
    if spec is None or spec.loader is None:
        raise RuntimeError('Cannot load frozen #203 harness')
    replay = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # archived #202 imports tools.qa
    spec.loader.exec_module(replay)
    vars(replay)['BUDGET_S'] = 180
    sys.argv = [str(folder / 'run.py'), str(output), '--only', 'controls', 'starnpm']
    replay.main()
    elapsed = json.loads((output / 'finished.json').read_text())['wall_s']
    if elapsed > replay.BUDGET_S:
        raise TimeoutError('Frozen native budget exceeded')
    historical = json.loads((folder / 'receipt.json').read_text(encoding='utf-8'))
    native_inputs = json.loads((output / 'inputs.json').read_text(encoding='utf-8'))
    if native_inputs['starnpm']['fbx_sha256'] != 'bcd9f40cb95937c30d7484adcd86ca5c96a3028de42ca3d2cbfc265d2cef0e52':
        raise ValueError('Extracted FBX differs from #203')
    rounds = []
    controls = []
    for i in (1, 2, 3):
        tick = time.monotonic()
        controls.append(discriminants())
        facts = output / f'starnpm-{i}.facts.json'
        if digest(facts) != '1d9f315d4b6a33cab2bc753b1c11d0f06d622465ab7865aa290bc00fa2d86ad7':
            raise ValueError('Full native facts differ from #203')
        data = json.loads(facts.read_text(encoding='utf-8'))
        case = json.loads((output / f'starnpm-{i}.json').read_text(encoding='utf-8'))
        mesh, = data['meshes']
        summary = evaluate(mesh, replay.core)
        rounds.append({**summary, 'readback_wall_s': case['wall_s'], 'classification_wall_s': time.monotonic() - tick,
                       'blender': data['blender'], 'geometry_sha256': case['rows'][0]['geometry_sha256']})
    expected_claims = sorted((row['v'], row['w'])
                             for row in historical['posthoc_repeat1']['starnpm'][0]['c1_claim_head'])
    if any([tuple(r['claimed_edge']) for r in row['claims']] != expected_claims for row in rounds):
        raise ValueError('Exact residual edge IDs differ from #203')
    counts = [r['qualifying'] for r in rounds]
    verdict = ('inconclusive' if any(r['claims'] != rounds[0]['claims'] for r in rounds) else
               'confirmed' if counts == [3, 3, 3] and all(r['sites'] == 3 for r in rounds) else 'refuted')
    result = {'result': verdict, 'counts': counts, 'median': statistics.median(counts),
              'spread': max(counts) - min(counts), 'rounds': rounds, 'constructed_controls': controls,
              'native_wall_s': elapsed, 'inputs': native_inputs, 'base': BASE, 'head': head,
              'harness': HARNESS, 'driver_sha256': digest(Path(__file__)),
              'native_receipt_hashes': {p.name: digest(p) for p in sorted(output.glob('*.json'))}}
    with receipt.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')
    print(verdict, counts, f'{elapsed:.2f} s')


if __name__ == '__main__':
    main(*(Path(p).resolve() for p in sys.argv[1:]))
