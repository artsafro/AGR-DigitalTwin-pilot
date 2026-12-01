"""R233 harness: source plan dimensions as an independent real-size control (OBSERVE).

See ../autoresearch-delivery-package-r233.md (protocol frozen at b2cfdd5e before any c3 value).

prepare OUT    hash-check R229 arms (Drive), build K098/P03, write OUT/manifest.json
census OUT     3 rounds of c3 on the 48-ZIP clean corpus + every arm (budget 1800 s)
official OUT   3 rounds of official `agr validate --scene` on F1-F3 x {C,K2,K100,K098,P03} (budget 1200 s)
summarise OUT  OUT/result.json
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import statistics
import struct
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DRIVE = Path('G:/Мой диск/AGR-evidence')
R229 = ('ea1868e8b033acfcd66df10fd4306694780ea9fe', 'docs/research/autoresearch-delivery-package-r229/run.py')
R229_ARMS = DRIVE / '229-v002-scale-known-bad'
CORPUS = ('70f7d839daf1eb2db93c7e280ef44c73a784c3af', 'docs/research/autoresearch-delivery-package-r227/frozen.json')
NAMES = ('SM_Kpp_1.zip', '0000_Kpp_1.zip', 'SM_Nku_1.zip', '0000_Nku_1.zip')
SOURCE = {'Kpp_1': (27.660, 11.660), 'Nku_1': (6.058, 2.438)}
ARMS = ['C', 'R', 'U', 'L', 'G', 'K2', 'K100', 'K098', 'P03']
NEW = {'K098': 0.98, 'P03': 1.003}
BAD = ['U', 'L', 'G', 'K2', 'K100', 'K098']
OFFICIAL_ARMS = ['C', 'K2', 'K100', 'K098', 'P03']
STAGES = [f'V00{i}' for i in range(1, 8)]
ROUNDS = 3
NORMAL_MIN, GAP_M, DOMINANT = 0.99, 0.003, 0.25


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_blob(rev: str, path: str) -> bytes:
    return subprocess.check_output(['git', 'show', f'{rev}:{path}'], cwd=ROOT)


def load_r229(out: Path):
    path = out / 'r229_run.py'
    path.write_bytes(git_blob(*R229))
    spec = importlib.util.spec_from_file_location('r229_run', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['r229_run'] = mod
    spec.loader.exec_module(mod)
    mod.ROOT = ROOT
    return mod, mod.load_fbx(out)


def tol(src: float) -> float:
    return max(0.05, 0.005 * src)


# ---------------- c3 ----------------

def member_faces(M, F, data: bytes):
    """Yield (normal, area, centroid) per polygon of every render mesh, world metres."""
    doc = F.parse(data)
    usf = 100.0
    gs = next((n for n in doc['nodes'] if n.name == b'GlobalSettings'), None)
    up = None
    for p in (M.p_records(F, gs) if gs else []):
        key = F.string(p.props[0])
        if key == 'UnitScaleFactor':
            usf = struct.unpack('<d', p.props[4][1:9])[0]
        elif key == 'UpAxis':
            up = struct.unpack('<i', p.props[4][1:5])[0] if p.props[4][:1] == b'I' else None
    objs = M.objects(F, doc)
    geo_by_id = {struct.unpack('<q', g.props[0][1:9])[0]: g for g in objs.children if g.name == b'Geometry'}
    models = {struct.unpack('<q', m.props[0][1:9])[0]: m for m in objs.children if m.name == b'Model'}
    conns = next((n for n in doc['nodes'] if n.name == b'Connections'), None)
    owner = {}
    for c in (conns.children if conns else []):
        if F.string(c.props[0]) == 'OO':
            a = struct.unpack('<q', c.props[1][1:9])[0]
            b = struct.unpack('<q', c.props[2][1:9])[0]
            if a in geo_by_id and b in models:
                owner[a] = b
    faces = []
    for gid, mid in owner.items():
        m = models[mid]
        if M.model_name(F, m).upper().startswith('UCX_'):
            continue
        props = {F.string(p.props[0]): p for p in M.p_records(F, m)}
        gscale = M._vec(F, props['GeometricScaling']) if 'GeometricScaling' in props else (1, 1, 1)
        lscale = M._vec(F, props['Lcl Scaling']) if 'Lcl Scaling' in props else (1, 1, 1)
        rot = M._vec(F, props['Lcl Rotation']) if 'Lcl Rotation' in props else (0, 0, 0)
        trans = M._vec(F, props['Lcl Translation']) if 'Lcl Translation' in props else (0, 0, 0)
        geo = geo_by_id[gid]
        vn, pn = F.child(geo, b'Vertices'), F.child(geo, b'PolygonVertexIndex')
        if vn is None or pn is None:
            continue
        _, vals, _ = F.array(vn.props[0])
        _, pvi, _ = F.array(pn.props[0])
        pts = []
        for i in range(0, len(vals), 3):
            v = M._rot(tuple(vals[i + j] * gscale[j] * lscale[j] for j in range(3)), rot)
            pts.append(tuple((v[j] + trans[j]) * usf / 100.0 for j in range(3)))
        for poly in F.polygons(pvi):
            if len(poly) < 3:
                continue
            nx = ny = nz = 0.0
            cx = cy = cz = 0.0
            for k, idx in enumerate(poly):
                a, b = pts[idx], pts[poly[(k + 1) % len(poly)]]
                nx += (a[1] - b[1]) * (a[2] + b[2])
                ny += (a[2] - b[2]) * (a[0] + b[0])
                nz += (a[0] - b[0]) * (a[1] + b[1])
                cx += a[0]; cy += a[1]; cz += a[2]
            ln = math.sqrt(nx * nx + ny * ny + nz * nz)
            if ln <= 0:
                continue
            k = len(poly)
            faces.append(((nx / ln, ny / ln, nz / ln), ln / 2.0, (cx / k, cy / k, cz / k)))
    return faces, up, usf


def spans(faces):
    out = []
    for a in range(3):
        cand = sorted((c[a], area) for n, area, c in faces if abs(n[a]) >= NORMAL_MIN)
        planes, cur, last = [], [], None
        for coord, area in cand:
            if last is not None and coord - last > GAP_M:
                planes.append(cur)
                cur = []
            cur.append((coord, area))
            last = coord
        if cur:
            planes.append(cur)
        rows = [(sum(c * w for c, w in p) / sum(w for _, w in p), sum(w for _, w in p)) for p in planes
                if sum(w for _, w in p) > 0]
        if not rows:
            out.append(None)
            continue
        big = max(w for _, w in rows)
        dom = [c for c, w in rows if w >= DOMINANT * big]
        out.append(max(dom) - min(dom))
    return out


def judge(sp, src, up):
    s = sorted(src)
    res = {}
    for u in range(3):
        plan = [sp[a] for a in range(3) if a != u]
        if any(v is None for v in plan):
            res[u] = None
            continue
        plan = sorted(plan)
        res[u] = max(abs(p - q) - tol(q) for p, q in zip(plan, s))
    valid = {u: e for u, e in res.items() if e is not None}
    if not valid:
        return {'flag': None, 'best_up': None, 'excess_m': None, 'declared_up': up, 'declared_flag': None}
    best = min(valid, key=lambda k: valid[k])
    dec = valid.get(up) if up in (0, 1, 2) else None
    return {'flag': valid[best] > 0, 'best_up': best, 'excess_m': round(valid[best], 6), 'declared_up': up,
            'declared_excess_m': None if dec is None else round(dec, 6),
            'declared_flag': None if dec is None else dec > 0}


def object_of(name: str) -> str:
    return 'Kpp_1' if 'Kpp_1' in name else 'Nku_1'


def c3_zip(M, F, path: Path) -> dict:
    faces, ups = [], set()
    with zipfile.ZipFile(path) as z:
        members = M.main_fbx_members(z)
        for n in members:
            f, up, _ = member_faces(M, F, z.read(n))
            faces += f
            ups.add(up)
    sp = spans(faces)
    up = ups.pop() if len(ups) == 1 else None
    out = judge(sp, SOURCE[object_of(path.name)], up)
    out.update({'members': members, 'faces': len(faces), 'spans_m': [None if v is None else round(v, 6) for v in sp]})
    return out


# ---------------- steps ----------------

def prepare(out: Path):
    M, F = load_r229(out)
    r229 = json.loads((R229_ARMS / 'manifest.json').read_text(encoding='utf-8'))
    manifest = {'r229': R229, 'fixtures': {}, 'corpus': []}
    for fid, fx in r229['fixtures'].items():
        name = Path(fx['rel']).name
        rows = {}
        for arm, row in fx['arms'].items():
            raw = (R229_ARMS / 'fixtures' / fid / arm / name).read_bytes()
            assert sha(raw) == row['sha256'], (fid, arm)
            dst = out / 'fixtures' / fid / arm / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(raw)
            rows[arm] = {'sha256': row['sha256'], 'edit': row['edit'], 'max_stored_move_m': row['max_stored_move_m'],
                         'from': 'R229'}
        src = out / 'fixtures' / fid / 'C' / name
        with zipfile.ZipFile(src) as z:
            fbx = z.read(fx['member'])
        for arm, k in NEW.items():
            doc = F.parse(fbx)
            n, move = M.scale_vertices(F, doc, k)
            data = F.serialise(doc)
            dst = out / 'fixtures' / fid / arm / name
            M.rezip(src, dst, fx['member'], data)
            rows[arm] = {'sha256': sha(dst.read_bytes()), 'fbx_sha256': sha(data),
                         'edit': f'Vertices x{k:g} on {n} geometries', 'max_stored_move_m': move, 'from': 'R233'}
        manifest['fixtures'][fid] = {'rel': fx['rel'], 'profile': fx['profile'], 'member': fx['member'], 'arms': rows}
    frozen = json.loads(git_blob(*CORPUS))
    for r in frozen['rows']:
        if r['rel'].rsplit('/', 1)[-1] in NAMES:
            manifest['corpus'].append({'rel': r['rel'], 'sha256': r['sha256'], 'profile': r['profile'],
                                       'stratum': r['stratum']})
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    print(len(manifest['corpus']), {f: list(v['arms']) for f, v in manifest['fixtures'].items()})


def census(out: Path, budget: float = 1800.0):
    M, F = load_r229(out)
    man = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    start, status, rounds = time.monotonic(), 'complete', []
    try:
        for rnd in range(1, ROUNDS + 1):
            rows = {}
            items = [(f"corpus:{r['rel']}", DRIVE / r['rel'], r['sha256']) for r in man['corpus']]
            items += [(f'{fid}:{arm}', out / 'fixtures' / fid / arm / Path(fx['rel']).name, row['sha256'])
                      for fid, fx in man['fixtures'].items() for arm, row in fx['arms'].items()]
            for key, path, digest in items:
                if time.monotonic() - start > budget:
                    raise TimeoutError
                assert sha(path.read_bytes()) == digest, key
                t0 = time.monotonic()
                try:
                    rows[key] = c3_zip(M, F, path)
                except Exception as exc:  # recorded, never hidden
                    rows[key] = {'flag': None, 'error': repr(exc)}
                rows[key]['wall_s'] = round(time.monotonic() - t0, 3)
            rounds.append(rows)
            print('round', rnd, round(time.monotonic() - start, 1), flush=True)
    except TimeoutError:
        status = 'budget_stop'
    (out / 'census.json').write_text(json.dumps({'status': status, 'rounds': rounds,
                                                 'wall_s': round(time.monotonic() - start, 3)}, indent=1),
                                     encoding='utf-8')
    print(status)


def official(out: Path, budget: float = 1200.0):
    man = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
    start, status, log = time.monotonic(), 'complete', []
    try:
        for rnd in range(1, ROUNDS + 1):
            for fid, fx in man['fixtures'].items():
                for arm in OFFICIAL_ARMS:
                    left = budget - (time.monotonic() - start)
                    if left <= 0:
                        raise TimeoutError
                    path = out / 'fixtures' / fid / arm / Path(fx['rel']).name
                    assert sha(path.read_bytes()) == fx['arms'][arm]['sha256']
                    rep = out / 'runs' / f'r{rnd}' / f'{fid}_{arm}.json'
                    rep.parent.mkdir(parents=True, exist_ok=True)
                    t0 = time.monotonic()
                    argv = ['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(path), '--scene',
                            '--profile', fx['profile'], '--json']
                    with rep.open('wb') as so, rep.with_suffix('.err').open('wb') as se:
                        proc = subprocess.run(argv, cwd=ROOT, stdout=so, stderr=se, timeout=left, check=False)
                    log.append({'round': rnd, 'fixture': fid, 'arm': arm, 'rc': proc.returncode,
                                'wall_s': round(time.monotonic() - t0, 3)})
                    print(log[-1], flush=True)
    except (TimeoutError, subprocess.TimeoutExpired):
        status = 'budget_stop'
    (out / 'official_log.json').write_text(json.dumps({'head': head, 'status': status, 'runs': log,
                                                       'wall_s': round(time.monotonic() - start, 3)}, indent=1))
    print(status)


def stage_vector(rep: Path):
    try:
        d = json.loads(rep.read_text(encoding='utf-8'))
    except Exception:
        return None
    return {s['id']: s['status'] for s in d['stages'] if s['id'] in STAGES}


def diag(out: Path):
    """Post-hoc only (after the verdict): largest axis planes of a flagged vs a clean KPP1 lineage."""
    M, F = load_r229(out)
    picks = {'flagged_v004_vpm': out / 'fixtures' / 'F3' / 'C' / 'SM_Kpp_1.zip',
             'flagged_v008_vpm': DRIVE / '1371-kpp1-delivered/package-v008/SM_Kpp_1.zip',
             'clean_1423_r3_vpm': DRIVE / '1423-kpp1-build-manifest/r3/pkg-A/SM_Kpp_1.zip'}
    res = {}
    for key, path in picks.items():
        faces = []
        with zipfile.ZipFile(path) as z:
            for n in M.main_fbx_members(z):
                faces += member_faces(M, F, z.read(n))[0]
        axes = []
        for a in range(3):
            cand = sorted((c[a], area) for n, area, c in faces if abs(n[a]) >= NORMAL_MIN)
            planes, cur, last = [], [], None
            for coord, area in cand:
                if last is not None and coord - last > GAP_M:
                    planes.append(cur)
                    cur = []
                cur.append((coord, area))
                last = coord
            if cur:
                planes.append(cur)
            rows = sorted(((round(sum(c * w for c, w in p) / sum(w for _, w in p), 4), round(sum(w for _, w in p), 3))
                           for p in planes if sum(w for _, w in p) > 0), key=lambda r: -r[1])
            axes.append({'planes': len(rows), 'top8_coord_area': rows[:8],
                         'area_with_normal': round(sum(w for _, w in rows), 3)})
        res[key] = {'sha256': sha(path.read_bytes()), 'faces': len(faces), 'axes': axes}
    (out / 'diag.json').write_text(json.dumps(res, indent=1), encoding='utf-8')
    print(json.dumps(res, indent=None)[:4000])


def summarise(out: Path):
    man = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    cen = json.loads((out / 'census.json').read_text(encoding='utf-8'))
    rounds = cen['rounds']
    keys = list(rounds[0]) if rounds else []
    stable = {k: len({json.dumps({x: r[k].get(x) for x in ('flag', 'spans_m', 'excess_m')}, sort_keys=True)
                      for r in rounds}) == 1 for k in keys}
    first = rounds[0] if rounds else {}
    corpus = {k[7:]: first[k] for k in keys if k.startswith('corpus:')}
    arms = {k: first[k] for k in keys if not k.startswith('corpus:')}
    fa = sorted(k for k, v in corpus.items() if v.get('flag'))
    err = sorted(k for k, v in {**corpus, **arms}.items() if v.get('flag') is None)
    clean_cells = [f'{f}:{a}' for f in man['fixtures'] for a in ('C', 'R', 'P03')]
    bad_cells = [f'{f}:{a}' for f in man['fixtures'] for a in BAD]
    clean_flags = [c for c in clean_cells if arms.get(c, {}).get('flag')]
    bad_caught = [c for c in bad_cells if arms.get(c, {}).get('flag')]
    off = {}
    for fid in man['fixtures']:
        for arm in OFFICIAL_ARMS:
            vecs = [stage_vector(out / 'runs' / f'r{r}' / f'{fid}_{arm}.json') for r in range(1, ROUNDS + 1)]
            fails = [None if v is None else sum(1 for s in STAGES if v.get(s) == 'fail') for v in vecs]
            ok = [f for f in fails if f is not None]
            med = statistics.median(ok) if len(ok) == ROUNDS else None
            v1 = vecs[0] or {}
            c3 = arms.get(f'{fid}:{arm}', {}).get('flag')
            would = None if med is None else med + (1 if c3 and v1.get('V002') != 'fail' else 0)
            off[f'{fid}:{arm}'] = {'failed_v001_v007': fails, 'median': med, 'vector_r1': v1,
                                   'stable': len({json.dumps(v, sort_keys=True) for v in vecs}) == 1,
                                   'c3_flag': c3, 'would_be_median': would}
    confirmed = (cen['status'] == 'complete' and not err and not fa and not clean_flags
                 and len(bad_caught) == len(bad_cells))
    verdict = 'inconclusive' if (cen['status'] != 'complete' or err) else ('confirmed' if confirmed else 'refuted')
    res = {'protocol_commit': 'b2cfdd5e07335a6bf0a25ac555e1001765ccfe3c', 'census_status': cen['status'],
           'census_wall_s': cen['wall_s'], 'rounds': len(rounds), 'all_stable_3_rounds': all(stable.values()),
           'unstable': [k for k, v in stable.items() if not v],
           'corpus_n': len(corpus), 'corpus_false_alarms': fa, 'errors': err,
           'corpus': corpus, 'arms': arms, 'clean_cell_flags': clean_flags,
           'bad_caught': f'{len(bad_caught)}/{len(bad_cells)}',
           'bad_missed': [c for c in bad_cells if c not in bad_caught], 'official': off,
           'manifest_sha256': sha((out / 'manifest.json').read_bytes()), 'h233': verdict}
    (out / 'result.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: res[k] for k in ('h233', 'corpus_n', 'corpus_false_alarms', 'errors', 'clean_cell_flags',
                                         'bad_caught', 'bad_missed', 'all_stable_3_rounds', 'census_wall_s')},
                     indent=1, ensure_ascii=False))


if __name__ == '__main__':
    step, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    {'prepare': prepare, 'census': census, 'official': official, 'summarise': summarise, 'diag': diag}[step](out)
