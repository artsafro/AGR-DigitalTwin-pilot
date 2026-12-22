"""Hook at `placement`: re-place the delivered GroundEl instances on the new drawing, cut the gate, move lamps.

Pattern: n/a | new-case: instances live in one merged mesh; no shared tool splits and re-places them (issue).
usage: python move_elements.py WORKDIR
"""
import collections
import json
import math
import pickle
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon

W = Path(sys.argv[1]); sys.path.insert(0, str(W / "scripts"))
from load import load  # noqa: E402

TOP = 189.70016479492188
D = {k: pickle.load(open(W / f"data/{k}.pkl", "rb")) for k in ("new", "old")}
PAR = {"old": "_МАФ", "new": "A$C87510347"}
GP = Polygon([l for l in D["old"]["L"] if l["h"] == "2B6"][0]["pts"])
K, _, _ = pickle.load(open(W / "data/maf_clusters.pkl", "rb"))
dR, dt = pickle.load(open(W / "data/maf_drift.pkl", "rb"))
fix = lambda q: (q - dt) @ dR


def comps(F, V):
    _, w = np.unique(np.round(V, 4), axis=0, return_inverse=True); w = w.ravel()[F]; p = list(range(w.max() + 1))

    def f(x):
        while p[x] != x:
            p[x] = p[p[x]]; x = p[x]
        return x
    for a, b, c in w.tolist():
        r = f(a); p[f(b)] = r; p[f(c)] = r
    r = np.array([f(x) for x in w[:, 0].tolist()]); s = np.argsort(r, kind="stable")
    return np.split(s, np.nonzero(np.diff(r[s]))[0] + 1)


def anchors(k, n):
    return sorted({(round(i["x"], 3), round(i["y"], 3), round(i["rot"] % 360, 2)) for i in D[k]["I"]
                   if i["name"] == n and i["chain"] == (PAR[k],) and GP.buffer(.5).contains(Point(i["x"], i["y"]))})


def pair(o, n):
    c = sorted((math.dist(a[:2], b[:2]) + .02 * abs((a[2] - b[2] + 180) % 360 - 180), i, j) for i, a in enumerate(o) for j, b in enumerate(n))
    u, v, r = set(), set(), {}
    for _, i, j in c:
        if i not in u and j not in v:
            u.add(i); v.add(j); r[i] = j
    return r


V0, F, _, _, M = load(3); T, G = M[1]; T = T.copy(); C = comps(F, V0); V = V0.copy()
nf = np.array([len(c) for c in C]); vid = [np.unique(F[c]) for c in C]
bb = np.array([np.r_[V0[v].min(0), V0[v].max(0)] for v in vid]); hh = bb[:, 5] - bb[:, 2]; xy = np.hypot(bb[:, 3] - bb[:, 0], bb[:, 4] - bb[:, 1])
fence = ((nf == 2) & (hh > 2.0)) | ((nf == 10) & ((abs(hh - 2.6) < .03) | (abs(hh - 4.1) < .03))) | (xy > 11)
clus = []
for s, m, d, n in K:
    if max(d[:2]) > 14.5 and n < 1000 or (n < 60 and d[2] > 2.3 and max(d[:2]) > 1.0 and abs(d[2] - 3.93) < .06):
        fence[s] = True
    else:
        clus.append((np.array(s), n))
for c in np.nonzero(~fence)[0]:
    V[vid[c], :2] = fix(V0[vid[c], :2])
cen = lambda i: (V[vid[i]].min(0) + V[vid[i]].max(0))[:2] / 2
CE = np.array([cen(i) for i in range(len(C))])
used = np.zeros(len(C), bool); used[fence] = True; log = collections.Counter()


def move(ids, a, b):
    """rigid move of components from anchor a (x, y, deg) to b"""
    t = math.radians(b[2] - a[2]); R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]]); assert not used[ids].any(); used[ids] = True
    v = np.unique(np.concatenate([vid[i] for i in ids])); V[v, :2] = (V[v, :2] - a[:2]) @ R.T + b[:2]


def near(p, r, ok=None):
    d = np.linalg.norm(CE - np.asarray(p), axis=1); m = (d < r) & ~used
    return np.nonzero(m if ok is None else m & ok)[0]


rep = {}
clc = lambda s: (V[np.unique(np.concatenate([vid[i] for i in s]))][:, :2].min(0) + V[np.unique(np.concatenate([vid[i] for i in s]))][:, :2].max(0)) / 2
tall = np.array([V[v][:, 2].max() - TOP for v in vid])
# --- lamps first (poles are inside other objects' radius)
Lo = sorted({(round(i["x"], 3), round(i["y"], 3), round(i["rot"] % 360, 2), i["name"]) for i in D["old"]["I"] if i["chain"] == ("_освещение",)})
Ln = [(i["p"][0], i["p"][1], i["rot"] % 360, i["name"]) for i in json.load(open(W / "data/census_light.json", encoding="utf8"))["inserts"] if i["layer"] == "6_ЭС_Светильники"]
lp = pair(Lo, Ln); lampset, clones, tmpl = {}, [], None
low = np.array([V[v][:, 2].min() - TOP for v in vid])
for i, a in enumerate(Lo):
    pole = [c for c in near(a[:2], .25) if hh[c] > 3.2]
    if pole:
        lampset[i] = np.array(sorted(set(pole) | set(near(a[:2], 1.45, low > 3.2)) | set(near(a[:2], .3, tall < .3))))
        if a[3].startswith("7_") and nf[lampset[i]].sum() != 52:
            print("lamp extra", np.round(a[:2], 1), [(int(nf[x]), np.round(CE[x] - a[:2], 2).tolist(), round(low[x], 2), round(tall[x], 2)) for x in lampset[i]])
for i, ids in lampset.items():
    b = Ln[lp[i]]; a = Lo[i]
    dr = b[2] if a[3].startswith("7_") else a[2]
    if tmpl is None and a[3].startswith("7_"):
        tmpl = (ids, a)
    if GP.buffer(.3).contains(Point(b[:2])):
        move(ids, a[:3], (b[0], b[1], dr)); log["lamp " + ("kept" if math.dist(a[:2], b[:2]) < .05 else "moved")] += 1
    else:
        used[ids] = True; log["lamp outside"] += 1
taken = {lp[i] for i in lampset}
newl = [b for j, b in enumerate(Ln) if j not in taken and GP.contains(Point(b[:2]))]
print("lamps in scene", len(lampset), "faces", collections.Counter(int(nf[v].sum()) for v in lampset.values()), dict(log), "to clone", [np.round(b[:3], 1).tolist() for b in newl])
# --- waste yard: whole contiguous rows move rigidly, one unit is cloned
box = lambda k, n: [Polygon(l["pts"]) for l in D[k]["L"] if l["layer"] == "271_ТКО" and l["chain"] and l["chain"][-1] in n and len(l["pts"]) > 4 and Polygon(l["pts"]).area > 3]
cc = lambda g: np.array(g.centroid.coords[0]); ob, nb = box("old", ("ТБО непищ", "Усл конт площ")), box("new", ("A$C114e9541", "Усл конт площ"))
sel = lambda gs, lo, hi: sorted([cc(g) for g in gs if lo < cc(g)[1] < hi], key=lambda c: c[0])
orow = [c for c in map(cc, ob) if c[1] > -7119]; nrow = [c for c in map(cc, nb) if -7110 < c[1] < -7105 and c[0] > -9779]
owest = [c for c in map(cc, ob) if -7129 < c[1] < -7119]; nwest = [c for c in map(cc, nb) if c[0] < -9784]; ncorner = [c for c in map(cc, nb) if c[1] < -7111][0]
yard = lambda gs: np.array([i for i in range(len(C)) if not used[i] and min(math.dist(CE[i], g) for g in gs) < 3.6 and tall[i] < 2.9 and hh[i] < 2.55])
r_ = yard(orow); w_ = yard(owest); r_ = np.array([i for i in r_ if min(math.dist(CE[i], g) for g in orow) < min(math.dist(CE[i], g) for g in owest)]); w_ = np.setdiff1d(w_, r_)
print("yard faces row", nf[r_].sum(), "west", nf[w_].sum())
dT = owest[1] - owest[0]; s_ = 1 if dT[1] < 0 else -1; dT = dT * s_
sig = lambda i: (nf[i], round(hh[i], 2))
r_, w_ = list(r_), list(w_)
for k in {sig(i) for i in r_ + w_}:  # five identical units: 3 in the row, 2 in the west
    a_, b_ = [i for i in r_ if sig(i) == k], [i for i in w_ if sig(i) == k]
    while len(a_) % 3 and len(b_) % 2 and 2 * len(a_) > 3 * len(b_):
        x = min(a_, key=lambda i: min(math.dist(CE[i], g) for g in owest)); a_.remove(x); r_.remove(x); w_.append(x); b_.append(x)
r_, w_ = np.array(r_), np.array(w_); wu = dT / np.linalg.norm(dT); key = collections.defaultdict(list)
for i in sorted(w_, key=lambda i: CE[i] @ wu):
    key[sig(i)].append(i)
A1 = np.concatenate([g[:len(g) // 2] for g in key.values()]); print("yard row", nf[r_].sum(), "west", nf[w_].sum(), "unit", nf[A1].sum(), "odd groups", sum(len(g) % 2 for g in key.values()))
unitA = A1; uc = min(owest, key=lambda c: math.dist(c, CE[A1].mean(0)))
corner = [(c, V[F[C[c]]].copy()) for c in unitA]
mo, mn = np.mean(orow, 0), np.mean(nrow, 0); move(r_, (*mo, 0), (*mn, 180.0)); mo, mn = np.mean(owest, 0), np.mean(nwest, 0); move(w_, (*mo, 0), (*mn, 0))
clones += [(C[c], p + np.r_[ncorner - uc, 0]) for c, p in corner]
# --- typed objects
SPEC = [("флагшток", 1.0, lambda n, c: True, (0, 0)), ("Робинзон стол 6W7000", 1.25, None, (0, 0)), ("Тайга Барабан ИО 1211", .6, None, (0, 0)), ("Тайга Аэрофон ИО 1204", .9, None, (0, 0)),
        ("Тайга перег_трубы ИО 1215", .45, None, (-.15, .08)), ("A$Cb11df218", 1.35, None, (1.55, .1)), ("Робинзон доска 7w2002", 1.0, None, (0, 0)),
        ("Робинзон скамья 6W3000.1", .85, None, (0, 0)), ("Робинзон скамья 6W2006.1", 1.3, None, (0, 0))]
loc = lambda a, o: np.array(a[:2]) + np.array([o[0] * math.cos(math.radians(a[2])) - o[1] * math.sin(math.radians(a[2])), o[0] * math.sin(math.radians(a[2])) + o[1] * math.cos(math.radians(a[2]))])
can = lambda k: [h["geom"] for h in D[k]["H"] if h["layer"] == "Укруп_ГП_лист"]
uniq = lambda gs: [g for i, g in enumerate(gs) if all(math.dist(cc(g), cc(q)) > .5 for q in gs[:i])]
co, cn = uniq(can("old")), uniq(can("new")); cp = pair([(*cc(g), 0) for g in co], [(*cc(g), 0) for g in cn])
WO = sorted([g for g in co if cc(g)[0] < -9785], key=lambda g: -cc(g)[1]); WN = sorted([g for g in cn if cc(g)[0] < -9785], key=lambda g: -cc(g)[1])
print("canopies", len(co), len(cn), "west", len(WO), len(WN)); targets = []
for n, s in clus:  # urns are single 238-face bodies that were nudged by hand
    if n == 238 and not used[s].any():
        o = anchors("old", "Робинзон урна 6W9006"); nn = anchors("new", "Робинзон урна 6W9006")
    break
urn = [s for s, n in clus if n == 238 and not used[s].any()]
o, nn = anchors("old", "Робинзон урна 6W9006"), anchors("new", "Робинзон урна 6W9006"); pr = pair(o, nn); left = dict(enumerate(o))
for s in urn:
    c = clc(s); i = min(left, key=lambda i: math.dist(left[i][:2], c)); a = left.pop(i); move(s, (*c, a[2]), nn[pr[i]]); log["urn"] += 1
rep["urn anchors without a body"] = [np.round(a[:2], 1).tolist() for a in left.values()]
for name, r, _, off in SPEC:
    o, nn = anchors("old", name), anchors("new", name); pr = pair(o, nn); cnt = []
    for i, a in enumerate(o):
        ids = near(loc(a, off), r); ids = ids[tall[ids] < 12]
        if name == "флагшток":  # keep only parts every flagpole has
            if i == 0 or "ft" not in globals():
                ft = [(nf[x], *(CE[x] - loc(a, off))) for x in ids]
            ids = np.array([x for x in ids if any(nf[x] == t[0] and math.dist(CE[x] - loc(a, off), t[1:]) < .06 for t in ft)])
        if len(ids):
            move(ids, a, nn[pr[i]]); cnt.append(int(nf[ids].sum()))
    print(f"{name}: {len(o)} -> {len(nn)}, faces {collections.Counter(cnt)}")
# canopies: every body goes to its own drawn rectangle
cl888 = []
for g in co:
    ids = np.array([i for i in range(len(C)) if not used[i] and Polygon(g.exterior).buffer(1.15).contains(Point(CE[i])) and (xy[i] > 2 or Polygon(g.exterior).buffer(1.0).contains(Point(CE[i]))) and not (tall[i] < .75 and xy[i] < 6 and xy[i] < 3)])
    cl888.append(ids)
for k, g in enumerate(co):
    ids = cl888[k]; ids = ids[~used[ids]]; roof = ids[np.argmax(xy[ids] * (tall[ids] > 2.5))]; fl = [i for i in ids if tall[i] < .3 and xy[i] > 8]
    c = CE[fl[0]] if fl else CE[roof]; tgt = WN[[cc(q).tolist() for q in WO].index(cc(g).tolist())] if cc(g)[0] < -9785 else cn[cp[k]]
    move(ids, (*c, 0), (*cc(tgt), 0)); log[f"canopy {int(nf[ids].sum())}"] += 1; targets.append(cc(tgt))
# arcs (Стрела-дуга): what is left on the west pads
o, nn = anchors("old", "Робинзон_6U2023"), anchors("new", "Робинзон_6U2023"); nn = [min(nn, key=lambda b: abs((b[2] - a[2] + 180) % 360 - 180)) for a in o]
rest = np.array([i for i in range(len(C)) if not used[i] and CE[i][0] < -9775 and CE[i][1] > -7097 and tall[i] < 1.0]); own = np.array([np.argmin([math.dist(CE[i], loc(a, (-5.18, 2.12))) for a in o]) for i in rest])
for k, a in enumerate(o):
    ids = rest[own == k]; print("arc", np.round(a, 1), "->", np.round(nn[k], 1), "faces", int(nf[ids].sum())); move(ids, a, nn[k])
# north-east pads: rigid shift with everything on them
zone = lambda k: [h["geom"] for h in pickle.load(open(W / "data/rubber.pkl", "rb"))["H"] if "Резиновое" in h["layer"]]
ch = (anchors("old", "Шахматы 6U7004"), anchors("new", "Шахматы 6U7004")); cp2 = pair(*ch)
PADS = [(-9679.8, -6965.0), (-9674.1, -6979.1), (-9669.0, -6959.8), (-9663.3, -6973.9), (-9658.2, -6954.6)]; UP = {0, 2, 4}
sh = {}
for i, a in enumerate(ch[0]):
    k = min(range(5), key=lambda k: math.dist(PADS[k], a[:2])); sh.setdefault(k, []).append(np.array(ch[1][cp2[i]][:2]) - a[:2])
th = math.radians(25.696); ax = np.array([[math.cos(th), math.sin(th)], [-math.sin(th), math.cos(th)]])
for k, p in enumerate(PADS):
    ids = np.array([i for i in range(len(C)) if not used[i] and np.abs(ax @ (CE[i] - p)).max() < 5.9]); d = np.mean(sh[k], 0); print("pad", p, "shift", np.round(d, 3), "spread", np.round(np.ptp(sh[k], 0), 3), "faces", int(nf[ids].sum())); move(ids, (*p, 0), (*(np.array(p) + d), 0))
rest = [i for i in range(len(C)) if not used[i]]; print("left in place (drift corrected)", len(rest), "faces", int(nf[rest].sum()), "west leftovers", [np.round(CE[i], 1).tolist() for i in rest if CE[i][0] < -9775][:6]); print(dict(log), rep)
P3 = V[F]; UV = T[G]; keep = np.ones(len(F), bool)
# --- gate
a, b = np.array([-9793.704, -7095.055]), np.array([-9795.688, -7091.031]); L = np.linalg.norm(b - a); u = (b - a) / L; nrm = np.array([-u[1], u[0]])
add, addu, cuts = [], [], []; post = None; offs = []
for c in np.nonzero(fence)[0]:
    q = P3[C[c]]; s = (q[..., :2] - a) @ u; w = (q[..., :2] - a) @ nrm
    if abs(w).min() > 1.2 or s.max() < -.02 or s.min() > L + .02:
        continue
    if nf[c] == 10:
        offs.append(w.mean())
        if s.min() > -.05 and s.max() < L + .05:
            keep[C[c]] = False; log["post removed"] += 1
        continue
    for f in C[c]:
        s = (P3[f][:, :2] - a) @ u; w = (P3[f][:, :2] - a) @ nrm
        if abs(w).min() > 1.2 or s.max() <= .001 or s.min() >= L - .001:
            continue
        keep[f] = False; log["fence tris cut"] += 1; o_ = np.argsort(s)
        z = P3[f][:, 2]; A = np.c_[s, z, np.ones(3)]; X = np.linalg.solve(A, np.c_[P3[f], UV[f]])  # affine: (s, z) -> xyz, uv
        tri = Polygon(np.c_[s, z])
        from shapely.geometry import box as bx
        for part in (tri.intersection(bx(-99, 0, 0, 999)), tri.intersection(bx(L, 0, 99, 999))):
            if part.area > 1e-4:
                cuts.append(len(add))
                pc = list(part.exterior.coords)[:-1]; o3 = np.linalg.det(A[:, :3]); e = [np.r_[x, y, 1] @ X for x, y in pc]
                sg = np.sign(Polygon(np.c_[s, z]).exterior.is_ccw - .5) * np.sign(part.exterior.is_ccw - .5)
                e = e if sg > 0 else e[::-1]
                for k in range(1, len(e) - 1):
                    t3 = np.array([e[0], e[k], e[k + 1]]); add.append(t3[:, :3]); addu.append(t3[:, 3:])
off = float(np.median(offs)); print("gate", round(L, 3), "m, fence offset", round(off, 3), {k: v for k, v in log.items() if "fence" in k or "post" in k})
wp = [c for c in np.nonzero(fence)[0] if nf[c] == 10 and abs(hh[c] - 2.6) < .03]; pc = min(wp, key=lambda c: math.dist(CE[c], a)); pv, pu = P3[C[pc]], UV[C[pc]]
pcx = (pv.reshape(-1, 3)[:, :2].min(0) + pv.reshape(-1, 3)[:, :2].max(0)) / 2; pu0, pu1 = pu.reshape(-1, 2).min(0), pu.reshape(-1, 2).max(0)
at = lambda s: a + u * s + nrm * off
for s in (0.0, L):
    cuts.append(len(add))
    add += list(pv + np.r_[at(s) - pcx, 0]); addu += list(pu)
quads = [f for c in np.nonzero(fence)[0] if nf[c] != 10 for f in C[c] if 2.3 < np.ptp(P3[f][:, 2]) < 2.5 and np.linalg.norm(P3[f][0, :2] - a) < 40 and 2.2 < np.ptp((P3[f][:, :2] - a) @ u) < 2.6]
qf = max(quads, key=lambda f: np.ptp((P3[f][:, :2] - P3[f][0, :2]) @ u)); mate = [f for f in quads if len({tuple(np.round(x, 3)) for x in P3[f]} & {tuple(np.round(x, 3)) for x in P3[qf]}) == 2]
pan = [qf, min(mate, key=lambda f: abs(np.linalg.norm(np.cross(P3[f][1] - P3[f][0], P3[f][2] - P3[f][0])) - np.linalg.norm(np.cross(P3[qf][1] - P3[qf][0], P3[qf][2] - P3[qf][0]))))]
ps, pz = np.concatenate([(P3[f][:, :2] - a) @ u for f in pan]), np.concatenate([P3[f][:, 2] for f in pan]); print("sample panel width", round(np.ptp(ps), 2), "height", round(np.ptp(pz), 2))
LW = L / 2 - .07


def cuboid(s0, s1, z0, z1, t=.025):
    o = [at(s) + nrm * w for s in (s0, s1) for w in (-t, t)]; v = np.array([[*p, z] for p in o for z in (z0, z1)])
    f = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
    cuts.append(len(add))
    for t3 in f:
        p = v[list(t3)]; n = np.cross(p[1] - p[0], p[2] - p[0]); p = p if n @ (p.mean(0) - v.mean(0)) > 0 else p[::-1]
        add.append(p); m = (pu0 + pu1) / 2; r = (pu1 - pu0) * .4; l = np.array([p[1] - p[0], p[2] - p[0]]); l1, l2 = np.linalg.norm(l, axis=1); cs = l[0] @ l[1] / (l1 * l2); k = 1 / max(l1, l2)
        addu.append(np.array([m - r / 2, m - r / 2 + r * [l1 * k, 0], m - r / 2 + r * [l2 * k * cs, l2 * k * math.sqrt(max(0, 1 - cs * cs))]]))


z0, z1 = pz.min(), pz.max(); zb = max(z0, TOP + .05)
for s0 in (.05, L / 2 + .02):
    cuts.append(len(add))
    for f in pan:
        s = (P3[f][:, :2] - a) @ u; q = np.array([[*at(s0 + (x - ps.min()) / np.ptp(ps) * LW), zb + (z - z0) / (z1 - z0) * (z1 - zb)] for x, z in zip(s, P3[f][:, 2])]); add.append(q); addu.append(UV[f])
    for e in ((s0, s0 + .05, zb, z1), (s0 + LW - .05, s0 + LW, zb, z1), (s0 + .05, s0 + LW - .05, zb, zb + .05), (s0 + .05, s0 + LW - .05, z1 - .05, z1)):
        cuboid(*e)
for b_ in newl:
    ids, a_ = tmpl; c0 = np.array(Ln[lp[Lo.index(a_)]][:2]); t = math.radians(b_[2] - Ln[lp[Lo.index(a_)]][2]); R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    for i in ids:
        cuts.append(len(add)); q = P3[C[i]].copy(); q[..., :2] = (q[..., :2] - c0) @ R.T + b_[:2]; add += list(q); addu += list(UV[C[i]])
for fi, q in clones:
    cuts.append(len(add)); add += list(q); addu += list(UV[fi])
P3 = np.concatenate([P3[keep], np.array(add)]); UV = np.concatenate([UV[keep], np.array(addu)])
ar = np.linalg.norm(np.cross(P3[:, 1] - P3[:, 0], P3[:, 2] - P3[:, 0]), axis=1) / 2; print("GroundEl tris", len(P3), "was", len(F), "min area %.2e" % ar.min(), "old min %.2e" % (np.linalg.norm(np.cross(V0[F][:, 1] - V0[F][:, 0], V0[F][:, 2] - V0[F][:, 0]), axis=1).min() / 2))
VG, FG, _, _, MG = load(4); VG = VG.copy(); VG[:, :2] = fix(VG[:, :2])
pickle.dump(dict(el=(P3, UV, np.nonzero(keep)[0], cuts), glass=(VG[FG], MG[1][0][MG[1][1]])), open(W / "out/el_parts.pkl", "wb"))
