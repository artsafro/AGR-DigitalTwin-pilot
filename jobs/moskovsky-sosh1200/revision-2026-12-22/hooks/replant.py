"""Hook at `placement`: re-plant the delivered Flora on the new drawing and recolour the two disputed tiles.

Pattern: n/a | new-case: single merged Flora mesh, no per-instance list survives in the delivered scene (issue).
usage: python replant.py WORKDIR
"""
import collections
import math
import pickle
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image
from shapely import union_all
from shapely.geometry import Point, Polygon

W = Path(sys.argv[1]); sys.path.insert(0, str(W / "scripts"))
from load import load  # noqa: E402

rng = np.random.default_rng(1200)
D = {k: pickle.load(open(W / f"data/{k}.pkl", "rb")) for k in ("new", "old")}; PAR = {"old": "A$C7f310a12", "new": "A$Cd5164c4f"}
GP = Polygon([l for l in D["old"]["L"] if l["h"] == "2B6"][0]["pts"]); cov = pickle.load(open(W / "data/covers_rev.pkl", "rb"))
V, F, _, _, M = load(1); T, G = M[1]; P3, UV = V[F], T[G]
_, w = np.unique(np.round(V, 4), axis=0, return_inverse=True); w = w.ravel()[F]; p = list(range(w.max() + 1))


def f(x):
    while p[x] != x:
        p[x] = p[p[x]]; x = p[x]
    return x


for a, b, c in w.tolist():
    r = f(a); p[f(b)] = r; p[f(c)] = r
r = np.array([f(x) for x in w[:, 0].tolist()]); s = np.argsort(r, kind="stable"); C = np.split(s, np.nonzero(np.diff(r[s]))[0] + 1)
q, tile = pickle.load(open(W / "data/flora_parts.pkl", "rb")); assert len(q) == len(C); XY = q[:, :2]
alive = np.ones(len(C), bool); add, addu, szs = [], [], []


def put(ids, a, b, rot=0.0):
    t = P3[np.concatenate([C[i] for i in ids])].copy(); R = np.array([[math.cos(rot), -math.sin(rot)], [math.sin(rot), math.cos(rot)]])
    szs.append([len(C[i]) for i in ids]); t[..., :2] = (t[..., :2] - a) @ R.T + b; add.append(t); addu.append(UV[np.concatenate([C[i] for i in ids])])


def anc(k, n):
    return np.array(sorted({(round(i["x"], 3), round(i["y"], 3)) for i in D[k]["I"] if i["chain"] == (PAR[k],) and i["name"] == n and GP.contains(Point(i["x"], i["y"]))}))


TREES = [("Клен остролистный_22_М5", ("bark1", "hosta_small"), 2.6), ("Сосна обыкн", ("elka",), 1.0), ("Пихта сибирская_105_М5.1", ("tuya", "barkT"), 1.0), ("Клен Гиннала_96", ("ginnala",), .5), ("Сирень обыкновенная_110", ("siren",), .5)]
for name, tl, rad in TREES:
    o, n = anc("old", name), anc("new", name); idx = np.nonzero(np.isin(tile, tl))[0]; d = np.linalg.norm(XY[idx][:, None] - o[None], axis=2); own = d.argmin(1)
    grp = {k: idx[(own == k) & (d.min(1) < rad)] for k in range(len(o))}; lost = int((d.min(1) >= rad).sum())
    c = sorted((math.dist(a, b), i, j) for i, a in enumerate(o) for j, b in enumerate(n)); u, v, same, moved = set(), set(), 0, 0
    for dd, i, j in c:
        if i in u or j in v or not len(grp[i]):
            continue
        u.add(i); v.add(j)
        if dd < .02:
            same += 1
        else:
            put(grp[i], o[i], n[j]); alive[grp[i]] = False; moved += 1
    tm = max(grp, key=lambda k: len(grp[k])); new = [j for j in range(len(n)) if j not in v]
    for j in new:
        put(grp[tm], o[tm], n[j], rng.uniform(0, 2 * math.pi))
    for i in range(len(o)):
        if i not in u:
            alive[grp[i]] = False
    print(f"{name}: {len(o)} -> {len(n)} same {same} moved {moved} added {len(new)} removed {len(o) - len(u)}; parts per plant {collections.Counter(len(g) for g in grp.values()).most_common(3)}, unowned {lost}")

KEY = {"veinik": ("240_Озел_Живая Изгородь", (232, 225, 199)), "hosta": ("240_Озел_Живая Изгородь", (229, 235, 231)), "astilba": ("240_Озел_Живая Изгородь", (255, 255, 255)),
       "klenORpuz": ("№250", None), "mugus": ("_Кустаринки_Цветники", (255, 255, 255)), "deren": ("_Кустаринки_Цветники", (221, 252, 254))}


def bed(k, sp):
    la, rgb = KEY[sp]; return union_all([h["geom"].buffer(0) for h in D[k]["H"] if la in h["layer"] and (rgb is None or tuple(h["rgb"] or ()) == rgb)]).intersection(GP)


hard = union_all([g for k, g in cov.items() if k != 5])
for sp in KEY:
    B0, B1 = bed("old", sp), bed("new", sp).difference(hard.buffer(.001)); idx = np.nonzero(tile == sp)[0]; X = XY[idx]
    pr, free = [], np.ones(len(idx), bool)
    for i in range(len(idx)):
        if free[i]:
            free[i] = False; dd = np.where(free, np.linalg.norm(X - X[i], axis=1), 9); j = int(dd.argmin()); g = [idx[i]]
            if dd[j] < .35:
                free[j] = False; g.append(idx[j])
            pr.append(g)
    c = np.array([XY[g].mean(0) for g in pr]); ino = shapely.contains_xy(B0.buffer(.05), c[:, 0], c[:, 1]).mean(); keep = shapely.contains_xy(B1.buffer(.03), c[:, 0], c[:, 1])
    for g, k in zip(pr, keep):
        if not k:
            alive[g] = False
    dens = len(pr) / B0.area; pts = c[keep].tolist(); free_ = B1.difference(B0.buffer(.02)); want = round(dens * free_.area); x0, y0, x1, y1 = free_.bounds if want else (0, 0, 0, 0); got = 0; mind = .62 / math.sqrt(dens); tpl = [g for g in pr if len(g) == 2][:60]
    grid = collections.defaultdict(list); [grid[(int(x // mind), int(y // mind))].append((x, y)) for x, y in pts]; tries = 0
    while got < want and tries < 40:
        tries += 1; m = np.c_[rng.uniform(x0, x1, 40000), rng.uniform(y0, y1, 40000)]; m = m[shapely.contains_xy(free_, m[:, 0], m[:, 1])]
        for x, y in m:
            if got >= want:
                break
            k = (int(x // mind), int(y // mind))
            if any((x - a) ** 2 + (y - b) ** 2 < mind * mind for i in (-1, 0, 1) for j in (-1, 0, 1) for a, b in grid.get((k[0] + i, k[1] + j), ())):
                continue
            grid[k].append((x, y)); g = tpl[rng.integers(len(tpl))]; put(g, XY[g].mean(0), np.array([x, y]), rng.uniform(0, 2 * math.pi)); got += 1
    print(f"{sp}: bed {B0.area:.1f} -> {B1.area:.1f} m2, plants {len(pr)} ({ino:.0%} in old bed, {dens:.1f}/m2), kept {keep.sum()}, added {got}/{want}, total {(keep.sum() + got) / max(B1.area, 1e-9):.1f}/m2")
km = np.concatenate([C[i] for i in np.nonzero(alive)[0]]); A = np.concatenate([P3[km]] + add); B = np.concatenate([UV[km]] + addu)
cut = np.cumsum([0] + [len(x) for x in add[:-1]]).tolist()

# --- no plant may cross an element, the fence or the building; lamps may stand in the hedge (Artem, 2026-12-22)
import json  # noqa: E402
from shapely.geometry import LineString, MultiPoint, box  # noqa: E402
TOP = 189.70016
E = pickle.load(open(W / "out/el_parts.pkl", "rb"))["el"][0]; oks = np.load(W / "qa/oks.npz")
lamps = np.array([i["p"][:2] for i in json.load(open(W / "data/census_light.json", encoding="utf8"))["inserts"] if i["layer"] == "6_ЭС_Светильники"])
c = E.mean(1); E = E[(np.linalg.norm(c[:, None, :2] - lamps[None], axis=2).min(1) >= .35) & (E[:, :, 2].min(1) < TOP + 3.6)]
B_ = [oks[k[:-1] + "v"][oks[k]] for k in oks if k.endswith("_f")]; B_ = np.concatenate(B_); B_ = B_[B_[:, :, 2].min(1) < TOP + 4]


def footprint(T, z):
    T = T[T[:, :, 2].min(1) < TOP + z]; g = shapely.convex_hull(shapely.multipoints(T[:, :, :2]))
    return union_all(shapely.buffer(g, .04, quad_segs=2)).buffer(.12, join_style=2).buffer(-.12, join_style=2)


solid = [h["geom"] for h in D["new"]["H"] if h["layer"] == "Укруп_ГП_лист"] + [Polygon(l["pts"]) for l in D["new"]["L"] if l["layer"] == "271_ТКО" and len(l["pts"]) > 4 and Polygon(l["pts"]).area > 3]
fill = lambda g: union_all([Polygon(p.exterior) if Polygon(p.exterior).area < 60 else p for p in getattr(g, "geoms", [g])])
obst = {z: fill(union_all([footprint(E, z), footprint(B_, z), *solid])) for z in (.5, 1.7, 4.0)}; parts_ = {z: list(getattr(g, "geoms", [g])) for z, g in obst.items()}; tree = {z: shapely.STRtree(p) for z, p in parts_.items()}
sizes = [len(C[i]) for i in np.nonzero(alive)[0]] + [n for z in szs for n in z]; assert sum(sizes) == len(A)
A, B, keepf, st, pos = A.copy(), B.copy(), np.ones(len(A), bool), collections.Counter(), 0
for n in sizes:
    ids = np.arange(pos, pos + n); pos += n; P = A[ids]; q = P.reshape(-1, 3); top = q[:, 2].max() - TOP; z = min((k for k in obst if k >= top), default=4.0); low = q[:, 2].min() - TOP
    if low > 2.55 and top > 2.6 and n == 2 and low > 3.9:
        continue
    i0 = q[:, :2].argmin(0)[0]; d = q[:, :2] - q[i0, :2]; j = np.linalg.norm(d, axis=1).argmax(); w_ = np.linalg.norm(d[j])
    ln = LineString([q[i0, :2], q[j, :2]]) if w_ > 1e-6 else None
    if ln is None:
        continue
    hit = [parts_[z][k] for k in tree[z].query(ln, predicate="intersects")]
    if not hit:
        continue
    u = d[j] / w_; off = np.abs(d @ np.array([-u[1], u[0]])).max(); sv = d @ u
    if n != 2 or off > .02 or np.minimum(sv, w_ - sv).max() > .01:  # trunk or a tilted leaf plane
        if n == 2 and low < 2.6:
            keepf[ids] = False; st["leaf removed"] += 1
        elif n != 2:
            st["trunk touches"] += 1
        continue
    free = ln.difference(union_all(hit)); ps = [p for p in getattr(free, "geoms", [free]) if p.geom_type == "LineString" and p.length > 0]; mid = shapely.Point(ln.interpolate(w_ / 2)); own = [p for p in ps if p.distance(mid) < .03]
    if not own or own[0].length < max(.3, .2 * w_):
        keepf[ids] = False; st["plane removed"] += 1; continue
    e = np.sort([(np.array(x) - q[i0, :2]) @ u for x in (own[0].coords[0], own[0].coords[-1])]); uv = B[ids].reshape(-1, 2); l, h_ = sv < w_ / 2, sv >= w_ / 2; X = np.linalg.lstsq(np.c_[sv, q[:, 2], np.ones(len(sv))], uv, rcond=None)[0]
    ns = np.where(l, e[0], e[1]); q2 = q.copy(); q2[:, :2] = q[i0, :2] + ns[:, None] * u; A[ids] = q2.reshape(P.shape); B[ids] = (np.c_[ns, q[:, 2], np.ones(len(sv))] @ X).reshape(n, 3, 2); st["plane trimmed"] += 1
pos = 0
for n in sizes:  # the fence stands 0.15 m inside the plot line: nothing may grow in that strip outside it
    ids = np.arange(pos, pos + n); pos += n; m_ = shapely.Point(A[ids].reshape(-1, 3)[:, :2].mean(0))
    if n == 2 and keepf[ids].all() and (not GP.contains(m_) or GP.exterior.distance(m_) < .2):
        keepf[ids] = False; st["outside the fence"] += 1
print("clip", dict(st)); nk = int(keepf[:len(km)].sum()); km = km[keepf[:len(km)]]; af = keepf[len(keepf) - sum(len(x) for x in add):]; cs = np.r_[0, np.cumsum(af)]; cut = sorted({int(cs[x]) for x in cut if cs[x] < af.sum()}); A, B = A[keepf], B[keepf]
print("Flora tris", len(A), "was", len(F)); pickle.dump((A, B, km, cut), open(W / "out/flora_parts_new.pkl", "wb"))

im = np.array(Image.open(W / "tex/T_77_17_0000000_12991_Flora_d_1.png").convert("RGB")).astype(float); op = np.array(Image.open(W / "tex/T_77_17_0000000_12991_Flora_o_1.png").convert("L"))
if op.shape != im.shape[:2]:
    op = np.array(Image.fromarray(op).resize(im.shape[1::-1]))
for nm, (x0, y0, x1, y1), tgt in (("ginnala", (0, 0, 682, 682), (80, 106, 50)), ("hedge", (682, 1364, 1366, 2048), (84, 104, 46))):
    t = im[y0:y1, x0:x1]; o = op[y0:y1, x0:x1] > 127; mx, mn = t.max(2), t.min(2); sat = (mx - mn) / np.maximum(mx, 1)
    warm = (t[..., 0] >= t[..., 2] + 12) & (sat > .28) & (t[..., 0] >= t[..., 1] * .98 if nm == "ginnala" else sat > .28)
    L = t @ [.3, .59, .11]; m0 = L[o & warm].mean(); n = np.clip(L[..., None] / m0, .15, 2.1) * np.array(tgt); before = t[o].mean(0)
    t[warm] = n[warm]; im[y0:y1, x0:x1] = t; print(nm, "opaque mean", before.round(), "->", t[o].mean(0).round(), "recoloured share of opaque %.2f" % warm[o].mean())
Image.fromarray(im.clip(0, 255).round().astype(np.uint8)).save(W / "out/T_77_17_0000000_12991_Flora_d_1.png", optimize=True)
