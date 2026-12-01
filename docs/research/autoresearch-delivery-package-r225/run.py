"""#225: 3ds Max 2024 FBX importer read of the #217 UCX triangulation (OBSERVE, copies only).

uv run --offline --locked python docs/research/autoresearch-delivery-package-r225/run.py prepare OUT
uv run --offline --locked python docs/research/autoresearch-delivery-package-r225/run.py max OUT 1   (2, 3)
uv run --offline --locked python docs/research/autoresearch-delivery-package-r225/run.py official OUT
uv run --offline --locked python docs/research/autoresearch-delivery-package-r225/run.py analyse OUT
OUT must be an ASCII path (Max batch input); the Drive inputs are SHA-256-pinned below.
"""
from __future__ import annotations

import collections, hashlib, json, os, statistics, subprocess, sys, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import fbx_tri as F  # noqa: E402

FBX_TRI_SHA = '4262ed4a3df1d284dfe52e5ba2a54a82145e89bcced071371b5d24f19db44047'  # #217 blob @9c7309d8
EV = Path('G:/Мой диск/AGR-evidence')
CASES = {  # key: (original ZIP, sha256, #217 fixed ZIP on Drive, sha256)
    'AC08': ('559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip',
             '2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb',
             '217-fbx-ngon-triangulation/series/inputs/fixed/SM_Nku_1.zip',
             '64bd0c911fc8c412ae3d128813d9b4d1a5f36dc7d3ab4bba14af0c65ddaff3af'),
    'AC04': ('tec26-oks/AC04/build-v003/packages/SM_Los_1.zip',
             '805b51a6a5986f500307b90aea27133db72ef3ff73f0ae48ce1c68b38635af6e',
             '217-fbx-ngon-triangulation/posthoc/AC04/inputs/fixed/SM_Los_1.zip',
             '54ff222a07221df7711b3838cb7b1122d55412b76081fce30491032a3568843c'),
    'AC05': ('562-tec26-oks-ac05-build-v004/package-vpm/SM_Bmpp_1.zip',
             'e3b623086ee7aacf1dc0068a06ae2332b0535c08eee0b6940471edf61fede8c5',
             '217-fbx-ngon-triangulation/posthoc/AC05/inputs/fixed/SM_Bmpp_1.zip',
             '18ed0fcdf6c615eb3ca0bb1a09dd1b84b6d666684597ffc869e3cb71d1dc873c'),
    'AC07': ('tec26-oks/AC07/build-v006/SM_Prg_2.zip',
             'f580890261004a0a3955d3b8ceea146ed2bfd7e823ff6a74e1dcae047393f986',
             '217-fbx-ngon-triangulation/posthoc/AC07/inputs/fixed/SM_Prg_2.zip',
             'bcdc0a25462aab4cee998c508895a26360508fcc42ee0096eaed170d4bcaad59'),
}
DCC = 'C:/Users/artsafro/hermes_kanban/scripts/dcc_batch.py'
SCOPE = [f'V00{i}' for i in range(1, 8)]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pinned(rel, digest):
    data = (EV / rel).read_bytes()
    if sha(data) != digest:
        raise ValueError(f'hash mismatch {rel}')
    return data


def rezip(src, dst, member, data):
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w') as zout:
        for info in zin.infolist():
            payload = data if info.filename == member else zin.read(info)
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type, zi.external_attr = info.compress_type, info.external_attr
            zout.writestr(zi, payload)


def geo_by_name(doc):
    return {F.geometry_name(g): g for g in F.geometries(doc)}


def polys_of(geo):
    return F.polygons(F.array(F.child(geo, b'PolygonVertexIndex').props[0])[1])


def witness(fixed: bytes, node: str, kind: str):
    """Known-bad copy: first triangle of `node` gets reversed winding (K1) or a re-pointed corner (K2)."""
    doc = F.parse(fixed)
    geo = geo_by_name(doc)[node]
    pnode = F.child(geo, b'PolygonVertexIndex')
    code, pvi, enc = F.array(pnode.props[0])
    a, b, c = pvi[0], pvi[1], ~pvi[2]
    if kind == 'K1':
        pvi[0:3] = [c, b, ~a]
    else:
        n = len(F.array(F.child(geo, b'Vertices').props[0])[1]) // 3
        d = next(i for i in range(n) if i not in (a, b, c))
        pvi[0:3] = [a, b, ~d]
    pnode.props[0] = F.pack_array(code, pvi, enc)
    return F.serialise(doc), {'node': node, 'kind': kind, 'triangle_before': [a, b, c], 'triangle_after': F.polygons(pvi[0:3])[0]}


def prepare(out: Path):
    if sha((HERE / 'fbx_tri.py').read_bytes()) != FBX_TRI_SHA:
        raise ValueError('fbx_tri.py is not the #217 blob')
    out.mkdir(parents=True, exist_ok=False)
    meta, jobs = {'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()}, []
    for key, (rel, h, frel, fh) in CASES.items():
        src = EV / rel
        orig_zip = pinned(rel, h)
        zf = zipfile.ZipFile(src)
        member = next(n for n in zf.namelist() if n.lower().endswith('.fbx') and not n.lower().endswith('_light.fbx'))
        orig = zf.read(member)
        fixed, reps = F.triangulate(orig, only=lambda n: n.startswith('UCX_'))
        changed = [r['geometry'] for r in reps if r['action'] == 'triangulated']
        d = out / key
        d.mkdir()
        (d / 'O.fbx').write_bytes(orig)
        (d / 'X.fbx').write_bytes(fixed)
        (d / 'zip').mkdir()
        (d / 'zip' / 'O').mkdir()
        (d / 'zip' / 'X').mkdir()
        (d / 'zip' / 'O' / src.name).write_bytes(orig_zip)
        rezip(src, d / 'zip' / 'X' / src.name, member, fixed)
        xzip = (d / 'zip' / 'X' / src.name).read_bytes()
        row = {'zip': rel, 'zip_sha256': h, 'member': member, 'O_fbx_sha256': sha(orig), 'X_fbx_sha256': sha(fixed),
               'X_zip_sha256': sha(xzip), 'X_zip_equals_217_drive': sha(xzip) == fh and sha(pinned(frel, fh)) == fh,
               'changed_nodes': changed, 'reports': reps}
        labels = ['O', 'X']
        if key == 'AC08':
            for kind in ('K1', 'K2'):
                kb, info = witness(fixed, changed[0], kind)
                (d / f'{kind}.fbx').write_bytes(kb)
                row[kind] = info | {'sha256': sha(kb)}
                labels.append(kind)
        for lab in labels:
            jobs.append(f'{key}_{lab}|{(d / f"{lab}.fbx").as_posix()}')
        meta[key] = row
    (out / 'jobs.txt').write_text('\n'.join(jobs) + '\n', encoding='ascii')
    (out / 'prepare.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    print(json.dumps({k: (v if k == 'head' else {x: v[x] for x in ('changed_nodes', 'X_zip_equals_217_drive')})
                      for k, v in meta.items()}, indent=1))


def run_max(out: Path, n: int):
    rd = out / f'max-{n}'
    rd.mkdir(exist_ok=False)
    (rd / 'jobs.txt').write_bytes((out / 'jobs.txt').read_bytes())
    env = dict(os.environ, AR225_OUT=rd.as_posix())
    t = time.monotonic()
    p = subprocess.run([sys.executable, DCC, 'max', '--version', '2024', '--file', str(HERE / 'dump.ms'),
                        '--timeout', '1800', '--wait', '600', '--card', 't_4473d1bc', '--out', str(rd / 'max.log')],
                       env=env, capture_output=True)
    (rd / 'dcc.json').write_bytes(p.stdout)
    print(p.returncode, round(time.monotonic() - t, 1), p.stdout[-600:].decode('utf-8', 'replace'))


def official(out: Path):
    rounds, t0 = [], time.monotonic()
    for i in range(1, 4):
        row = {}
        for key in CASES:
            for lab in ('O', 'X'):
                z = next((out / key / 'zip' / lab).glob('*.zip'))
                t = time.monotonic()
                p = subprocess.run(['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(z), '--scene',
                                    '--profile', 'vpm', '--json'], cwd=ROOT, capture_output=True, timeout=900)
                rep = json.loads(p.stdout)
                failing = sorted((s['id'], f['name']) for s in rep['stages'] if s['id'] in SCOPE
                                 for f in s['findings'] if f['status'] == 'fail')
                states = {s['id']: s['status'] for s in rep['stages'] if s['id'] in SCOPE}
                row[f'{key}_{lab}'] = {'failed': list(states.values()).count('fail'), 'states': states,
                                       'failing': failing, 'sec': round(time.monotonic() - t, 3), 'exit': p.returncode}
        rounds.append(row)
    for key, (rel, h, _, _) in CASES.items():
        if sha(next((out / key / 'zip' / 'O').glob('*.zip')).read_bytes()) != h:
            raise ValueError(f'{key} O copy changed')
    (out / 'official.json').write_text(json.dumps({'rounds': rounds, 'wall_sec': round(time.monotonic() - t0, 3)},
                                                  indent=1), encoding='utf-8')
    for k in rounds[0]:
        print(k, [r[k]['failed'] for r in rounds], rounds[0][k]['failing'])


def load_dump(path: Path):
    nodes, cur = {}, None
    for ln in path.read_text(encoding='utf-8', errors='replace').splitlines():
        tag, _, rest = ln.partition(' ')
        if tag == 'N':
            name, _, cls = rest.rpartition('|')
            cur = nodes[name] = {'cls': cls, 'P': None, 'v': [], 'f': [], 't': [], 'raw': []}
        elif cur is None:
            continue
        else:
            cur['raw'].append(ln)
            if tag == 'P':
                cur['P'] = rest.split()
            elif tag == 'v':
                cur['v'].append(tuple(float(x) for x in rest.split()))
            elif tag == 'f':
                a, b, c, m = (int(x) for x in rest.split())
                cur['f'].append((a - 1, b - 1, c - 1, m))
            elif tag == 't':
                x = [float(v) for v in rest.split()]
                cur['t'].append(((x[0], x[1]), (x[2], x[3]), (x[4], x[5])))
    return nodes


def cyc(t):
    i = t.index(min(t))
    return tuple(t[i:] + t[:i])


def area(v, f):
    s = 0.0
    for a, b, c, *_ in f:
        u = [v[b][k] - v[a][k] for k in range(3)]
        w = [v[c][k] - v[a][k] for k in range(3)]
        cr = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        s += 0.5 * sum(x * x for x in cr) ** 0.5
    return s


def mat_area(node):
    out = collections.Counter()
    for a, b, c, m in node['f']:
        out[m] += area(node['v'], [(a, b, c)])
    return out


def uv_pairs(node):
    if not node['t']:
        return collections.Counter()
    return collections.Counter((v, (round(uv[0], 6), round(uv[1], 6)))
                               for (a, b, c, _), tt in zip(node['f'], node['t']) for v, uv in zip((a, b, c), tt))


def analyse(out: Path):
    meta = json.loads((out / 'prepare.json').read_text(encoding='utf-8'))
    runs = sorted(p for p in out.glob('max-*') if (p / 'done.txt').exists())
    res = {'rounds': [], 'max_runs': [p.name for p in runs]}
    for rd in runs:
        rr = {'done_txt': (rd / 'done.txt').read_text(encoding='utf-8').split('\n')}
        for key in CASES:
            m = meta[key]
            fbx = {lab: F.parse((out / key / f'{lab}.fbx').read_bytes()) for lab in ('O', 'X', 'K1', 'K2')
                   if (out / key / f'{lab}.fbx').exists()}
            dumps = {lab: load_dump(rd / f'{key}_{lab}.txt') for lab in fbx}
            O, X = dumps['O'], dumps['X']
            row = {'node_sets_equal': sorted(O) == sorted(X), 'nodes': len(O), 'changed': {}}
            unchanged = [n for n in O if n not in m['changed_nodes']]
            row['unchanged_nodes_identical'] = sum(O[n]['raw'] == X.get(n, {}).get('raw') for n in unchanged)
            row['unchanged_nodes_total'] = len(unchanged)
            for n in m['changed_nodes']:
                if n not in O or n not in X:
                    row['changed'][n] = {'missing_in_max': True}
                    continue
                written = collections.Counter(cyc(tuple(p)) for p in polys_of(geo_by_name(fbx['X'])[n]))
                wpts = len(F.array(F.child(geo_by_name(fbx['X'])[n], b'Vertices').props[0])[1]) // 3
                got = collections.Counter(cyc(tuple(f[:3])) for f in X[n]['f'])
                dv = max((max(abs(a - b) for a, b in zip(p, q)) for p, q in zip(O[n]['v'], X[n]['v'])), default=0.0)
                ao, ax = area(O[n]['v'], O[n]['f']), area(X[n]['v'], X[n]['f'])
                mo, mx = mat_area(O[n]), mat_area(X[n])
                c = {'P_O': O[n]['P'], 'P_X': X[n]['P'], 'cls': [O[n]['cls'], X[n]['cls']],
                     'verts_O_X_fbx': [len(O[n]['v']), len(X[n]['v']), wpts],
                     'max_vertex_delta_m': dv, 'tris_written': sum(written.values()), 'tris_max_X': len(X[n]['f']),
                     'exact_extra': sum((got - written).values()), 'exact_missing': sum((written - got).values()),
                     'area_rel_diff': abs(ao - ax) / ao if ao else None,
                     'matid_area_equal': set(mo) == set(mx) and all(abs(mo[k] - mx[k]) <= 1e-9 * max(mo[k], 1e-12)
                                                                     for k in mo),
                     'uv_pairs_equal': uv_pairs(O[n]) == uv_pairs(X[n]), 'uv_present': bool(O[n]['t'])}
                for kl in ('K1', 'K2'):
                    if kl in dumps and n == meta[key][kl]['node']:
                        wk = collections.Counter(cyc(tuple(p)) for p in polys_of(geo_by_name(fbx[kl])[n]))
                        gk = collections.Counter(cyc(tuple(f[:3])) for f in dumps[kl][n]['f'])
                        # the comparator: Max(K) vs the clean written X triangles
                        c[f'{kl}_flagged_vs_X'] = [sum((gk - written).values()), sum((written - gk).values())]
                        c[f'{kl}_reads_as_written'] = gk == wk
                row['changed'][n] = c
            rr[key] = row
        res['rounds'].append(rr)
    hashes = {}
    for rd in runs:
        for f in sorted(rd.glob('*.txt')):
            if f.name not in ('jobs.txt', 'done.txt'):
                hashes.setdefault(f.name, set()).add(sha(f.read_bytes()))
    res['dumps_identical_across_rounds'] = {k: len(v) == 1 for k, v in hashes.items()}
    off = Path(out / 'official.json')
    if off.exists():
        o = json.loads(off.read_text(encoding='utf-8'))
        res['official_failed'] = {k: [r[k]['failed'] for r in o['rounds']] for k in o['rounds'][0]}
        res['official_median'] = {k: statistics.median(v) for k, v in res['official_failed'].items()}
        res['official_stable'] = all(len({json.dumps(r[k]['failing']) for r in o['rounds']}) == 1 for k in o['rounds'][0])
        res['official_wall_sec'] = o['wall_sec']
    (out / 'result.json').write_text(json.dumps(res, indent=1, default=str), encoding='utf-8')
    print(json.dumps(res, indent=1, default=str)[:7000])


if __name__ == '__main__':
    cmd, o = sys.argv[1], Path(sys.argv[2]).resolve()
    {'prepare': lambda: prepare(o), 'max': lambda: run_max(o, int(sys.argv[3])), 'official': lambda: official(o),
     'analyse': lambda: analyse(o)}[cmd]()
