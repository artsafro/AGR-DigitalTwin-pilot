"""#217 official series: T original vs T + fbx_tri step, NPM control; geometry parity vs #1016 Max re-export.

uv run --offline --locked python docs/research/autoresearch-delivery-package-r217/run.py NEW_EMPTY_DIR
"""
from __future__ import annotations

import hashlib, json, math, shutil, statistics, subprocess, sys, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import fbx_tri as F  # noqa: E402

EV = Path('G:/Мой диск/AGR-evidence')
T = (EV / '559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip', '2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb')
R = (EV / '1016-ac08-ucx/package-vpm/SM_Nku_1.zip', 'f550a44f2da8a7a6d6bf3f3929e88d986b483ecb1db12dfedc483183ecf6a717')
C = (EV / '559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip', '8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3')
HULL = 'UCX_SM_Nku_1_Main_001'
SCOPE = [f'V00{i}' for i in range(1, 8)]
CAP = 1500.0


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pinned(src):
    path, digest = src
    if sha(path) != digest:
        raise ValueError(f'hash mismatch {path}')
    return path


def rezip(src, dst, member, data):
    """Copy every member byte for byte (same order, names, compression) replacing one member's bytes."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w') as zout:
        for info in zin.infolist():
            payload = data if info.filename == member else zin.read(info)
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type, zi.external_attr = info.compress_type, info.external_attr
            zout.writestr(zi, payload)


def mesh(data):
    doc = F.parse(data)
    out = {}
    for g in F.geometries(doc):
        _, v, _ = F.array(F.child(g, b'Vertices').props[0])
        _, pvi, _ = F.array(F.child(g, b'PolygonVertexIndex').props[0])
        out[F.geometry_name(g)] = ([tuple(v[i:i + 3]) for i in range(0, len(v), 3)], F.polygons(pvi), g)
    return out


def area_volume(points, polys):
    area = vol = 0.0
    for p in polys:
        a = points[p[0]]
        for j in range(1, len(p) - 1):
            b, c = points[p[j]], points[p[j + 1]]
            u = [b[k] - a[k] for k in range(3)]
            w = [c[k] - a[k] for k in range(3)]
            cr = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
            area += 0.5 * math.sqrt(sum(x * x for x in cr))
            vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                    + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
    return area, vol


def tri_set(points, polys, nd=6):
    return {frozenset(tuple(round(x, nd) for x in points[i]) for i in t) for t in polys}


def geo_props(g):
    return {c.name.decode(): hashlib.sha256(b''.join(c.props) + repr([hashlib.sha256(b''.join(x.props)).hexdigest()
                                                                     for x in c.children]).encode()).hexdigest()
            for c in g.children}


def call(argv, stem, deadline):
    t = time.monotonic()
    left = deadline - t
    if left <= 0:
        raise TimeoutError('budget')
    with open(f'{stem}.json', 'wb') as so, open(f'{stem}.err', 'wb') as se:
        code = subprocess.run(argv, cwd=ROOT, stdout=so, stderr=se, timeout=left).returncode
    return code, json.loads(Path(f'{stem}.json').read_text(encoding='utf-8')), round(time.monotonic() - t, 3)


def summarise(report):
    states = {s['id']: s['status'] for s in report['stages'] if s['id'] in SCOPE}
    v3 = next(s for s in report['stages'] if s['id'] == 'V003')
    tri = [f for f in v3['findings'] if f['name'] == 'triangulated']
    failing = sorted((s['id'], f['name']) for s in report['stages'] if s['id'] in SCOPE
                     for f in s['findings'] if f['status'] == 'fail')
    return {'states': states, 'failed': list(states.values()).count('fail'),
            'triangulated': tri[0]['status'] if tri else 'absent', 'failing_findings': failing,
            'V004': [s['findings'] for s in report['stages'] if s['id'] == 'V004'],
            'V010': [s['findings'] for s in report['stages'] if s['id'] == 'V010']}


def main(out):
    t0 = time.monotonic()
    out.mkdir(parents=True, exist_ok=False)
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
    t_zip, r_zip, c_zip = pinned(T), pinned(R), pinned(C)
    member = 'SM_Nku_1.fbx'
    orig = zipfile.ZipFile(t_zip).read(member)
    fixed, reps = F.triangulate(orig, only=lambda n: n.startswith('UCX_'))
    arms = {}
    for label, src in (('orig', t_zip), ('fixed', None), ('control', c_zip)):
        d = out / 'inputs' / label
        d.mkdir(parents=True)
        dst = d / (Path(src).name if src else t_zip.name)
        if src:
            shutil.copyfile(src, dst)
        else:
            rezip(t_zip, dst, member, fixed)
        arms[label] = dst
    # --- geometry evidence (no validator) ---
    mo, mf, mr = mesh(orig), mesh(fixed), mesh(zipfile.ZipFile(r_zip).read(member))
    geom = {'step_reports': reps, 'fixed_fbx_sha256': hashlib.sha256(fixed).hexdigest(),
            'fixed_zip_sha256': sha(arms['fixed'])}
    for name in mo:
        po, pf = mo[name], mf[name]
        same_vertices = po[0] == pf[0]
        a0, v0 = area_volume(po[0], po[1])
        a1, v1 = area_volume(pf[0], pf[1])
        changed = sorted(k for k, h in geo_props(po[2]).items() if geo_props(pf[2]).get(k) != h)
        geom[name] = {'vertices_identical': same_vertices, 'max_vertex_move_m': 0.0 if same_vertices else None,
                      'area_before_after': [a0, a1], 'volume_before_after': [v0, v1],
                      'degrees_after': sorted({len(p) for p in pf[1]}), 'changed_children': changed}
    rname = next(n for n in mr if n.startswith('UCX_'))
    pr = mr[rname]
    ar, vr = area_volume(pr[0], pr[1])
    ours, maxs = tri_set(mf[HULL][0], mf[HULL][1]), tri_set(pr[0], pr[1])
    geom['reference_1016'] = {'name': rname, 'triangles': len(pr[1]), 'area': ar, 'volume': vr,
                              'same_triangle_set': ours == maxs, 'shared_triangles': len(ours & maxs),
                              'vertex_set_equal': {tuple(round(x, 6) for x in p) for p in pr[0]}
                              == {tuple(round(x, 6) for x in p) for p in mf[HULL][0]}}
    png_same = all(zipfile.ZipFile(t_zip).read(n) == zipfile.ZipFile(arms['fixed']).read(n)
                   for n in zipfile.ZipFile(t_zip).namelist() if n != member)
    geom['other_members_identical'] = png_same
    (out / 'geometry.json').write_text(json.dumps(geom, indent=1, default=str), encoding='utf-8')
    # --- archive_diff (existing tool) ---
    with open(out / 'archive_diff.txt', 'wb') as fh:
        geom_diff_code = subprocess.run([sys.executable, 'tools/qa/archive_diff.py', str(arms['orig']), str(arms['fixed']),
                                         '--expect-changed', f'{HULL}:geometry'], cwd=ROOT, stdout=fh,
                                        stderr=subprocess.STDOUT).returncode
    # --- official series ---
    deadline = time.monotonic() + CAP
    rounds, status = [], 'complete'
    try:
        for i in range(1, 4):
            folder = out / f'round-{i}'
            folder.mkdir()
            row = {}
            for label, profile in (('orig', 'vpm'), ('fixed', 'vpm'), ('control', 'npm')):
                code, rep, secs = call(['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(arms[label]),
                                        '--scene', '--profile', profile, '--json'], folder / label, deadline)
                row[label] = summarise(rep) | {'exit': code, 'seconds': secs,
                                               'target_sha256': rep.get('target_sha256')}
            rounds.append(row)
    except TimeoutError:
        status = 'budget_stop'
    for label in arms:
        if label != 'fixed' and sha(arms[label]) != {'orig': T, 'control': C}[label][1]:
            raise ValueError(f'{label} copy changed')
    pinned(T), pinned(R), pinned(C)
    fails = {k: [r[k]['failed'] for r in rounds] for k in ('orig', 'fixed', 'control')}
    result = {
        'head': head, 'status': status, 'rounds_done': len(rounds), 'archive_diff_exit': geom_diff_code,
        'failed_per_round': fails,
        'median': {k: statistics.median(v) if len(v) == 3 else None for k, v in fails.items()},
        'paired_delta_fixed_minus_orig': [b - a for a, b in zip(fails['orig'], fails['fixed'])],
        'triangulated': {k: [r[k]['triangulated'] for r in rounds] for k in ('orig', 'fixed', 'control')},
        'failing_findings': {k: [r[k]['failing_findings'] for r in rounds] for k in ('orig', 'fixed', 'control')},
        'V004_identical': all(r['orig']['V004'] == r['fixed']['V004'] for r in rounds),
        'V010_identical': all(r['orig']['V010'] == r['fixed']['V010'] for r in rounds),
        'stable': len({json.dumps({k: (x[k]['states'], x[k]['failing_findings']) for k in x}, sort_keys=True)
                       for x in rounds}) == 1,
        'validator_seconds': {k: [r[k]['seconds'] for r in rounds] for k in ('orig', 'fixed', 'control')},
        'wall_seconds': round(time.monotonic() - t0, 3),
    }
    (out / 'rounds.json').write_text(json.dumps(rounds, indent=1, default=str), encoding='utf-8')
    (out / 'result.json').write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps(result | {'geometry': {k: v for k, v in geom.items() if k != 'step_reports'}}, indent=1,
                     default=str)[:6000])


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
