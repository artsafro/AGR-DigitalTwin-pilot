"""#217 active accepted control A: quads-review FBX + step vs delivered triangulated FBX, same cameras.

uv run --offline --locked python docs/research/autoresearch-delivery-package-r217/render_ab.py NEW_EMPTY_DIR
"""
import hashlib, json, subprocess, sys, time, zipfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fbx_tri as F  # noqa: E402
from run import mesh, area_volume  # noqa: E402

EV = Path('G:/Мой диск/AGR-evidence/559-tec26-oks-ac08-pilot-v010')
BLENDER = 'C:/Program Files/Blender Foundation/Blender 5.1/blender.exe'
PIN = {
    'SM_Nku_1_quads_review.fbx': 'c09b02acce7c8516ef2b7139691b55b6ea47e6912f69292532dacf7f785be9fa',
    '0000_Nku_1_01_quads_review.fbx': '3f466df52fbfd528b487571d99600d8ccf2d3a6bc0d4104b073e7c5dc981f378',
    'SM_Nku_1.zip': '2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb',
    '0000_Nku_1.zip': '8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3',
    'renders/renders.json': 'b9929d3e69b59ece98cfdc97fb747df6dd48cb4cd9689ddc11a3790017687d6b',
}
PAIRS = {'vpm': ('SM_Nku_1_quads_review.fbx', 'SM_Nku_1.zip', 'SM_Nku_1.fbx'),
         'npm': ('0000_Nku_1_01_quads_review.fbx', '0000_Nku_1.zip', '0000_Nku_1_01.fbx')}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def diff(a, b):
    x = np.asarray(Image.open(a).convert('RGBA'), dtype=np.int16)
    y = np.asarray(Image.open(b).convert('RGBA'), dtype=np.int16)
    if x.shape != y.shape:
        return {'shape': [x.shape, y.shape]}
    d = np.abs(x - y).max(axis=2)
    cover = ((x[..., 3] > 0) | (y[..., 3] > 0)).sum()
    return {'pixels': int(d.size), 'changed_any': int((d > 0).sum()), 'changed_gt8': int((d > 8).sum()),
            'changed_any_pct_frame': 100.0 * float((d > 0).sum()) / d.size,
            'changed_any_pct_object': 100.0 * float((d > 0).sum()) / max(1, int(cover)),
            'max_abs': int(d.max())}


def nearest_move(pa, pb):
    a, b = np.array(pa), np.array(pb)
    best = 0.0
    for p in a:
        best = max(best, float(np.sqrt(((b - p) ** 2).sum(axis=1)).min()))
    return best


def known_bad(data, move=0.30):
    """Sensitivity witness: lift the highest render vertex by `move` m (UCX untouched)."""
    doc = F.parse(data)
    for g in F.geometries(doc):
        if F.geometry_name(g).startswith('UCX_'):
            continue
        node = F.child(g, b'Vertices')
        code, v, enc = F.array(node.props[0])
        k = max(range(2, len(v), 3), key=lambda i: v[i])
        v[k] += move
        node.props[0] = F.pack_array(code, v, enc)
        break
    return F.serialise(doc)


def main(out):
    t0 = time.monotonic()
    out.mkdir(parents=True, exist_ok=False)
    for rel, h in PIN.items():
        if sha((EV / rel).read_bytes()) != h:
            raise ValueError(f'hash mismatch {rel}')
    res = {}
    for side, (qname, zname, member) in PAIRS.items():
        q = (EV / qname).read_bytes()
        qt, reps = F.triangulate(q)
        d = zipfile.ZipFile(EV / zname).read(member)
        files = {'Q': q, 'Qt': qt, 'D': d, 'K': known_bad(qt)}
        row = {'step': reps, 'Qt_sha256': sha(qt)}
        mq, mqt, md = mesh(q), mesh(qt), mesh(d)
        geo = {}
        for name, (pts, polys, _) in mqt.items():
            dn = name if name in md else next((n for n in md if n.split('_')[-1] == name.split('_')[-1]), None)
            a1, v1 = area_volume(pts, polys)
            g = {'degrees_after': sorted({len(p) for p in polys}), 'vertices_identical_to_Q': pts == mq[name][0],
                 'area_Q_Qt': [area_volume(*mq[name][:2])[0], a1]}
            if dn:
                a2, v2 = area_volume(*md[dn][:2])
                g |= {'delivered_name': dn, 'area_D': a2, 'volume_Qt_D': [v1, v2],
                      'area_rel_diff_Qt_D': abs(a1 - a2) / a2 if a2 else None,
                      'max_vertex_move_Qt_to_D_m': nearest_move(pts, md[dn][0]),
                      'max_vertex_move_D_to_Qt_m': nearest_move(md[dn][0], pts)}
            geo[name] = g
        row['geometry'] = geo
        renders = {}
        for label, data in files.items():
            folder = out / side / label
            folder.mkdir(parents=True)
            fbx = folder / f'{label}.fbx'
            fbx.write_bytes(data)
            log = subprocess.run([BLENDER, '-b', '--factory-startup', '--python', str(HERE / 'render_views.py'), '--',
                                  str(fbx), str(EV / 'renders/renders.json'), side, str(folder)],
                                 capture_output=True, text=True, timeout=600)
            if 'R217_DONE' not in log.stdout:
                raise RuntimeError(f'{side}/{label} render failed: {log.stdout[-800:]} {log.stderr[-800:]}')
            renders[label] = sorted(p.name for p in folder.glob('*.png'))
        row['views'] = {v: {'Qt_vs_D': diff(out / side / 'Qt' / v, out / side / 'D' / v),
                            'Q_vs_D': diff(out / side / 'Q' / v, out / side / 'D' / v),
                            'Q_vs_Qt': diff(out / side / 'Q' / v, out / side / 'Qt' / v),
                            'K_vs_D': diff(out / side / 'K' / v, out / side / 'D' / v)}
                        for v in renders['D']}
        res[side] = row
    res['seconds'] = round(time.monotonic() - t0, 3)
    (out / 'render_ab.json').write_text(json.dumps(res, indent=1, default=str), encoding='utf-8')
    for side in PAIRS:
        print(side, json.dumps(res[side]['geometry'], default=str)[:900])
        for v, d in res[side]['views'].items():
            print(' ', v, {k: (round(x.get('changed_any_pct_object', -1), 4), x.get('changed_gt8'), x.get('max_abs'))
                           for k, x in d.items()})
    print('seconds', res['seconds'])


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
