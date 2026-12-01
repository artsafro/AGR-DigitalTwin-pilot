"""R231 harness: Ground footprint hole as a placement/scale reference (OBSERVE; ../autoresearch-delivery-package-r231.md).

prepare OUT    hash-check inputs, build arm ZIPs under OUT/fixtures/<arm>/
pair OUT       one timed C pair (O + P) -> OUT/pair.json (freezes the series budget)
measure OUT    3 rounds x arms: fresh OKS readback -> rings (preflight P) -> official O and P runs
summarise OUT  OUT/result.json
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = Path('G:/Мой диск/AGR-evidence/1371-kpp1-delivered/v001')
FBX_TRI = ('9c7309d84cbbed68997ae906453c787cca187f21', 'docs/research/autoresearch-delivery-package-r217/fbx_tri.py',
           '4262ed4a3df1d284dfe52e5ba2a54a82145e89bcced071371b5d24f19db44047')
STEM = '0607_77_05_0009005_117'
A_MEMBERS = [  # stored order
    (f'{STEM}_01.fbx', 'f4d34ff999bb662451cd0fd1a42ce5577beb346a500f21935080878dbb7dcd86'),
    (f'{STEM}_02.fbx', '5a5ba8447ee101cbc3f8d92bda1f5a7f6f6bc95a051a1b091069f07309b5f15c'),
    (f'{STEM}_Ground.fbx', 'd8770f4796c8d68847af7b08f6b156d0d0fdd11809de3a1b44479747cab1aebd'),
]
N_ZIP = ('package-v007-diagnostic/0000_Kpp_1.zip', '3f4bfedde844a27fce7d9d298ad89a67ac304080666b7608bf708ac36a83b6d6')
# arm -> (edit, scope) ; scope 'oks' = non-Ground members, 'all' = every member
ARMS = {'C': None, 'K2o': (('scale', 1.02), 'oks'), 'K100o': (('scale', 100.0), 'oks'),
        'T05': (('shift_x', 0.5), 'oks'), 'K98o': (('scale', 0.98), 'oks'), 'K2a': (('scale', 1.02), 'all'),
        'N': None}
STAGES = [f'V00{i}' for i in range(1, 8)]
HOLE = 'ground footprint hole coverage'
BAND_M, BUF_M, SHRINK_M = 0.30, 0.02, 0.10
ROUNDS = 3


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_fbx(out: Path):
    blob = subprocess.check_output(['git', 'show', f'{FBX_TRI[0]}:{FBX_TRI[1]}'], cwd=ROOT)
    assert sha(blob) == FBX_TRI[2], 'fbx_tri.py hash'
    path = out / 'fbx_tri.py'
    path.write_bytes(blob)
    spec = importlib.util.spec_from_file_location('r231_fbx_tri', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['r231_fbx_tri'] = mod
    spec.loader.exec_module(mod)
    return mod


def edit_vertices(F, data: bytes, kind: str, k: float) -> tuple[bytes, float]:
    doc = F.parse(data)
    moved = 0.0
    for geo in F.geometries(doc):
        vn = F.child(geo, b'Vertices')
        if vn is None:
            continue
        code, vals, enc = F.array(vn.props[0])
        if kind == 'scale':
            new = [v * k for v in vals]
        else:
            new = [v + k if i % 3 == 0 else v for i, v in enumerate(vals)]
        moved = max([moved] + [abs(a - b) for a, b in zip(vals, new)])
        vn.props[0] = F.pack_array(code, new, enc)
    return F.serialise(doc), moved


def is_ground(name: str) -> bool:
    return name.lower().endswith('_ground.fbx')


def prepare(out: Path):
    F = load_fbx(out)
    members = []
    for name, digest in A_MEMBERS:
        data = (SRC / 'copies' / STEM / name).read_bytes()
        assert sha(data) == digest, name
        members.append((name, data))
    manifest = {'head': git_head(), 'fbx_tri': FBX_TRI, 'arms': {}}
    for arm, spec in ARMS.items():
        dst = out / 'fixtures' / arm
        dst.mkdir(parents=True, exist_ok=True)
        if arm == 'N':
            data = (SRC / N_ZIP[0]).read_bytes()
            assert sha(data) == N_ZIP[1]
            path = dst / Path(N_ZIP[0]).name
            path.write_bytes(data)
            manifest['arms'][arm] = {'zip': str(path), 'sha256': sha(data), 'max_move_m': 0.0, 'edit': None}
            continue
        path = dst / f'{STEM}.zip'
        move, rows = 0.0, {}
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            for name, data in members:
                if spec and (spec[1] == 'all' or not is_ground(name)):
                    data, m = edit_vertices(F, data, *spec[0])
                    move = max(move, m)
                rows[name] = sha(data)
                z.writestr(name, data)
        manifest['arms'][arm] = {'zip': str(path), 'sha256': sha(path.read_bytes()), 'members': rows,
                                 'max_move_m': move, 'edit': spec}
        print(arm, manifest['arms'][arm]['sha256'][:12], move, flush=True)
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')


def git_head() -> str:
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()


# ---------------- preflight P (report-only, frozen in the contract) ----------------

def footprint_rings(rb: dict) -> list[list[list[float]]]:
    import shapely
    from shapely.geometry import Polygon
    meshes = [m for m in rb.get('meshes', []) if not m['name'].upper().startswith('UCX_')]
    verts = [v for m in meshes for v in m['face_geometry']['vertices']]
    if not verts:
        raise ValueError('no OKS vertices')
    zmin = min(v[2] for v in verts)
    parts = []
    for m in meshes:
        vs = m['face_geometry']['vertices']
        for poly in m['face_geometry']['polygons']:
            if min(vs[i][2] for i in poly) <= zmin + BAND_M:
                parts.append(Polygon([(vs[i][0], vs[i][1]) for i in poly]).buffer(BUF_M))
    union = shapely.union_all(parts)
    geoms = getattr(union, 'geoms', [union])
    filled = shapely.union_all([Polygon(g.exterior) for g in geoms if not g.is_empty])
    shrunk = filled.buffer(-SHRINK_M)
    rings = []
    for g in getattr(shrunk, 'geoms', [shrunk]):
        if not g.is_empty:
            rings.append([[round(x, 4), round(y, 4)] for x, y in g.exterior.coords])
    return rings


def derive(zip_path: Path, work: Path) -> tuple[Path, dict]:
    from twinqa.scene import readback
    work.mkdir(parents=True, exist_ok=True)
    rings, pieces = [], {}
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if not name.lower().endswith('.fbx') or is_ground(name) or name.lower().endswith('_light.fbx'):
                continue
            fbx = work / name
            fbx.write_bytes(z.read(name))
            rb = readback(fbx)
            r = footprint_rings(rb)
            pieces[name] = {'rings': len(r), 'points': sum(len(x) for x in r)}
            rings.extend(r)
            fbx.unlink()
    path = work / 'rings.json'
    path.write_text(json.dumps(rings), encoding='utf-8')
    return path, {'rings_sha256': sha(path.read_bytes()), 'pieces': pieces}


def official(zip_path: Path, rep: Path, rings: Path | None) -> dict:
    # `agr validate` runs tools/qa/validate_package.py as a script; the rings JSON can exceed the Windows command
    # line, so O and P both run that script in-process via runpy with the same argv (rings read from the file).
    args = [str(zip_path), '--scene', '--profile', 'npm', '--json']
    shim = ('import json,runpy,sys;a=json.loads(sys.argv[1]);r=sys.argv[2];'
            "a+=['--footprint-holes',open(r,encoding='utf-8').read()] if r else [];"
            "sys.argv=['tools/qa/validate_package.py']+a;runpy.run_path('tools/qa/validate_package.py',run_name='__main__')")
    argv = ['uv', 'run', '--offline', '--locked', 'python', '-c', shim, json.dumps(args), str(rings) if rings else '']
    t0 = time.monotonic()
    with rep.open('wb') as so, rep.with_suffix('.err').open('wb') as se:
        proc = subprocess.run(argv, cwd=ROOT, stdout=so, stderr=se, check=False)
    return {'rc': proc.returncode, 'wall_s': round(time.monotonic() - t0, 3), 'report': str(rep)}


def one(out: Path, arm: str, rnd: int) -> dict:
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    a = manifest['arms'][arm]
    zp = Path(a['zip'])
    assert sha(zp.read_bytes()) == a['sha256'], arm
    base = out / 'runs' / f'r{rnd}' / arm
    base.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    row = {'round': rnd, 'arm': arm}
    try:
        rings, info = derive(zp, base / 'work')
        row.update(info, derive_s=round(time.monotonic() - t0, 3))
    except Exception as exc:  # recorded, never a pass
        rings, row['derive_error'] = None, f'{type(exc).__name__}: {exc}'[:300]
    row['O'] = official(zp, base / 'O.json', None)
    row['P'] = official(zp, base / 'P.json', rings) if rings else None
    print(json.dumps({k: row[k] for k in row if k not in ('pieces',)})[:400], flush=True)
    return row


def pair(out: Path):
    t0 = time.monotonic()
    row = one(out, 'C', 0)
    row['pair_wall_s'] = round(time.monotonic() - t0, 3)
    (out / 'pair.json').write_text(json.dumps(row, indent=1), encoding='utf-8')


def measure(out: Path, budget_s: float, only: list[str] | None = None):
    head = git_head()
    start, log, status = time.monotonic(), [], 'complete'
    for rnd in range(1, ROUNDS + 1):
        for arm in (only or ARMS):
            if time.monotonic() - start > budget_s:
                status = 'budget_stop'
                break
            log.append(one(out, arm, rnd))
        if status != 'complete':
            break
    assert git_head() == head
    (out / 'measure_log.json').write_text(json.dumps({'head': head, 'status': status, 'budget_s': budget_s,
                                                      'wall_s': round(time.monotonic() - start, 3), 'runs': log},
                                                     indent=1), encoding='utf-8')
    print(status)


# ---------------- summary ----------------

def read_report(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def findings(rep: dict) -> list[tuple[str, str, str]]:
    rows = []
    for stage in rep.get('stages', []):
        for f in stage.get('findings', []):
            rows.append((stage.get('id') or stage.get('stage'), f.get('name'), f.get('status')))
    return rows


def failing(rep: dict) -> int:
    return sum(1 for s in rep.get('stages', []) if (s.get('id') or s.get('stage')) in STAGES
               and s.get('status') == 'fail')


def hole(rep: dict) -> dict | None:
    for stage in rep.get('stages', []):
        for f in stage.get('findings', []):
            if f.get('name') == HOLE:
                return {'status': f.get('status'), 'm2': (f.get('data') or {}).get('hole_coverage_m2'),
                        'observed': f.get('observed', '')[:200]}
    return None


def summarise(out: Path):
    import statistics
    log = json.loads((out / 'measure_log.json').read_text(encoding='utf-8'))
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    arms = {}
    for row in log['runs']:
        a = arms.setdefault(row['arm'], {'O_fail': [], 'P_fail': [], 'hole_O': [], 'hole_P': [], 'rings': [],
                                         'parity_except_hole': [], 'stage_O': [], 'stage_P': []})
        o = read_report(Path(row['O']['report']))
        p = read_report(Path(row['P']['report'])) if row.get('P') else None
        a['O_fail'].append(failing(o) if o else None)
        a['P_fail'].append(failing(p) if p else None)
        a['hole_O'].append(hole(o) if o else None)
        a['hole_P'].append(hole(p) if p else None)
        a['rings'].append(row.get('rings_sha256') or row.get('derive_error'))
        a['stage_O'].append({(s.get('id') or s.get('stage')): s.get('status') for s in (o or {}).get('stages', [])})
        a['stage_P'].append({(s.get('id') or s.get('stage')): s.get('status') for s in (p or {}).get('stages', [])})
        if o and p:
            fo = sorted(x for x in findings(o) if x[1] != HOLE)
            fp = sorted(x for x in findings(p) if x[1] != HOLE)
            a['parity_except_hole'].append(fo == fp)
    for k, a in arms.items():
        a['O_median'] = statistics.median([x for x in a['O_fail'] if x is not None] or [None])
        a['P_median'] = statistics.median([x for x in a['P_fail'] if x is not None] or [None])
        a['max_move_m'] = manifest['arms'][k]['max_move_m']
        a['zip_sha256'] = manifest['arms'][k]['sha256']
    res = {'head': log['head'], 'status': log['status'], 'wall_s': log['wall_s'], 'arms': arms}
    (out / 'result.json').write_text(json.dumps(res, indent=1, default=str), encoding='utf-8')
    for k, a in arms.items():
        print(k, 'O', a['O_fail'], 'P', a['P_fail'], 'hole', [h and (h['status'], h['m2']) for h in a['hole_P']],
              'parity', a['parity_except_hole'], 'rings', len(set(map(str, a['rings']))))


def diag(out: Path, arm: str):
    """Post-hoc diagnosis of one arm (not part of the frozen decision): per-ring Ground coverage and Ground holes."""
    import shapely
    from shapely.geometry import Polygon
    from twinqa.scene import readback, _ground_xy_rings, _projected_union
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    zp = Path(manifest['arms'][arm]['zip'])
    work = out / 'diag' / arm
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zp) as z:
        name = next(n for n in z.namelist() if is_ground(n))
        (work / name).write_bytes(z.read(name))
    rb = readback(work / name)
    (work / name).unlink()
    meshes = [m for m in rb['meshes'] if not m['name'].upper().startswith('UCX_')]
    ground = _projected_union(_ground_xy_rings(meshes))
    rings = json.loads((out / 'runs' / 'r0' / 'C' / 'work' / 'rings.json').read_text(encoding='utf-8')) \
        if arm == 'C' else json.loads(next((out / 'runs').glob(f'r*/{arm}/work/rings.json')).read_text(encoding='utf-8'))
    per_ring = []
    for r in rings:
        p = Polygon(r)
        per_ring.append({'ring_area_m2': round(p.area, 3), 'bounds': [round(v, 2) for v in p.bounds],
                         'ground_inside_m2': round(ground.intersection(p).area, 3)})
    holes = []
    for g in getattr(ground, 'geoms', [ground]):
        for h in g.interiors:
            hp = Polygon(h)
            if hp.area >= 4.0:
                holes.append({'area_m2': round(hp.area, 3), 'bounds': [round(v, 2) for v in hp.bounds]})
    zs = [v[2] for m in meshes for v in m['face_geometry']['vertices']]
    res = {'arm': arm, 'ground_bounds': [round(v, 2) for v in ground.bounds], 'ground_area_m2': round(ground.area, 2),
           'ground_z': [round(min(zs), 3), round(max(zs), 3)], 'per_ring': per_ring, 'ground_holes_ge_4m2': holes}
    (out / 'diag' / f'{arm}.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
    print(json.dumps(res)[:3000])


def ground_holes(out: Path, zip_path: Path):
    """Census (not part of the frozen decision): interior rings >= 4 m2 of a package Ground (cut-out presence)."""
    from shapely.geometry import Polygon
    from twinqa.scene import readback, _ground_xy_rings, _projected_union
    work = out / 'holes' / zip_path.stem
    work.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        name = next(n for n in z.namelist() if is_ground(n))
        (work / name).write_bytes(z.read(name))
    rb = readback(work / name)
    (work / name).unlink()
    meshes = [m for m in rb['meshes'] if not m['name'].upper().startswith('UCX_')]
    ground = _projected_union(_ground_xy_rings(meshes))
    holes = sorted((round(Polygon(h).area, 2), [round(v, 1) for v in Polygon(h).bounds])
                   for g in getattr(ground, 'geoms', [ground]) for h in g.interiors if Polygon(h).area >= 4.0)
    res = {'zip': str(zip_path), 'zip_sha256': sha(zip_path.read_bytes()), 'ground_area_m2': round(ground.area, 2),
           'ground_bounds': [round(v, 1) for v in ground.bounds], 'holes_ge_4m2': holes}
    (work / 'holes.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
    print(json.dumps(res)[:1500])


if __name__ == '__main__':
    cmd, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    if cmd == 'holes':
        ground_holes(out, Path(sys.argv[3]))
    elif cmd == 'diag':
        diag(out, sys.argv[3])
    elif cmd == 'prepare':
        prepare(out)
    elif cmd == 'pair':
        pair(out)
    elif cmd == 'measure':
        measure(out, float(sys.argv[3]), sys.argv[4].split(',') if len(sys.argv) > 4 else None)
    elif cmd == 'summarise':
        summarise(out)
    else:
        raise SystemExit(__doc__)
