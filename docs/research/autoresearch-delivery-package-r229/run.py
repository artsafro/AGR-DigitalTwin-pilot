"""R229 harness: V001-V007 vs known-bad scale controls (OBSERVE; see ../autoresearch-delivery-package-r229.md).

prepare OUT   hash-check fixtures, build arms C/R/U/L/G/K2/K100 under OUT/fixtures
validate OUT  3 rounds of official `agr validate --scene --profile P --json` on every arm (budget 1800 s)
census OUT    report-only size audit (c1 geometric transforms, c2 NPM/VPM extents) on the corpus + arms
summarise OUT result.json
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DRIVE = Path('G:/Мой диск/AGR-evidence')
FBX_TRI = ('9c7309d84cbbed68997ae906453c787cca187f21', 'docs/research/autoresearch-delivery-package-r217/fbx_tri.py',
           '4262ed4a3df1d284dfe52e5ba2a54a82145e89bcced071371b5d24f19db44047')
CORPUS = ('70f7d839daf1eb2db93c7e280ef44c73a784c3af', 'docs/research/autoresearch-delivery-package-r227/frozen.json')
FIXTURES = {
    'F1': ('1016-ac08-ucx/checker/SM_Nku_1.zip', 'f550a44f2da8a7a6d6bf3f3929e88d986b483ecb1db12dfedc483183ecf6a717', 'vpm'),
    'F2': ('1016-ac08-ucx/checker/0000_Nku_1.zip', '8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3', 'npm'),
    'F3': ('1278-kpp1-package/package-v004/SM_Kpp_1.zip', '6c6b03b4e12c942eda4bbae4d2a543efc6319f6af770da5a9854ac56e2a0947d', 'vpm'),
}
ARMS = ['C', 'R', 'U', 'L', 'G', 'K2', 'K100']
BAD = ['U', 'L', 'G', 'K2', 'K100']
STAGES = [f'V00{i}' for i in range(1, 8)]
BUDGET_S = 1800
ROUNDS = 3


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_fbx(out: Path):
    blob = subprocess.check_output(['git', 'show', f'{FBX_TRI[0]}:{FBX_TRI[1]}'], cwd=ROOT)
    assert sha(blob) == FBX_TRI[2], 'fbx_tri.py hash'
    path = out / 'fbx_tri.py'
    path.write_bytes(blob)
    spec = importlib.util.spec_from_file_location('r229_fbx_tri', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules['r229_fbx_tri'] = mod
    spec.loader.exec_module(mod)
    return mod


def s_prop(text: str) -> bytes:
    raw = text.encode()
    return b'S' + struct.pack('<I', len(raw)) + raw


def d_prop(value: float) -> bytes:
    return b'D' + struct.pack('<d', value)


def objects(F, doc):
    return next(n for n in doc['nodes'] if n.name == b'Objects')


def model_name(F, m):
    return (F.string(m.props[1]) or '').split('\x00\x01')[0]


def main_model(F, doc):
    for m in objects(F, doc).children:
        if m.name == b'Model' and F.string(m.props[2]) == 'Mesh' and not model_name(F, m).upper().startswith('UCX_'):
            return m
    raise ValueError('no render Mesh model')


def p_records(F, node):
    p70 = F.child(node, b'Properties70')
    return p70.children if p70 else []


def set_vec(F, model, key, kind, value):
    p70 = F.child(model, b'Properties70')
    if p70 is None:
        p70 = F.Node(b'Properties70', [])
        model.children.insert(0, p70)
    head = {'Lcl Scaling': [s_prop('Lcl Scaling'), s_prop('Lcl Scaling'), s_prop(''), s_prop('A')],
            'GeometricScaling': [s_prop('GeometricScaling'), s_prop('Vector3D'), s_prop('Vector'), s_prop('')]}[key]
    assert not any(F.string(p.props[0]) == key for p in p70.children), f'{key} already present'
    p70.children.append(F.Node(b'P', head + [d_prop(v) for v in value]))


def set_unit(F, doc, value):
    gs = next(n for n in doc['nodes'] if n.name == b'GlobalSettings')
    hits = 0
    for p in p_records(F, gs):
        if F.string(p.props[0]) == 'UnitScaleFactor':
            assert p.props[4][:1] == b'D'
            p.props[4] = d_prop(value)
            hits += 1
    assert hits == 1


def scale_vertices(F, doc, k):
    moved = 0.0
    n = 0
    for geo in F.geometries(doc):
        vn = F.child(geo, b'Vertices')
        if vn is None:
            continue
        code, vals, enc = F.array(vn.props[0])
        moved = max([moved] + [abs(v) * abs(k - 1) for v in vals])
        vn.props[0] = F.pack_array(code, [v * k for v in vals], enc)
        n += 1
    return n, moved


def rezip(src: Path, dst: Path, member: str, data: bytes | None):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w') as zout:
        for info in zin.infolist():
            body = data if (data is not None and info.filename == member) else zin.read(info.filename)
            zout.writestr(info, body, compress_type=info.compress_type)


def prepare(out: Path):
    F = load_fbx(out)
    manifest = {'fbx_tri': FBX_TRI, 'fixtures': {}}
    for fid, (rel, digest, profile) in FIXTURES.items():
        src = DRIVE / rel
        raw = src.read_bytes()
        assert sha(raw) == digest, f'{fid} hash'
        name = src.name
        base = out / 'fixtures' / fid
        (base / 'C').mkdir(parents=True, exist_ok=True)
        (base / 'C' / name).write_bytes(raw)
        with zipfile.ZipFile(src) as z:
            member = next(n for n in z.namelist() if n.lower().endswith('.fbx'))
            fbx = z.read(member)
        assert F.serialise(F.parse(fbx)) == fbx, f'{fid} roundtrip'
        rows = {'C': {'sha256': digest, 'edit': None, 'max_stored_move_m': 0.0}}
        for arm in ARMS[1:]:
            doc = F.parse(fbx)
            edit, move = None, 0.0
            if arm == 'U':
                set_unit(F, doc, 1.0)
                edit = 'UnitScaleFactor 1'
            elif arm in ('L', 'G'):
                m = main_model(F, doc)
                key = 'Lcl Scaling' if arm == 'L' else 'GeometricScaling'
                set_vec(F, m, key, None, (1.02, 1.02, 1.02))
                edit = f'{key} 1.02 on {model_name(F, m)}'
            elif arm in ('K2', 'K100'):
                k = 1.02 if arm == 'K2' else 100.0
                n, move = scale_vertices(F, doc, k)
                edit = f'Vertices x{k:g} on {n} geometries'
            data = F.serialise(doc)
            if arm == 'R':
                assert data == fbx
            dst = base / arm / name
            rezip(src, dst, member, data)
            rows[arm] = {'sha256': sha(dst.read_bytes()), 'fbx_sha256': sha(data), 'edit': edit,
                         'max_stored_move_m': move}
        manifest['fixtures'][fid] = {'rel': rel, 'profile': profile, 'member': member, 'arms': rows}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    print(json.dumps({f: {a: r['edit'] for a, r in v['arms'].items()} for f, v in manifest['fixtures'].items()}, indent=1))


def validate(out: Path):
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
    start = time.monotonic()
    log = []
    status = 'complete'
    try:
        for rnd in range(1, ROUNDS + 1):
            for fid, fx in manifest['fixtures'].items():
                for arm in ARMS:
                    left = BUDGET_S - (time.monotonic() - start)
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
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip() == head
    (out / 'validate_log.json').write_text(json.dumps({'head': head, 'status': status, 'runs': log,
                                                       'wall_s': round(time.monotonic() - start, 3)}, indent=1))
    print(status)


# ---------------- report-only size audit (candidate) ----------------

def _vec(F, p):
    return tuple(struct.unpack('<d', x[1:9])[0] if x[:1] == b'D' else float(struct.unpack('<f', x[1:5])[0])
                 for x in p.props[4:7])


def _rot(v, deg):
    x, y, z = v
    rx, ry, rz = (math.radians(a) for a in deg)
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return x, y, z


def fbx_size(F, data: bytes) -> dict:
    """Render-mesh extents in metres (flat hierarchy) + non-identity geometric transforms."""
    doc = F.parse(data)
    usf = 100.0
    gs = next((n for n in doc['nodes'] if n.name == b'GlobalSettings'), None)
    for p in (p_records(F, gs) if gs else []):
        if F.string(p.props[0]) == 'UnitScaleFactor':
            usf = struct.unpack('<d', p.props[4][1:9])[0]
    objs = objects(F, doc)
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
    geometric = []
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for gid, mid in owner.items():
        m = models[mid]
        name = model_name(F, m)
        props = {F.string(p.props[0]): p for p in p_records(F, m)}
        gscale = _vec(F, props['GeometricScaling']) if 'GeometricScaling' in props else (1, 1, 1)
        for key, ident in (('GeometricTranslation', (0, 0, 0)), ('GeometricRotation', (0, 0, 0)),
                           ('GeometricScaling', (1, 1, 1))):
            if key in props and any(abs(a - b) > 1e-9 for a, b in zip(_vec(F, props[key]), ident)):
                geometric.append(f'{name} {key}')
        if name.upper().startswith('UCX_'):
            continue
        lscale = _vec(F, props['Lcl Scaling']) if 'Lcl Scaling' in props else (1, 1, 1)
        rot = _vec(F, props['Lcl Rotation']) if 'Lcl Rotation' in props else (0, 0, 0)
        trans = _vec(F, props['Lcl Translation']) if 'Lcl Translation' in props else (0, 0, 0)
        vn = F.child(geo_by_id[gid], b'Vertices')
        if vn is None:
            continue
        _, vals, _ = F.array(vn.props[0])
        for i in range(0, len(vals), 3):
            v = tuple(vals[i + j] * gscale[j] * lscale[j] for j in range(3))
            v = _rot(v, rot)
            for j in range(3):
                w = (v[j] + trans[j]) * usf / 100.0
                lo[j] = min(lo[j], w)
                hi[j] = max(hi[j], w)
    ext = [hi[j] - lo[j] for j in range(3)] if lo[0] < math.inf else None
    return {'unit_scale_factor': usf, 'extent_m': ext, 'geometric': geometric}


def main_fbx_members(z: zipfile.ZipFile):
    names = [n for n in z.namelist() if n.lower().endswith('.fbx')]
    return [n for n in names if 'ground' not in n.lower() and '_light' not in n.lower()]


def zip_size(F, path: Path) -> dict:
    with zipfile.ZipFile(path) as z:
        members = main_fbx_members(z)
        rows = {n: fbx_size(F, z.read(n)) for n in members}
    ext = None
    for r in rows.values():
        if r['extent_m']:
            ext = r['extent_m'] if ext is None else [max(a, b) for a, b in zip(ext, r['extent_m'])]
    return {'members': rows, 'extent_m': ext, 'geometric': sum((r['geometric'] for r in rows.values()), [])}


def c2_flag(a, b):
    """Any axis differing by more than both 0.05 m and 1 % (frozen)."""
    if a is None or b is None:
        return None
    return any(abs(x - y) > 0.05 and abs(x - y) > 0.01 * max(abs(x), abs(y)) for x, y in zip(a, b))


def object_token(name: str) -> str:
    stem = Path(name).stem
    for pre in ('0000_', 'SM_'):
        if stem.startswith(pre):
            stem = stem[len(pre):]
    return stem.split('-')[0]


def census(out: Path):
    F = load_fbx(out)
    frozen = json.loads(subprocess.check_output(['git', 'show', f'{CORPUS[0]}:{CORPUS[1]}'], cwd=ROOT))
    rows = [r for r in frozen['rows'] if 'sokolniki' not in r['rel'].lower()]
    t0 = time.monotonic()
    sizes = {}
    for r in rows:
        if time.monotonic() - t0 > 900:
            raise SystemExit('census budget_stop')
        p = DRIVE / r['rel']
        try:
            data = p.read_bytes()
            assert sha(data) == r['sha256']
            sizes[r['rel']] = dict(zip_size(F, p), profile=r['profile'], stratum=r['stratum'])
        except Exception as exc:  # recorded, never silently dropped
            sizes[r['rel']] = {'error': f'{type(exc).__name__}: {exc}'[:200], 'profile': r['profile'],
                               'stratum': r['stratum']}
    pairs = []
    by_dir = {}
    for rel, s in sizes.items():
        by_dir.setdefault((str(Path(rel).parent), object_token(Path(rel).name)), {}).setdefault(s['profile'], []).append(rel)
    for (d, tok), prof in sorted(by_dir.items()):
        for n in prof.get('npm', []):
            for v in prof.get('vpm', []):
                a, b = sizes[n].get('extent_m'), sizes[v].get('extent_m')
                pairs.append({'dir': d, 'object': tok, 'npm': n, 'vpm': v, 'npm_extent': a, 'vpm_extent': b,
                              'stratum': [sizes[n]['stratum'], sizes[v]['stratum']],
                              'max_abs_diff_m': None if not (a and b) else max(abs(x - y) for x, y in zip(a, b)),
                              'flag': c2_flag(a, b)})
    geometric = {rel: s['geometric'] for rel, s in sizes.items() if s.get('geometric')}
    # arms
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    arms = {}
    for fid, fx in manifest['fixtures'].items():
        for arm in ARMS:
            arms[f'{fid}_{arm}'] = zip_size(F, out / 'fixtures' / fid / arm / Path(fx['rel']).name)
    sibling = {'F1': 'F2', 'F2': 'F1', 'F3': None}
    kpp_npm = DRIVE / '1278-kpp1-package/package-v004/0000_Kpp_1.zip'
    kpp_npm_ext = zip_size(F, kpp_npm)['extent_m']
    arm_flags = {}
    for fid in FIXTURES:
        ref = arms[f'{sibling[fid]}_C']['extent_m'] if sibling[fid] else kpp_npm_ext
        for arm in ARMS:
            s = arms[f'{fid}_{arm}']
            arm_flags[f'{fid}_{arm}'] = {'c1': bool(s['geometric']), 'c2': c2_flag(s['extent_m'], ref),
                                         'extent_m': s['extent_m'], 'reference_extent_m': ref}
    res = {'corpus_rows': len(rows), 'errors': {k: v['error'] for k, v in sizes.items() if 'error' in v},
           'pairs': pairs, 'geometric_in_corpus': geometric, 'arm_flags': arm_flags,
           'kpp1_npm_reference': {'rel': '1278-kpp1-package/package-v004/0000_Kpp_1.zip',
                                  'sha256': sha(kpp_npm.read_bytes())},
           'wall_s': round(time.monotonic() - t0, 3)}
    (out / 'census.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({'pairs': len(pairs), 'pairs_flagged': sum(1 for p in pairs if p['flag']),
                      'pairs_unmeasured': sum(1 for p in pairs if p['flag'] is None),
                      'geometric_files': len(geometric), 'errors': len(res['errors']),
                      'arm_flags': {k: (v['c1'], v['c2']) for k, v in arm_flags.items()}}, indent=1))


def stage_vector(rep: Path):
    try:
        d = json.loads(rep.read_text(encoding='utf-8'))
    except Exception:
        return None, None
    st = {s['id']: s['status'] for s in d['stages'] if s['id'] in STAGES}
    fx = {}
    for s in d['stages']:
        if s['id'] in STAGES:
            for i, f in enumerate(s.get('findings', [])):
                fx[f"{s['id']}|{f.get('name')}|{i}"] = f.get('status')
    return st, fx


def summarise(out: Path):
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    cells = {}
    for fid in manifest['fixtures']:
        for arm in ARMS:
            per = [stage_vector(out / 'runs' / f'r{k}' / f'{fid}_{arm}.json') for k in range(1, ROUNDS + 1)]
            cells[(fid, arm)] = per
    res = {'cells': {}, 'M_missed': 0, 'caught': 0, 'unmeasured': 0}
    for fid in manifest['fixtures']:
        base = cells[(fid, 'C')]
        for arm in ARMS:
            per = cells[(fid, arm)]
            outcomes = []
            for k in range(ROUNDS):
                if per[k][0] is None or base[k][0] is None:
                    outcomes.append('unmeasured')
                    continue
                changed_st = {s: [base[k][0].get(s), per[k][0].get(s)] for s in STAGES
                              if base[k][0].get(s) != per[k][0].get(s)}
                outcomes.append('missed' if not changed_st else 'caught')
            changed_findings = {}
            if per[0][1] and base[0][1]:
                changed_findings = {f: [base[0][1].get(f), per[0][1].get(f)] for f in set(base[0][1]) | set(per[0][1])
                                    if base[0][1].get(f) != per[0][1].get(f)}
            stable = len(set(json.dumps(p[0], sort_keys=True) for p in per)) == 1
            med = sorted(outcomes)[1] if len(outcomes) == 3 else 'unmeasured'
            res['cells'][f'{fid}_{arm}'] = {'outcomes': outcomes, 'median': med, 'stable_stage_vector': stable,
                                            'statuses_r1': per[0][0], 'changed_findings_r1': changed_findings,
                                            'failed_V001_V007': [sum(1 for s in (p[0] or {}).values() if s == 'fail')
                                                                 for p in per]}
            if arm in BAD:
                if med == 'missed':
                    res['M_missed'] += 1
                elif med == 'caught':
                    res['caught'] += 1
                else:
                    res['unmeasured'] += 1
    (out / 'result.json').write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps({k: v for k, v in res.items() if k != 'cells'}))
    for k, v in res['cells'].items():
        print(k, v['median'], v['outcomes'], v['failed_V001_V007'], 'stable' if v['stable_stage_vector'] else 'UNSTABLE',
              {f: s for f, s in v['changed_findings_r1'].items()})


if __name__ == '__main__':
    cmd, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    {'prepare': prepare, 'validate': validate, 'census': census, 'summarise': summarise}[cmd](out)
