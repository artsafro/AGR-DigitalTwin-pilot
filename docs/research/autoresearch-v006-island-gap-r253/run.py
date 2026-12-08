"""R253 read-only, hash-pinned replay: official V001-V010 x3 + layout-free per-image island gap. Run from repo root.

Pattern: new-case: docs/research/autoresearch-v006-island-gap-r253/run.py - OBSERVE replay harness for one research round

usage: PYTHONUTF8=1 uv run --offline --locked python docs/research/autoresearch-v006-island-gap-r253/run.py NEW_EMPTY_DIR
"""
from hashlib import file_digest, sha256
from itertools import combinations
import json
import math
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import sys
from time import monotonic
from zipfile import ZipFile

import numpy as np
from shapely import STRtree, affinity, ops
from shapely.geometry import Polygon

sys.path.insert(0, str(Path.cwd()))
from tools.qa.archive_diff import array, child, read_tree, scene  # noqa: E402

ROOT = Path('G:/Мой диск/AGR-evidence')
E2E = ROOT / 'moskovsky-v001-e2e'
LATEST = E2E / 'accepted-decisions-20261203'
JOB = ROOT / '1979-moskovsky-sosh1200'
ZIP = '0000_MoskovskySosh1200.zip'
MEMBER = '0000_MoskovskySosh1200_Ground.fbx'
WORK = 'work_MoskovskySosh1200_Ground.fbx'
SOURCES = {  # identical pins to R252
    'old': (E2E / 'candidate-r1' / ZIP, 'bbfb7ff68154585b566d4a3ce91e7895ddab15dcca12cd1a2a0ce7c0f27a0548'),
    'latest': (LATEST / 'trial-combined' / ZIP, '6f1b41da10f51ab1646e02d817e7d961be96b4b6c5fda278916c7e341dd1cf77'),
    'work': (LATEST / 'trial-combined' / WORK, '298d3976f672b70647297ff1b80cb8d74ac73269bd3d7057c290f2c06a0664d0'),
    'delivery': (LATEST / 'trial-combined' / f'{ZIP}.delivery.json', '5c807165eef00360013d4cafd7f71e3968416920eb1ddde7e686e1ed704c5153'),
    'cut': (LATEST / 'cut.adapter.json', '4f491b97bcc2b05abffe2b661bbc741f8bd2d4795664c26b54e80ce42fc85a9d'),
    'GroundEl': (JOB / 'work/maf/atlas/atlas_512_v008.json', 'a03aeb019b6d40b0be396eef5e3bf7cbb74a0517757ccbc83e845d4d62e7722e'),
    'Flora': (JOB / 'outputs/flora-npm-v002/flora-atlas.json', '2fd453118c618146438f7f9a99251b031b540a391b12c33f2eedb75c8888e6ed'),
}
TILES = [f'M_MoskovskySosh1200_Ground_{i}' for i in range(1, 11)]
D450 = set(TILES[:9])  # R249/D450: tiled Ground slots 1-9 of this package; slot 10 is NOT on the list
PAD = 8.0


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def material_images(raw):
    """{material: [(image, px)]} from Material <- Texture <- Video (PNG header of the embedded Content)."""
    top = ('FBX', [], read_tree(raw))
    objs, links = child(top, 'Objects')[2], child(top, 'Connections')[2]
    ids = {n[1][0]: n for n in objs}
    name = lambda n: n[1][1].split('\x00', 1)[0].split('::')[-1]  # noqa: E731
    video = {}
    for n in objs:
        if n[0] == 'Video':
            data = [x for x in n[2] if x[0] == 'Content'][0][1][0]
            data = data.encode('latin-1') if isinstance(data, str) else bytes(data)
            assert data[:8] == b'\x89PNG\r\n\x1a\n', name(n)
            video[n[1][0]] = (name(n), struct.unpack('>II', data[16:24]), sha256(data).hexdigest())
    src = {}
    for c in links:
        src.setdefault(c[1][2], []).append(c[1][1])
    out = {}
    for n in objs:
        if n[0] == 'Material':
            for t in src.get(n[1][0], []):
                if ids.get(t, ('',))[0] == 'Texture':
                    out.setdefault(name(n), []).extend(video[v] for v in src.get(t, []) if v in video)
    return out


def material_triangles(raw):
    """{material: [(mesh, tri_uv (n,3,2))]} for every mesh in the member."""
    out = {}
    for mname, mesh in scene(raw).items():
        if mname.upper().startswith('UCX_') or not mesh['materials']:
            continue
        layers = mesh['slots'][0]
        ids = list(array(layers[0], 'Materials')) if layers else [0]
        if len(ids) == 1:
            ids = ids * len(mesh['polygons'])
        layer = mesh['uv'][0]
        assert child(layer, 'MappingInformationType')[1] == ['ByPolygonVertex']
        assert all(len(p) == 3 for p in mesh['polygons'])
        uv = np.asarray(array(layer, 'UV')).reshape(-1, 2)[array(layer, 'UVIndex')].reshape(-1, 3, 2)
        ids = np.asarray(ids)
        for k, mat in enumerate(mesh['materials']):
            sel = uv[ids == k]
            if len(sel):
                out.setdefault(mat, []).append((mname, sel))
    return out


def to_px(tri, px):
    p = tri * px
    p[:, :, 1] = px - p[:, :, 1]
    return p


def islands(tri_px):
    """Union-find on coincident UV corners (quantised 1e-4 px) -> list of face-index arrays."""
    keys = np.round(tri_px.reshape(-1, 2) * 1e4).astype(np.int64)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    parent = np.arange(inv.max() + 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in inv:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    roots = np.array([find(r[0]) for r in inv])
    return [np.flatnonzero(roots == r) for r in np.unique(roots)]


def poly(tris):
    return ops.unary_union([Polygon(t).buffer(0) for t in tris if Polygon(t).area > 1e-12] or
                           [Polygon(t).buffer(1e-6) for t in tris[:1]])


def clusters_overlap(isl_geoms):
    """Rule A: islands merged only when their areas overlap (> 1e-6 px^2)."""
    n = len(isl_geoms)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    tree = STRtree(isl_geoms)
    for i, g in enumerate(isl_geoms):
        for j in tree.query(g, predicate='intersects'):
            if j > i and g.intersection(isl_geoms[j]).area > 1e-6:
                parent[find(j)] = find(i)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(isl_geoms[i])
    return [ops.unary_union(g) for g in groups.values()]


def owner(geom, rects):
    """Declared rectangle (historical layout) containing the cluster, or None / 'many'."""
    x0, y0, x1, y1 = geom.bounds
    hit = [k for k, (a, b, c, d) in rects.items() if x0 >= a - .001 and y0 >= b - .001 and x1 <= c + .001 and y1 <= d + .001]
    return hit[0] if len(hit) == 1 else ('many' if hit else None)


def gaps(geoms, rects=None):
    """All pairwise cluster distances (exact shapely); pairs < PAD, split by declared rectangle when a layout exists."""
    out = {'clusters': len(geoms), 'min_gap_px': None, 'under_8px': 0, 'closest': None}
    if len(geoms) < 2:
        return out
    pairs = sorted((geoms[i].distance(geoms[j]), i, j) for i, j in combinations(range(len(geoms)), 2))
    under = [(round(d, 4), i, j) for d, i, j in pairs if d < PAD - 1e-9]
    out.update(min_gap_px=round(pairs[0][0], 4), under_8px=len(under), closest=list(pairs[0][1:]),
               closest_at_or_above_8=[round(pairs[len(under)][0], 4), *pairs[len(under)][1:]] if len(pairs) > len(under) else None)
    if rects is not None:
        own = [owner(g, rects) for g in geoms]
        out['clusters_without_single_rect'] = sum(o in (None, 'many') for o in own)
        same = [u for u in under if own[u[1]] == own[u[2]] and own[u[1]] not in (None, 'many')]
        out['under_8px_same_rect'] = len(same)
        out['under_8px_cross_rect'] = len(under) - len(same)
        out['under_8px_pairs'] = [[d, own[i], own[j]] for d, i, j in under[:20]]
        cross = [(d, i, j) for d, i, j in pairs if own[i] != own[j] or own[i] in (None, 'many')]
        out['min_cross_rect_gap_px'] = round(cross[0][0], 4) if cross else None
        out['closest_cross_rect'] = list(cross[0][1:]) if cross else None
    return out


def rect_layout(path, role):
    """R252 historical rectangles in image px, rows from the top: {id: (x0, y0, x1, y1)}."""
    rows, key, idkey = ('cells', 'content_px', 'id') if role == 'GroundEl' else ('ids', 'tile_px', 'material_id')
    return {item[idkey]: (item[key][0], item[key][1], item[key][0] + item[key][2], item[key][1] + item[key][3])
            for item in json.loads(path.read_bytes())[rows]}


def measure(raw, inject=False, layouts=None):
    images, tris = material_images(raw), material_triangles(raw)
    out = {}
    for mat in sorted(tris):
        imgs = images.get(mat, [])
        sizes = {tuple(s) for _, s, _ in imgs}
        faces = sum(len(t) for _, t in tris[mat])
        row = {'meshes': sorted({m for m, _ in tris[mat]}), 'faces': faces, 'images': [[n, list(s)] for n, s, _ in imgs]}
        if mat in D450:
            row['status'] = 'exempt_D450 (not_exercised)'
            out[mat] = row
            continue
        if len(sizes) != 1 or not imgs:
            row['status'] = f'no single image size: {sorted(sizes)}'
            out[mat] = row
            continue
        (px, py), = sizes
        assert px == py
        allt = np.concatenate([t for _, t in tris[mat]])
        tp = to_px(allt.copy(), px)
        row['uv_outside_01'] = int(((allt < -1e-6) | (allt > 1 + 1e-6)).any(axis=(1, 2)).sum())
        isl = islands(tp)
        geoms = [poly(tp[i]) for i in isl]
        row['islands'] = len(isl)
        border = min(min(g.bounds[0], g.bounds[1], px - g.bounds[2], px - g.bounds[3]) for g in geoms)
        row['min_border_px'] = round(float(border), 4)
        a = clusters_overlap(geoms)
        b = list(getattr(ops.unary_union(geoms), 'geoms', [ops.unary_union(geoms)]))
        rects = next((v for k, v in (layouts or {}).items() if f'_{k}_' in mat), None)
        row['rule_A_overlap'] = gaps(a, rects)
        row['rule_B_touch'] = gaps(b, rects)
        if mat == TILES[9] and len(geoms) >= 2:  # seam probe: shift every island by one tile in u and v
            wrapped = math.inf
            for i, j in combinations(range(len(geoms)), 2):
                for du, dv in ((px, 0), (-px, 0), (0, px), (0, -px)):
                    wrapped = min(wrapped, geoms[i].distance(affinity.translate(geoms[j], du, dv)))
            row['seam_wrapped_min_gap_px'] = round(float(wrapped), 4)
        if inject and 'GroundEl' in mat:
            # known-bad by construction: the closest cross-rectangle pair (>= 8 px) is moved to 7 px, in memory only
            g = b
            i, j = row['rule_B_touch']['closest_cross_rect']
            from shapely.ops import nearest_points
            p, q = nearest_points(g[i], g[j])
            d = p.distance(q)
            step = (d - 7.0) / d
            moved = affinity.translate(g[i], (q.x - p.x) * step, (q.y - p.y) * step)
            g2 = g[:i] + [moved] + g[i + 1:]
            after = gaps(g2, rects)
            after.pop('under_8px_pairs', None)
            row['injected'] = {'moved_cluster': i, 'toward': j, 'before_px': round(d, 4),
                               'after_pair_px': round(moved.distance(g[j]), 4), 'rule_B_touch': after}
        key = 'under_8px_cross_rect' if rects is not None else 'under_8px'
        under = row['rule_B_touch'][key] + row['rule_A_overlap'][key]
        row['status'] = ('needs decision (not on D450 list)' if mat == TILES[9] else
                         'diagnostic >= 8 px' if not under else 'diagnostic < 8 px')
        row['status_basis'] = key
        out[mat] = row
    return out


def main(out):
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    out.mkdir(parents=True, exist_ok=False)
    copies = {}
    for key, (source, expected) in SOURCES.items():
        dst = out / ('trial' if key in ('latest', 'work', 'delivery') else key) / source.name
        dst.parent.mkdir(exist_ok=True)
        assert digest(source) == expected, key
        shutil.copyfile(source, dst)
        assert digest(dst) == expected
        copies[key] = dst
    cut = json.loads(copies['cut'].read_bytes())
    args = [str(Path(sys.executable).with_name('agr.exe')), 'validate', str(copies['latest']), '--scene', '--profile', 'npm',
            '--ground-area-m2', str(cut['boundary_m2']), '--footprint-holes', json.dumps(cut['boundary']['coordinates'][1:]),
            '--ground-materials', ','.join(TILES), '--master', f'ground={copies["work"]}', '--json']
    rows = []
    for repeat in range(1, 4):
        assert {p.name for p in copies['latest'].parent.iterdir()} == {ZIP, f'{ZIP}.delivery.json', WORK}
        start = monotonic()
        with (out / f'validate-{repeat}.json').open('xb') as so, (out / f'validate-{repeat}.stderr').open('xb') as se:
            rc = subprocess.run(args, stdout=so, stderr=se, timeout=300, check=False,
                                env=dict(os.environ, PYTHONUTF8='1')).returncode
        seconds = round(monotonic() - start, 3)
        report = json.loads((out / f'validate-{repeat}.json').read_bytes())
        assert report['target_sha256'] == SOURCES['latest'][1] and report['code_commit'] == head
        stages = {s['id']: s['status'] for s in report['stages'] if s['id'] in {f'V{i:03}' for i in range(1, 11)}}
        assert set(stages) == {f'V{i:03}' for i in range(1, 7)} and rc == report['exit_code']
        v6 = [(f['name'], f['status']) for s in report['stages'] if s['id'] == 'V006' for f in s['findings']]
        rows.append({'stages': stages, 'V006': v6, 'exit': rc, 'seconds': seconds,
                     'nonpass': sum(s != 'pass' for s in stages.values())})
        print(f'Run {repeat}: nonpass {rows[-1]["nonpass"]} {stages}, exit {rc}, {seconds} s', flush=True)
    diag = {}
    for key in ('old', 'latest'):
        with ZipFile(copies[key]) as archive:
            assert archive.namelist() == [MEMBER] and archive.testzip() is None
            raw = archive.read(MEMBER)
        start = monotonic()
        layouts = {role: rect_layout(copies[role], role) for role in ('GroundEl', 'Flora')}
        diag[key] = {'member_sha256': sha256(raw).hexdigest(),
                     'materials': measure(raw, inject=key == 'latest', layouts=layouts)}
        diag[key]['seconds'] = round(monotonic() - start, 3)
        print(key, json.dumps({m: (r['status'], r.get('rule_B_touch', {}).get('min_gap_px'),
                                   r.get('rule_A_overlap', {}).get('min_gap_px')) for m, r in diag[key]['materials'].items()}),
              flush=True)
    for key, (source, expected) in SOURCES.items():
        assert digest(source) == digest(copies[key]) == expected
    series = [r['nonpass'] for r in rows]
    receipt = {'code_commit': head, 'probe_sha256': digest(Path(__file__)), 'argv': args,
               'inputs': {k: [str(p), e] for k, (p, e) in SOURCES.items()}, 'official': rows,
               'median': median(series), 'spread': max(series) - min(series), 'diagnostic': diag}
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2, default=str), encoding='utf-8')
    print('median', receipt['median'], 'spread', receipt['spread'], 'receipt', digest(out / 'receipt.json'))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
