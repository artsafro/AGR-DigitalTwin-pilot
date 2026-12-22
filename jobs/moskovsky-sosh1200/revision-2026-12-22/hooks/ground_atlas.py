"""Hook after `surfaces`: put the built Ground OBJ, fire pads and markings into the delivered 2048 atlas.

Pattern: n/a | new-case: the delivered single-atlas NPM Ground layout has no shared tool (gap reported as an issue).
usage: python ground_atlas.py WORKDIR
"""
import collections
import math
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely
import shapely.affinity
from PIL import Image
from shapely.geometry import MultiPoint, Polygon
from shapely.ops import polygonize, unary_union

W = Path(sys.argv[1])
sys.path.insert(0, str(W / "scripts"))

TOP = 189.70016479492188
PIV = np.array([-9681.0, -7016.0])
TH = math.radians(25.696)
ROT = np.array([[math.cos(TH), math.sin(TH)], [-math.sin(TH), math.cos(TH)]])
SZ = 2048
# region (x0, y0, x1, y1) px from the top left, margin, px per metre
REG = {2: (0, 0, 1024, 1024, 24, 38.73), 5: (1024, 0, 2048, 1024, 8, 20.0), 1: (0, 1024, 512, 1536, 8, 20.0),
       18: (512, 1024, 1024, 1536, 8, 20.0), 15: (1024, 1024, 1536, 1536, 8, 20.0), 16: (1536, 1024, 2048, 1536, 8, 20.0),
       13: (0, 1536, 512, 2048, 8, 20.0), 14: (512, 1536, 1024, 2048, 8, 20.0), 17: (1024, 1536, 1536, 2048, 8, 20.0)}
SW = {1: 0, 2: 1, 5: 2, 13: 3, 14: 4, 15: 5, 16: 6, 17: 7, 18: 8, "white": 9, "red": 10}
NEWRGB = {13: (159, 60, 68), 17: (170, 171, 172), 14: (120, 124, 127), 15: (100, 104, 106), 16: (60, 64, 70)}
RED = (197, 108, 108)
uvpx = lambda p: np.c_[p[..., 0].ravel() / SZ, 1 - p[..., 1].ravel() / SZ].reshape(p.shape)


def swatch(k):
    i = SW[k]
    x, y = 1536 + 128 * (i % 4), 1536 + 128 * (i // 4)
    return x + 10, y + 10, x + 118, y + 118


LAWN = (80, 102, 50)
CELL = 16.0  # builder cells; every cover except paving repeats only after whole cells: lawn 32 m, others 16 m
SPAN = {k: (2 if k == 5 else 1) for k in REG if k != 2}


def noise_tile(path, n, box, grain, coarse, levels):
    """periodic luminance tile, mean 0: coarse variation softened, fine grain kept, few levels so the PNG stays small"""
    from PIL import ImageFilter
    o = 96; g = Image.open(path).convert("L").crop(box).resize((n + o, n + o), Image.LANCZOS); a = np.array(g).astype(float); lo = np.array(g.filter(ImageFilter.GaussianBlur(24))).astype(float); hi = a - lo; lo -= lo.mean()
    a = coarse * lo / max(lo.std(), 1e-6) + grain * hi / max(hi.std(), 1e-6); t = np.linspace(0, 1, o)[:, None]
    a[:o] = a[:o] * t + a[n:] * (1 - t); a = a[:n]; a[:, :o] = a[:, :o] * t.T + a[:, n:] * (1 - t.T); a = a[:, :n]
    q = np.quantile(a, np.linspace(0, 1, levels + 1)); m = np.array([a[(a >= q[k]) & (a <= q[k + 1])].mean() for k in range(levels)]); return m[np.clip(np.searchsorted(q, a, side="right") - 1, 0, levels - 1)]


def atlas():
    im = np.array(Image.open(W / "tex/T_77_17_0000000_12991_Ground_d_1.png").convert("RGB")).astype(float); mp = W / "maps"
    tl = {5: noise_tile(mp / "Aerial_Grass_art_05.jpg", 992, (200, 200, 1400, 1400), 17, 5, 6), "asph": noise_tile(mp / "Asphalt_GP_Tile_d2.jpg", 496, (300, 300, 900, 900), 9, 3, 4), "rub": noise_tile(mp / "workot_playgr_ruber_2K_Albedo YELOW.jpg", 496, (400, 400, 820, 820), 13, 0, 3), 18: noise_tile(mp / "cb1dbae7b085.jpeg", 496, (500, 500, 1500, 1500), 14, 4, 4)}
    for k, (x0, y0, x1, y1, *_) in REG.items():
        if k == 2:
            continue
        t = tl.get(k, tl["asph"] if k == 1 else tl["rub"]); c = np.array({5: LAWN, 1: (104, 107, 111), 18: (150, 135, 110), **NEWRGB}[k], float); n = len(t); y, x = np.mgrid[0:y1 - y0, 0:x1 - x0] - REG[k][4]; L = t[y % n, x % n][..., None]
        im[y0:y1, x0:x1] = c + L * (c / c.mean() if k != 5 else np.array([1.05, 1.0, .7])); i = SW[k]; im[1536 + 128 * (i // 4):1664 + 128 * (i // 4), 1536 + 128 * (i % 4):1664 + 128 * (i % 4)] = c
    im[:1024, :1024] = np.round(im[:1024, :1024].mean(2, keepdims=True) / 9) * 9 + [1.5, .6, -2.1]  # paving keeps its pattern, fewer shades
    i = SW["red"]; im[1536 + 128 * (i // 4):1664 + 128 * (i // 4), 1536 + 128 * (i % 4):1664 + 128 * (i % 4)] = RED
    p = W / "out/T_77_17_0000000_12991_Ground_d_1.png"; Image.fromarray(im.clip(0, 255).round().astype(np.uint8)).save(p, optimize=True); print("atlas MB %.2f" % (p.stat().st_size / 1e6))
    return {2: [16, 16]}


def flat_uv(p, k, dens=15.0):
    """one-colour face: a right triangle in the swatch, area-based density like the SINTEZ rule 2.6.1 (10-40 px/m)"""
    x0, y0, x1, y1 = swatch(k); a = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) / 2; d = dens if a > 1e-3 else 36.0
    s = min(math.sqrt(2 * a) * d, x1 - x0 - 2)
    return uvpx(np.array([[x0 + 1, y0 + 1 + s], [x0 + 1 + s, y0 + 1 + s], [x0 + 1, y0 + 1]]))


def read_obj(p):
    v, f, m, s, cur, sk = [], [], [], [], None, False
    for line in p.read_text(encoding="utf8").splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t[0] == "usemtl":
            cur = int(t[1].split("_ID")[1][:2])
        elif t[0] == "g":
            sk = t[1] == "skirt"
        elif t[0] == "f":
            f.append([int(x.split("/")[0]) - 1 for x in t[1:4]]); m.append(cur); s.append(sk)
    return np.array(v), np.array(f), np.array(m), np.array(s)


def extrude(polys, z1, z0):
    """Closed body from noded polygons [(polygon, key)]: shared top edges, sides on the outer boundary, bottom."""
    idx, V, F, K = {}, [], [], []
    vid = lambda p, z: idx.setdefault((round(p[0], 4), round(p[1], 4), z), len(idx))
    T = []
    for g, k in polys:
        for t in shapely.constrained_delaunay_triangles(g).geoms:
            c = list(shapely.geometry.polygon.orient(t, 1.0).exterior.coords)[:3]
            if abs(Polygon(c).area) > 1e-7:
                T.append((c, k))
    edge = {}
    for c, k in T:
        F.append([vid(p, z1) for p in c]); K.append(k)
        F.append([vid(p, z0) for p in c[::-1]]); K.append(k)
        for a, b in zip(c, c[1:] + c[:1]):
            a, b = (round(a[0], 4), round(a[1], 4)), (round(b[0], 4), round(b[1], 4))
            if (b, a) in edge:
                edge.pop((b, a))
            else:
                edge[(a, b)] = k
    for (a, b), k in edge.items():
        F += [[vid(a, z1), vid(a, z0), vid(b, z0)], [vid(a, z1), vid(b, z0), vid(b, z1)]]; K += [k, k]
    V = np.array([list(p) for p in idx])
    return V, np.array(F), K


def main():
    sh = atlas(); print("pattern shifts px", sh)
    V, F, M, S = read_obj(W / "ground_r1/SM_MoskovskySosh1200_Ground.obj")
    V[:, :2] += [-9840.0, -7150.0]; V[:, 2] += TOP
    P = V[F]; UV = np.zeros((len(F), 3, 2)); worst = 0
    # the builder silently gave one 29.4 m2 zone to the base cover: restore the cover the adapter asks for
    fin = pickle.load(open(W / "data/covers_rev.pkl", "rb")); c = P[:, :, :2].mean(1); ar = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1) / 2; fixed = 0
    for k, g in fin.items():
        q = ~S & (M != k) & shapely.contains_xy(g.buffer(-.004), c[:, 0], c[:, 1]); fixed += ar[q].sum(); M[q] = k
    print("cover restored m2", round(fixed, 2), {k: (round(g.area, 1), round(float(ar[~S & (M == k)].sum()), 1)) for k, g in fin.items()})
    cell = np.floor((P[:, :, :2].mean(1) - [-9840.0, -7150.0]) / 16.0).astype(int)
    grp = collections.defaultdict(list)
    for i in range(len(F)):
        if not S[i]:
            grp[(M[i], *cell[i])].append(i)
    for (k, *_), ids in grp.items():
        x0, y0, x1, y1, mg, d = REG[k]
        if k != 2:  # continuous over the whole site: whole cells, 31 px/m, no jump between charts
            w_ = P[ids][:, :, :2] - [-9840.0, -7150.0]; o = np.floor(cell[ids][0] / SPAN[k]) * SPAN[k] * CELL; q = (w_ - o) * 31.0; q[..., 1] = SPAN[k] * CELL * 31.0 - q[..., 1]
            assert q.min() > -.6 and q.max() < SPAN[k] * CELL * 31.0 + .6, (k, q.min(), q.max()); UV[ids] = uvpx(q + [x0 + mg, y0 + mg]); continue
        q = (P[ids][:, :, :2] - PIV) @ ROT.T * d * [1, -1]
        lo, hi = q.reshape(-1, 2).min(0), q.reshape(-1, 2).max(0)
        room = np.array([x1 - x0 - 2 * mg, y1 - y0 - 2 * mg]) - (hi - lo); worst = min(worst, room.min())
        off = np.array([x0 + mg, y0 + mg]) - lo
        for a in (0, 1):  # keep the pattern phase: whole periods where they fit
            per = sh[k][a]; o = math.ceil((off[a] - [x0, y0][a]) / per) * per + [x0, y0][a]
            off[a] = o if o - off[a] <= room[a] else off[a]
        UV[ids] = uvpx(q + off)
    print("top faces", (~S).sum(), "groups", len(grp), "min room px", round(worst, 1))
    gp = unary_union(list(fin.values())).buffer(.02).buffer(-.02); seen = collections.Counter()
    for i in np.nonzero(S)[0]:  # skirt colour = the cover 0.4 m inside, not a centimetre sliver on the boundary
        e = P[i][:, :2]; j = max(((a, b) for a in range(3) for b in range(a)), key=lambda t: np.linalg.norm(e[t[0]] - e[t[1]])); mid = (e[j[0]] + e[j[1]]) / 2; dr = e[j[1]] - e[j[0]]; nr = np.array([-dr[1], dr[0]]) / np.linalg.norm(dr)
        ins = next((mid + sg * dd * nr for dd in (.4, .15, .05) for sg in (1, -1) if gp.contains(shapely.Point(mid + sg * dd * nr))), mid)
        k = min(fin, key=lambda k: fin[k].distance(shapely.Point(ins))); seen["changed" if k != M[i] else "same"] += 1; M[i] = k
        UV[i] = flat_uv(P[i], M[i])
    print("skirt colour", dict(seen)); parts = [("ground", V, F, UV)]

    D = pickle.load(open(W / "data/new.pkl", "rb")); w, vf, vm = pickle.load(open(W / "data/viz_fire.pkl", "rb"))
    R, t = pickle.load(open(W / "data/viz_tf.pkl", "rb")); w = (np.load(W / "data/_v10997.npy") - t) @ R
    red = unary_union([Polygon(w[f]).buffer(.002, join_style=2) for f, m in zip(vf, vm) if m == 32])
    rect = collections.defaultdict(list)
    for h in D["H"]:
        if "ПППМ" in h["layer"]:
            g = h["geom"].minimum_rotated_rectangle; rect[tuple(np.round(g.centroid.coords[0], 1))].append(h["geom"])
    polys = []; info = []
    for g in rect.values():
        r = unary_union(g).minimum_rotated_rectangle; mine = red.intersection(r.buffer(.15))
        both = unary_union([Polygon(w[f]).buffer(.002, join_style=2) for f in vf if r.buffer(1).contains(Polygon(w[f]).centroid)])
        dx, dy = r.centroid.x - both.centroid.x, r.centroid.y - both.centroid.y
        mine = shapely.affinity.translate(mine, dx, dy).simplify(.01)
        big = [shapely.snap(p, MultiPoint(list(r.exterior.coords)), .03) for p in getattr(mine, "geoms", [mine]) if p.area > .05]
        cut = unary_union([r.exterior] + [p.exterior for p in big]).intersection(r.buffer(1e-6))
        ps = [p for p in polygonize(unary_union(shapely.set_precision(cut, .01))) if p.area > .02]
        mr = unary_union(big); lab = [("red" if mr.contains(p.representative_point()) else "white") for p in ps]
        polys += list(zip(ps, lab)); info.append((round(dx, 3), round(dy, 3), len(ps), round(sum(p.area for p in ps), 2), round(sum(p.area for p, l in zip(ps, lab) if l == "red"), 2)))
    print("fire pads (dx, dy, stripes, m2, red m2)", info)
    fv, ff, fk = extrude(polys, TOP + .006, TOP - .002)
    fuv = np.array([flat_uv(fv[f], k) for f, k in zip(ff, fk)])
    parts.append(("fire", fv, ff, fuv))

    mw = (np.load(W / "data/_v2465.npy") - t) @ R; _, mf, _ = pickle.load(open(W / "data/viz_marks.pkl", "rb"))
    keep = shapely.contains_xy(gp.buffer(.5), *mw[mf].mean(1).T)
    u = unary_union([Polygon(mw[f]).buffer(.0015, join_style=2) for f in mf[keep]]).buffer(-.001, join_style=2).intersection(gp)
    u = shapely.set_precision(u.simplify(.012), .004); ps = [q for p in getattr(u, "geoms", [u]) for s_ in [p.buffer(-.0016, join_style=2)] for q in getattr(s_, "geoms", [s_]) if q.area > .002]
    kv, kf, b = [], [], 0
    for p in ps:  # one closed body per line, so touching lines do not share an edge
        v1, f1, _ = extrude([(p, "white")], TOP + .008, TOP - .010); kv.append(v1); kf.append(f1 + b); b += len(v1)
    kv, kf = np.concatenate(kv), np.concatenate(kf)
    print("new game marks", len(ps), "bodies", round(sum(p.area for p in ps), 2), "m2, faces", len(kf))
    kuv = np.array([flat_uv(kv[f], "white") for f in kf])
    parts.append(("marks_new", kv, kf, kuv))

    pickle.dump(parts, open(W / "out/ground_parts.pkl", "wb"))
    for n, v, f, uv in parts:
        p = v[f]; a = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
        e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); cnt = collections.Counter(np.unique(e, axis=0, return_counts=True)[1].tolist())
        ua = np.abs((uv[:, 1, 0] - uv[:, 0, 0]) * (uv[:, 2, 1] - uv[:, 0, 1]) - (uv[:, 1, 1] - uv[:, 0, 1]) * (uv[:, 2, 0] - uv[:, 0, 0]))
        print(n, "tris", len(f), "area min %.2e" % a.min(), "edges", dict(cnt), "uv zero", int((ua < 1e-12).sum()), "uv box", uv.reshape(-1, 2).min(0).round(4), uv.reshape(-1, 2).max(0).round(4))


main()
