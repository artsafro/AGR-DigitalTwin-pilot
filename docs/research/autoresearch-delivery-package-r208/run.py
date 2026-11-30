"""Read-only #207 GroundEl diagnostic replay; never write to the fixture root."""

import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from collections import Counter, defaultdict, deque
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REF = ('820eb14f9748c3c112a1d416902f8a489f1eb332:'
       'docs/research/autoresearch-delivery-package-r207/receipt.json')
REF_SHA = 'b87da4600b00b1266acd6bd784285031b96da94a9e04940ba4772179f8e3c508'
BLENDER = Path('C:/Program Files/Blender Foundation/Blender 5.1/blender.exe')
COS_DOWN = math.cos(math.radians(5))
ORDER = [('A2', 'N'), ('A2', 'KR'), ('A2', 'O'), ('A2', 'K'), ('W', 'O'), ('S', 'O')]
ZIP_STEMS = {'W': '0000_MoskovskySosh1200', 'S': '0205_ProezdStaropetrovskyi_ZU_7_A', 'A2': '0000_Kpp_1'}
EXPECTED_OFFICIAL = {'A2-N': 'not_run', 'A2-O': 'not_run', 'A2-K': 'fail', 'A2-KR': 'not_run',
                     'W-O': 'fail', 'S-O': 'fail'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dump(path, obj):
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')


def flat_down(coords, polygons):
    from twinqa.geometry.maf_surface import _len2, _newell, _tet, _weld_ids

    weld = _weld_ids(coords, 1e-5)
    normals, edges = {}, defaultdict(list)
    for fi, face in enumerate(polygons):
        n = _newell([coords[j] for j in face])
        if _len2(n) <= 1e-24:
            continue
        normals[fi] = n
        for a, b in zip(face, face[1:] + face[:1]):
            a, b = weld[a], weld[b]
            if a != b:
                edges[min(a, b), max(a, b)].append((fi, a))
    adjacency = defaultdict(list)
    for occ in edges.values():
        if len(occ) == 2 and occ[0][0] != occ[1][0]:
            (f, a), (g, b) = occ
            adjacency[f].append((g, a == b))
            adjacency[g].append((f, a == b))
    seen = set()
    totals = Counter(components=0, undetermined_components=0, candidates=0, faces=0)
    areas = []
    for seed in normals:
        if seed in seen:
            continue
        queue, flip = deque([seed]), {seed: False}
        seen.add(seed)
        while queue:
            f = queue.popleft()
            for g, same in adjacency[f]:
                if g not in flip:
                    seen.add(g)
                    flip[g] = flip[f] ^ same
                    queue.append(g)
        totals['components'] += 1
        faces = [[coords[j] for j in polygons[f]] for f in flip]
        xyz = list(zip(*(p for p_list in faces for p in p_list)))
        low, high = [min(a) for a in xyz], [max(a) for a in xyz]
        origin = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, low[2]]
        dx, dy, dz = (b - a for a, b in zip(low, high))
        diag = math.sqrt(dx * dx + dy * dy + dz * dz)
        volume = 0.0
        for f, pts in zip(flip, faces):
            if flip[f]:
                pts = pts[::-1]
            for i in range(1, len(pts) - 1):
                volume += _tet(origin, pts[0], pts[i], pts[i + 1])
        if abs(volume) > 1e-9 and abs(volume) > 1e-6 * diag ** 3:
            continue
        totals['undetermined_components'] += 1
        if all(-normals[f][2] >= COS_DOWN * math.sqrt(_len2(normals[f])) for f in flip):
            totals['candidates'] += 1
            totals['faces'] += len(flip)
            areas.extend(-normals[f][2] / 2 for f in flip)
    return dict(totals, xy_area_m2=math.fsum(areas))


def signatures(geometry):
    points = [struct.pack('<3d', *(x or 0.0 for x in p)) for p in geometry['vertices']]

    def cyclic(seq):
        return min(b''.join(seq[i:] + seq[:i]) for i in range(len(seq)))

    faces = []
    for poly in geometry['polygons']:
        seq = [points[i] for i in poly]
        forward, reverse = cyclic(seq), cyclic(seq[::-1])
        faces.append((hashlib.sha256(min(forward, reverse)).digest(), forward > reverse))
    return points, faces


def one(src, out):
    sys.path.insert(0, str(ROOT))
    from tools.qa import validate_package as cli

    readback = cli.readback
    evidence = {}

    def tap(*args, **kwargs):
        rb = readback(*args, blender=str(BLENDER), **kwargs)
        groundel = [m for m in rb['meshes'] if m['name'].endswith('_GroundEl')]
        if rb['readback_ok'] is not True or len(groundel) != 1 or evidence:
            raise RuntimeError('expected one successful readback with one GroundEl')
        item = groundel[0]
        geometry = item['face_geometry']
        candidate = flat_down(geometry['vertices'], geometry['polygons'])
        facts = item['maf_surface']
        for k in ('components', 'undetermined_components'):
            if facts[k] != candidate[k]:
                raise RuntimeError(f'component parity mismatch: {k}, {facts[k]} vs {candidate[k]}')
        points, faces = signatures(geometry)
        (out / 'faces.bin').write_bytes(b''.join(d + bytes([s]) for d, s in sorted(faces)))
        evidence.update(candidate=candidate, groundel=item['name'], n_vertices=len(points),
                        position_sha256=hashlib.sha256(b''.join(sorted(points))).hexdigest(),
                        indexed_position_sha256=hashlib.sha256(b''.join(points)).hexdigest(),
                        native={k: facts[k] for k in ('components', 'undetermined_components',
                                                     'flipped_faces', 'inconsistent_edges')},
                        blender=rb['blender'])
        return rb

    cli.readback = tap  # observe only; return the original object to the original validator
    with (out / 'official.json').open('x', encoding='utf-8', newline='\n') as stream, redirect_stdout(stream):
        rc = cli.main([str(src), '--scene', '--profile', 'npm', '--json'])
    official = json.loads((out / 'official.json').read_text(encoding='utf-8'))
    if not evidence or rc not in (0, 1, 2) or official['target_sha256'] != sha(src):
        raise RuntimeError('missing readback or official binding')
    stages = {s['id']: s['status'] for s in official['stages']}
    findings = [f for s in official['stages'] if s['id'] == 'V004' for f in s['findings']
                if f['name'] in ('MAF smoothing', 'MAF flipped normals')]
    if len(findings) != 2:
        raise RuntimeError('official MAF findings missing')
    evidence.update(stages=stages, maf_findings={f['name']: f['status'] for f in findings},
                    failed_v001_v007=sum(stages.get(f'V00{i}') == 'fail' for i in range(1, 8)),
                    official_exit=rc, official_sha256=sha(out / 'official.json'),
                    fbx_sha256=official['target_sha256'], validator_head=official['code_commit'])
    dump(out / 'finding.json', evidence)


def winding_delta(a, b):
    def counts(d):
        data = (d / 'faces.bin').read_bytes()
        return Counter(data[i:i+33] for i in range(0, len(data), 33))
    before, after = counts(a), counts(b)
    collapse = lambda counts: Counter({x: counts[x+b'\0'] + counts[x+b'\1'] for x in {k[:-1] for k in counts}})
    return {'unoriented_equal': collapse(before) == collapse(after),
            'changed_winding_faces': (before - after).total()}


def main(srcroot, out, *, diagnostic=False):
    ref = subprocess.check_output(['git', 'show', REF], cwd=ROOT)
    if hashlib.sha256(ref).hexdigest() != REF_SHA:
        raise RuntimeError('predecessor receipt hash mismatch')
    ref = json.loads(ref)['fixtures']
    identity = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    blender_sha = sha(BLENDER)
    out.mkdir(parents=True, exist_ok=False)
    inputs, hashes = {}, {BLENDER: blender_sha}
    for fixture, state in ORDER:
        label = f'{fixture}-{state}'
        prefix = '' if state == 'O' else state + '_'
        archive = srcroot / fixture / (prefix + ZIP_STEMS[fixture] + '.zip')
        refstate = ref[fixture]['states'][state]
        if sha(archive) != refstate['zip_sha256']:
            raise RuntimeError(f'ZIP hash mismatch: {label}')
        hashes[archive] = refstate['zip_sha256']
        member = ref[fixture]['ground_member']
        path = out / 'inputs' / label / member
        path.parent.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z, z.open(member) as source, path.open('xb') as target:
            shutil.copyfileobj(source, target)
        digest = sha(path)
        if digest != refstate.get('fbx_sha256', digest):
            raise RuntimeError(f'Ground FBX hash mismatch: {label}')
        hashes[path] = digest
        inputs[label] = path
    started = time.monotonic()
    rows = []
    env = os.environ | {'PYTHONUTF8': '1', 'BLENDER_EXE': str(BLENDER)}
    budget = 300 if diagnostic else 1200
    worker = Path(__file__).with_name('blender_groundel.py')
    for repeat in range(1, 4):
        run_root = out / str(repeat)
        row = {}
        for label, path in inputs.items():
            result_dir = run_root / label
            result_dir.mkdir(parents=True)
            t0 = time.monotonic()
            cmd = ([str(BLENDER), '-b', '--factory-startup', '--disable-autoexec', '-noaudio',
                    '--python-exit-code', '1', '--python', str(worker), '--', str(path), str(result_dir)]
                   if diagnostic else [sys.executable, __file__, '--one', str(path), str(result_dir)])
            remaining = budget - (t0 - started)
            if remaining <= 0:
                raise RuntimeError('measurement cap reached')
            with (result_dir / 'run.log').open('x', encoding='utf-8') as log:
                subprocess.run(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env,
                               check=True, timeout=remaining)
            result = json.loads((result_dir / 'finding.json').read_text(encoding='utf-8'))
            if diagnostic:
                from twinqa.maf_checks import maf_findings

                facts = result['native'] | {'soft_edge_dihedrals_deg': result.pop('soft_edge_dihedrals_deg')}
                findings = maf_findings([{'name': result['groundel'], 'maf_surface': facts}], 'ground', path.name)
                result['maf_findings'] = {f.name: f.status for f in findings}
            if not diagnostic and (result['validator_head'] != identity or result['fbx_sha256'] != hashes[path]):
                raise RuntimeError('run binding drift')
            if result['maf_findings']['MAF flipped normals'] != EXPECTED_OFFICIAL[label]:
                raise RuntimeError(f'official flip witness drift: {label}')
            result['wall_s'] = round(time.monotonic() - t0, 3)
            row[label] = result
            print(repeat, label, result['wall_s'], result['candidate'], flush=True)
            if not diagnostic and repeat == 1 and label == 'A2-KR':
                first_pair_s = sum(v['wall_s'] for v in row.values())
                if first_pair_s * 9 > 1200:
                    raise RuntimeError(f'first pair {first_pair_s:.1f}s projects beyond 20-minute cap')
        for label in ('A2-K', 'A2-KR'):
            delta = winding_delta(run_root / 'A2-N', run_root / label)
            delta['indexed_positions_equal'] = row['A2-N']['indexed_position_sha256'] == row[label]['indexed_position_sha256']
            delta['position_multiset_equal'] = row['A2-N']['position_sha256'] == row[label]['position_sha256']
            row[label]['delta_from_A2-N'] = delta
        rows.append(row)
        dump(run_root / 'pair.json', row)
    if any(sha(p) != h for p, h in hashes.items()):
        raise RuntimeError('source/input bytes changed')
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip() != identity:
        raise RuntimeError('HEAD changed during replay')
    dump(out / 'receipt.json', {'head': identity, 'harness_sha256': sha(Path(__file__)), 'runs': rows,
                                'scope': 'GroundEl surface only' if diagnostic else 'single Ground FBX',
                                'worker_sha256': sha(worker) if diagnostic else None,
                                'operand_sha256': {str(k): v for k, v in hashes.items()},
                                'wall_s': round(time.monotonic() - started, 3)})


if __name__ == '__main__':
    if sys.argv[1] == '--one':
        one(*map(Path, sys.argv[2:]))
    elif sys.argv[1] == '--diagnostic-only':
        main(*(Path(s).resolve() for s in sys.argv[2:]), diagnostic=True)
    else:
        main(*(Path(s).resolve() for s in sys.argv[1:]))
