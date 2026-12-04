"""Reveals & openings metric (#2230): is every etalon opening closed at reveal depth with 4 reveal sides of own ID?

Pattern: n/a | new-case: ray-probe metric of window/door reveals on face fingerprints (stdlib only); input is the
`fingerprint` JSON of docs/research/cold-oks-sokolniki-2001/cold_oks_score.py (Blender headless).

Reference openings come from the ETALON (`detect_openings`): a vertical face group (same azimuth, same plane, shared
edges) of 0.3..30 m per side is an opening closure when (a) at least one of 5 probe rays shot at it from 1.5 m in front
reaches it unobstructed and (b) probes 8 cm outside at least 3 of its 4 edges hit a facade plane 0.03..0.80 m IN FRONT
of it (the recess). Detections that overlap (same azimuth, facade plane within 0.3 m, centre inside) keep the largest.

Per reference opening, the SAME probes run on the reference and on the candidate (candidate in the reference frame):
- closure: 5 rays (centre + 4 at 25/75 %) from 1 m in front of the etalon facade plane along -n; fewer than 3 hits
  within reveal depth + 0.30 m = `through` (see-through hole); median hit depth < 0.01 m = `flush` (opening filled
  with wall: a false closure where the etalon has an opening); |depth - etalon depth| <= 0.02 m = `ok`, else
  `wrong_depth`;
- sides: per side 3 rays from 4 cm inside the etalon edge toward it (max 8 cm) at 25/50/75 % of the reveal depth;
  a side is present when >= 2 of 3 hit a face that faces the opening; every side the etalon has must be present;
- own ID (per project, no fixed template): required only when the etalon's reveal label differs from both its
  facade and its closure label; the candidate's reveal label must then differ from the candidate facade/closure.
  Both facade labels use the detector's outside-edge reach and recess band, anchored to the reference recess base
  when scoring the candidate.
- invented: candidate detections matching no etalon opening (a recess where the etalon has a plain wall).
score = openings passing all three checks / (etalon openings + invented).

    python reveals_metric.py detect FP.json OUT.json
    python reveals_metric.py score REF_FP.json CAND_FP.json OUT.json [--align auto|none]

`--align auto` (default) translates the candidate by the bbox-MAX-corner difference (the roof top; ground skirts differ between versions) when it exceeds 1 m on any axis (frame
offset of a centred NPM) and reports the shift. OUT must not exist and must not be an input.
"""

from __future__ import annotations

import collections
import json
import math
import os
import sys
from pathlib import Path

FRONT_M = 1.5
OUTSIDE_M = 0.08
RECESS_MIN, RECESS_MAX = 0.03, 0.80
RECT_MIN, RECT_MAX = 0.3, 30.0
DEPTH_TOL_M = 0.02
FLUSH_M = 0.01
THROUGH_EXTRA_M = 0.30
SIDE_IN_M, SIDE_MAX_M = 0.04, 0.08
ALIGN_MIN_M = 1.0
CELL = 0.5
SIDES = ("left", "right", "bottom", "top")


class MetricError(ValueError):
    pass


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def normal_area(poly):
    n = (0.0, 0.0, 0.0)
    for i in range(1, len(poly) - 1):
        c = _cross(_sub(poly[i], poly[0]), _sub(poly[i + 1], poly[0]))
        n = (n[0] + c[0], n[1] + c[1], n[2] + c[2])
    ln = math.sqrt(_dot(n, n))
    return ((n[0] / ln, n[1] / ln, n[2] / ln), ln / 2) if ln > 1e-12 else (None, 0.0)


def faces_of(fp: dict, shift=(0.0, 0.0, 0.0)) -> list[tuple[list, str]]:
    faces = fp.get("faces") if isinstance(fp, dict) else None
    if not faces:
        raise MetricError("fingerprint has no faces")
    out = []
    for i, f in enumerate(faces):
        v = f.get("v")
        if not v or len(v) < 3:
            raise MetricError(f"face {i} has fewer than 3 vertices")
        poly = []
        for p in v:
            if len(p) != 3 or not all(isinstance(c, (int, float)) and math.isfinite(c) for c in p):
                raise MetricError(f"face {i} has a non-finite or malformed vertex {p!r}")
            poly.append((p[0] + shift[0], p[1] + shift[1], p[2] + shift[2]))
        label = f.get("label")
        if not isinstance(label, str):
            raise MetricError(f"face {i} has no material label")
        out.append((poly, label))
    return out


class Mesh:
    """Triangles + labels + normals with a uniform grid for short ray casts."""

    def __init__(self, faces):
        self.tris, self.labels, self.normals = [], [], []
        self.grid = collections.defaultdict(list)
        self.faces = faces
        for poly, label in faces:
            n, area = normal_area(poly)
            if n is None:
                continue
            for i in range(1, len(poly) - 1):
                t = (poly[0], poly[i], poly[i + 1])
                k = len(self.tris)
                self.tris.append(t)
                self.labels.append(label)
                self.normals.append(n)
                lo = [math.floor(min(p[a] for p in t) / CELL) for a in range(3)]
                hi = [math.floor(max(p[a] for p in t) / CELL) for a in range(3)]
                for x in range(lo[0], hi[0] + 1):
                    for y in range(lo[1], hi[1] + 1):
                        for z in range(lo[2], hi[2] + 1):
                            self.grid[(x, y, z)].append(k)

    def cast(self, o, d, tmax):
        """Nearest hit (dist, label, normal) of the ray o + s d, 0 < s <= tmax, or None."""
        cand = set()
        steps = max(1, int(math.ceil(tmax / (CELL * 0.25))))
        for i in range(steps + 1):
            s = tmax * i / steps
            p = (o[0] + d[0] * s, o[1] + d[1] * s, o[2] + d[2] * s)
            c = tuple(math.floor(p[a] / CELL) for a in range(3))
            cand.update(self.grid.get(c, ()))
        best = None
        for k in cand:
            a, b, c = self.tris[k]
            e1, e2 = _sub(b, a), _sub(c, a)
            h = _cross(d, e2)
            det = _dot(e1, h)
            if abs(det) < 1e-12:
                continue
            inv = 1.0 / det
            s_ = _sub(o, a)
            u = _dot(s_, h) * inv
            if u < -1e-7 or u > 1 + 1e-7:
                continue
            q = _cross(s_, e1)
            v = _dot(d, q) * inv
            if v < -1e-7 or u + v > 1 + 1e-7:
                continue
            t = _dot(e2, q) * inv
            if 1e-7 < t <= tmax + 1e-9 and (best is None or t < best[0]):
                best = (t, self.labels[k], self.normals[k])
        return best


def _frame(az):
    r = math.radians(az)
    n = (math.cos(r), math.sin(r), 0.0)
    tdir = (-math.sin(r), math.cos(r), 0.0)
    return n, tdir


def _pt(az, t, s, z):
    n, tdir = _frame(az)
    return (t * tdir[0] + s * n[0], t * tdir[1] + s * n[1], z)


def _mode(labels):
    return collections.Counter(labels).most_common(1)[0][0] if labels else None


def _components(faces):
    """Vertical face groups: same 1-degree azimuth bin, same plane (1 cm), shared edges (3 mm)."""
    groups = collections.defaultdict(list)
    for idx, (poly, _label) in enumerate(faces):
        n, area = normal_area(poly)
        if n is None or abs(n[2]) > 0.05 or area < 1e-6:
            continue
        az = round(math.degrees(math.atan2(n[1], n[0]))) % 360
        s = _dot(n, poly[0])
        groups[(az, round(s / 0.01))].append(idx)
    out = []
    for (az, _sk), idxs in groups.items():
        parent = {i: i for i in idxs}

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        seen = {}
        for i in idxs:
            rv = [tuple(round(c / 0.003) for c in p) for p in faces[i][0]]
            for a, b in zip(rv, rv[1:] + rv[:1]):
                key = (min(a, b), max(a, b))
                if key in seen:
                    parent[find(i)] = find(seen[key])
                else:
                    seen[key] = i
        comps = collections.defaultdict(list)
        for i in idxs:
            comps[find(i)].append(i)
        n, tdir = _frame(az)
        for members in comps.values():
            pts = [p for i in members for p in faces[i][0]]
            ts = [_dot(p, tdir) for p in pts]
            zs = [p[2] for p in pts]
            s = sum(_dot(p, n) for p in pts) / len(pts)
            out.append({"az": az, "s": s, "rect": [min(ts), max(ts), min(zs), max(zs)], "faces": len(members)})
    return out


def _closure_points(rect):
    t0, t1, z0, z1 = rect
    tm, zm = (t0 + t1) / 2, (z0 + z1) / 2
    pts = [(tm, zm)]
    for ft in (0.25, 0.75):
        for fz in (0.25, 0.75):
            pts.append((t0 + ft * (t1 - t0), z0 + fz * (z1 - z0)))
    return pts


def _outside_points(rect):
    t0, t1, z0, z1 = rect
    tm, zm = (t0 + t1) / 2, (z0 + z1) / 2
    return {"left": (t0 - OUTSIDE_M, zm), "right": (t1 + OUTSIDE_M, zm),
            "bottom": (tm, z0 - OUTSIDE_M), "top": (tm, z1 + OUTSIDE_M)}


def _outside_facade_hits(mesh, az, s_base, rect):
    """Yield outside-edge hits in the detector's recess band in front of the base plane."""
    n, _ = _frame(az)
    for t, z in _outside_points(rect).values():
        hit = mesh.cast(_pt(az, t, s_base + FRONT_M, z), (-n[0], -n[1], -n[2]), FRONT_M + 0.01)
        if hit is not None:
            recess = FRONT_M - hit[0]
            if RECESS_MIN <= recess <= RECESS_MAX:
                yield recess, hit[1]


def probe_closure(mesh, az, s_facade, rect, depth_ref):
    """Median closure depth behind the facade plane over 5 rays, the hit labels, and the hit count."""
    n, _ = _frame(az)
    tmax = 1.0 + depth_ref + THROUGH_EXTRA_M
    depths, labels = [], []
    for t, z in _closure_points(rect):
        h = mesh.cast(_pt(az, t, s_facade + 1.0, z), (-n[0], -n[1], -n[2]), tmax)
        if h is not None:
            depths.append(h[0] - 1.0)
            labels.append(h[1])
    if len(depths) < 3:
        return None, labels, len(depths)
    depths.sort()
    return depths[len(depths) // 2], labels, len(depths)


def probe_sides(mesh, az, s_closure, depth, rect):
    """Per side: present (>= 2 of 3 rays hit a face facing the opening) and hit labels."""
    n, tdir = _frame(az)
    t0, t1, z0, z1 = rect
    out = {}
    for side in SIDES:
        hits, labels = 0, []
        for j, f in enumerate((0.25, 0.5, 0.75)):
            s = s_closure + f * depth
            along = (0.25, 0.5, 0.75)[j]
            if side in ("left", "right"):
                z = z0 + along * (z1 - z0)
                t = t0 + SIDE_IN_M if side == "left" else t1 - SIDE_IN_M
                d = (-tdir[0], -tdir[1], 0.0) if side == "left" else tdir
                o = _pt(az, t, s, z)
            else:
                t = t0 + along * (t1 - t0)
                z = z0 + SIDE_IN_M if side == "bottom" else z1 - SIDE_IN_M
                d = (0.0, 0.0, -1.0) if side == "bottom" else (0.0, 0.0, 1.0)
                o = _pt(az, t, s, z)
            h = mesh.cast(o, d, SIDE_MAX_M)
            if h is not None and _dot(h[2], d) < 0:
                hits += 1
                labels.append(h[1])
        out[side] = {"present": hits >= 2, "labels": labels}
    return out


def detect_openings(fp: dict | None = None, mesh: Mesh | None = None, drops: list | None = None) -> list[dict]:
    """Etalon openings. A recess whose closure probe stops at the facade plane (median < FLUSH_M, e.g. a glass
    parapet in front of a recessed window) cannot be told from a flush fill: it goes to `drops` with its reason."""
    if mesh is None:
        mesh = Mesh(faces_of(fp))
    found = []
    dropped = []
    for c in _components(mesh.faces):
        t0, t1, z0, z1 = c["rect"]
        if not (RECT_MIN <= t1 - t0 <= RECT_MAX and RECT_MIN <= z1 - z0 <= RECT_MAX):
            continue
        az, s = c["az"], c["s"]
        n, _ = _frame(az)
        clear = False
        for t, z in _closure_points(c["rect"]):
            h = mesh.cast(_pt(az, t, s + FRONT_M, z), (-n[0], -n[1], -n[2]), FRONT_M + 0.01)
            if h is not None and abs(h[0] - FRONT_M) <= 0.005:
                clear = True
                break
        if not clear:
            continue
        facade_hits = list(_outside_facade_hits(mesh, az, s, c["rect"]))
        if len(facade_hits) < 3:
            continue
        deps = sorted(dep for dep, _ in facade_hits)
        depth = deps[len(deps) // 2]
        s_fac = s + depth
        cdepth, clabels, _hits = probe_closure(mesh, az, s_fac, c["rect"], depth)
        if cdepth is None:
            continue
        rec_o = {"az": az, "s_facade": round(s_fac, 5), "rect": [round(x, 5) for x in c["rect"]]}
        if cdepth < FLUSH_M:
            dropped.append({**rec_o, "depth": round(cdepth, 5), "recess": round(depth, 5),
                            "reason": "closure_in_facade_plane"})
            continue
        sides = probe_sides(mesh, az, s_fac - cdepth, cdepth, c["rect"])
        present = [k for k in SIDES if sides[k]["present"]]
        rlabels = [lab for k in present for lab in sides[k]["labels"]]
        found.append({**rec_o, "depth": round(cdepth, 5), "recess": round(depth, 5), "sides": present,
                      "facade_label": _mode([label for _, label in facade_hits]), "closure_label": _mode(clabels),
                      "reveal_label": _mode(rlabels)})
    found.sort(key=lambda o: -(o["rect"][1] - o["rect"][0]) * (o["rect"][3] - o["rect"][2]))
    kept = []
    for o in found:
        if not any(_same(o, k) for k in kept):
            kept.append(o)
    for i, o in enumerate(kept):
        o["id"] = i
    if drops is not None:
        for d in dropped:
            if not any(_same(d, k) for k in kept) and not any(_same(d, k) for k in drops):
                drops.append(d)
    return kept


def _same(a, b):
    daz = abs((a["az"] - b["az"] + 180) % 360 - 180)
    if daz > 10 or abs(a["s_facade"] - b["s_facade"]) > 0.3:
        return False

    def inside(p, q):
        t = (p["rect"][0] + p["rect"][1]) / 2
        z = (p["rect"][2] + p["rect"][3]) / 2
        return q["rect"][0] - 0.1 <= t <= q["rect"][1] + 0.1 and q["rect"][2] - 0.1 <= z <= q["rect"][3] + 0.1

    return inside(a, b) or inside(b, a)


def _bbox_max(faces):
    return [max(p[a] for poly, _ in faces for p in poly) for a in range(3)]


def score(ref_fp: dict, cand_fp: dict, align: str = "auto", ref_openings: list | None = None) -> dict:
    ref_faces = faces_of(ref_fp)
    cand_faces = faces_of(cand_fp)
    if align not in ("auto", "none"):
        raise MetricError(f"unknown align mode {align!r}")
    shift = [0.0, 0.0, 0.0]
    if align == "auto":
        rlo, clo = _bbox_max(ref_faces), _bbox_max(cand_faces)
        diff = [rlo[a] - clo[a] for a in range(3)]
        if max(abs(x) for x in diff) > ALIGN_MIN_M:
            shift = [round(x, 4) for x in diff]
            cand_faces = [([(p[0] + shift[0], p[1] + shift[1], p[2] + shift[2]) for p in poly], lab)
                          for poly, lab in cand_faces]
    ref_mesh = Mesh(ref_faces)
    ref_drops: list = []
    ops = ref_openings if ref_openings is not None else detect_openings(mesh=ref_mesh, drops=ref_drops)
    if not ops:
        raise MetricError("reference has no detectable openings: cannot score")
    cand_mesh = Mesh(cand_faces)
    recs = []
    parts = collections.Counter()
    for o in ops:
        az, rect, dref = o["az"], o["rect"], o["depth"]
        own_required = o["reveal_label"] is not None and o["reveal_label"] not in (o["facade_label"], o["closure_label"])
        recess = o.get("recess", dref)
        cdepth, clabels, hits = probe_closure(cand_mesh, az, o["s_facade"], rect, recess)
        if cdepth is None:
            closure = "through"
        elif cdepth < FLUSH_M:
            closure = "flush"
        elif abs(cdepth - dref) <= DEPTH_TOL_M + 1e-9:
            closure = "ok"
        else:
            closure = "wrong_depth"
        sides = probe_sides(cand_mesh, az, o["s_facade"] - dref, dref, rect)
        missing = [k for k in o["sides"] if not sides[k]["present"]]
        cand_reveal = _mode([lab for k in o["sides"] if sides[k]["present"] for lab in sides[k]["labels"]])
        s_base = o["s_facade"] - recess
        flabels = [label for _, label in _outside_facade_hits(cand_mesh, az, s_base, rect)]
        cand_facade, cand_closure = _mode(flabels), _mode(clabels)
        id_fail = None
        if own_required:
            if cand_reveal is None:
                id_fail = "no reveal faces"
            elif cand_reveal == cand_facade:
                id_fail = f"reveal label {cand_reveal} = facade label"
            elif cand_reveal == cand_closure:
                id_fail = f"reveal label {cand_reveal} = closure label"
        ok = closure == "ok" and not missing and id_fail is None
        parts[closure] += 1
        parts["sides_ok"] += not missing
        parts["id_ok"] += id_fail is None
        parts["passed"] += ok
        recs.append({"id": o["id"], "az": az, "rect": rect, "etalon_depth": dref,
                     "depth": None if cdepth is None else round(cdepth, 4), "closure_hits": hits,
                     "closure": closure, "missing_sides": missing, "own_id_required": own_required,
                     "reveal_label": cand_reveal, "facade_label": cand_facade, "closure_label": cand_closure,
                     "id_fail": id_fail, "pass": ok})
    invented = [c for c in detect_openings(mesh=cand_mesh) if not any(_same(c, o) for o in ops)]
    n_ref = len(ops)
    return {
        "score": round(parts["passed"] / (n_ref + len(invented)), 4),
        "shift": shift,
        "parts": {"openings": n_ref, "passed": parts["passed"], "closed_ok": parts["ok"],
                  "through": parts["through"], "flush": parts["flush"], "wrong_depth": parts["wrong_depth"],
                  "sides_ok": parts["sides_ok"], "id_ok": parts["id_ok"],
                  "own_id_required": sum(1 for r in recs if r["own_id_required"]), "invented": len(invented),
                  "ref_dropped": len(ref_drops)},
        "openings": recs,
        "invented": invented,
        "ref_dropped": ref_drops,
    }


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise MetricError(f"cannot read {p}: {e}") from e


def _write(out: Path, inputs: list[Path], data: dict) -> None:
    ro = os.path.realpath(out)
    partial = Path(str(out) + ".partial")
    for p in inputs:
        if os.path.realpath(p) in (ro, os.path.realpath(partial)):
            raise MetricError(f"output {out} resolves to input {p}")
    if out.exists() or partial.exists():
        raise MetricError(f"output {out} (or its .partial) already exists")
    partial.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(partial, out)


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 3 and argv[0] == "detect":
            src, out = Path(argv[1]), Path(argv[2])
            _guard(out, [src])
            ops = detect_openings(_load(src))
            _write(out, [src], {"source": str(src), "openings": ops})
            print(f"detect {src}: {len(ops)} openings")
            return 0
        if len(argv) in (4, 6) and argv[0] == "score":
            ref, cand, out = Path(argv[1]), Path(argv[2]), Path(argv[3])
            align = "auto"
            if len(argv) == 6:
                if argv[4] != "--align":
                    raise MetricError(f"unknown option {argv[4]}")
                align = argv[5]
            _guard(out, [ref, cand])
            r = score(_load(ref), _load(cand), align=align)
            r["reference"], r["candidate"] = str(ref), str(cand)
            _write(out, [ref, cand], r)
            print(f"score {r['score']} parts {json.dumps(r['parts'])} shift {r['shift']}")
            return 0
        print(__doc__, file=sys.stderr)
        return 2
    except MetricError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def _guard(out: Path, inputs: list[Path]) -> bool:
    ro = os.path.realpath(out)
    for p in inputs:
        if os.path.realpath(p) == ro:
            raise MetricError(f"output {out} resolves to input {p}")
    if out.exists():
        raise MetricError(f"output {out} already exists")
    return True


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
