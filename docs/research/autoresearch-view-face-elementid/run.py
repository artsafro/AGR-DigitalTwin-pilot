"""#179 OBSERVE harness: view -> face by Revit ElementId join (DWG sheet block names), view names hidden.

Contract: docs/research/autoresearch-view-face-elementid.md (frozen in 408671b5 before any scoring).
Usage: uv run --offline --extra cad python docs/research/autoresearch-view-face-elementid/run.py <out dir> [--runs 3]
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import ezdxf
from ezdxf import bbox

INPUTS = {
    "L01": ("C:/x/kpp1/r1209/dxf/L01.dxf", "f2b6dda8e93ad7d692efbeed78520bdb2bfd981d078c06a413f64bd687006111"),
    "L02": ("C:/x/ev_t_12b1fbb1/dxf/L02.dxf", "59977aea4a5fa4f4433e2531ca0fca4208020e6d34ea63587d5e21e5663e2c9d"),
    "L03": ("C:/x/kpp1/r1209/dxf/L03.dxf", "72f9397e6d924c0595379464ff70505208730952f94fbcbe13e9751af8910406"),
}
FACES = [0, 90, 180, 270]
GT_L01_X = {"1-4": (0, 27000, 270), "4-1": (43955, 70955, 90), "В-А": (81848, 92848, 180), "А-В": (102956, 113956, 0)}
GT_L02_NAME = {"1-4": 270, "4-1": 90, "В-А": 180, "А-В": 0}
GAP = 3000.0
FRACTIONS = (0.25, 0.4, 0.6)
POSITIONS = (0.0, 0.5, 1.0)
SEED = 179
DRAWS = 500
INLIER_MM = 600.0
MIN_POINTS = 4
MIN_INLIER_SHARE = 0.6
SCALE_TOL = 0.05
ANGLE_TOL = 10.0
MAX_MEDIAN_RES = 300.0
D1_MARGIN = 0.2
VARIANT = sys.argv[sys.argv.index("--variant") + 1] if "--variant" in sys.argv else "E"
# rightmost "-<id>-" token: numeric ElementId or anonymous V<n>; everything after it is the (hidden) view name
ID_RE = re.compile(r"-(\d{3,9}|V\d+)-(?!.*-(?:\d{3,9}|V\d+)-)")


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def preflight() -> dict:
    got = {}
    for key, (path, want) in INPUTS.items():
        got[key] = sha256(path)
        if got[key] != want:
            raise SystemExit(f"preflight: {key} {path} sha256 {got[key]} != {want}")
    return got


def read_inserts(path: str) -> list[dict]:
    """Insert records: id, hidden view name (truth only), geometry centre (x, y)."""
    doc = ezdxf.readfile(path)
    cache = bbox.Cache()
    rows = []
    for e in doc.modelspace().query("INSERT"):
        m = ID_RE.search(e.dxf.name)
        if not m:
            continue
        ext = bbox.extents([e], cache=cache)
        if not ext.has_data:
            continue
        c = ext.center
        rows.append({"id": m.group(1), "hidden_view": e.dxf.name[m.end():], "x": c.x, "y": c.y})
    return rows


def gap_clusters(rows: list[dict]) -> list[list[dict]]:
    rows = sorted(rows, key=lambda r: r["x"])
    out, cur = [], [rows[0]]
    for r in rows[1:]:
        if r["x"] - cur[-1]["x"] > GAP:
            out.append(cur)
            cur = []
        cur.append(r)
    out.append(cur)
    return out


def plan_points(rows: list[dict]) -> tuple[dict, tuple]:
    plan = max(gap_clusters(rows), key=len)
    acc = defaultdict(list)
    for r in plan:
        if r["id"].isdigit():
            acc[r["id"]].append((r["x"], r["y"]))
    pts = {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for k, v in acc.items()}
    xs = [p[0] for p in pts.values()]
    ys = [p[1] for p in pts.values()]
    centre = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    return pts, centre


def lstsq3(rows):
    """x = c1*px + c2*py + b, normal equations (3x3)."""
    s = [[0.0] * 3 for _ in range(3)]
    t = [0.0] * 3
    for x, px, py in rows:
        v = (px, py, 1.0)
        for i in range(3):
            t[i] += v[i] * x
            for j in range(3):
                s[i][j] += v[i] * v[j]
    # Gaussian elimination
    a = [s[i][:] + [t[i]] for i in range(3)]
    for i in range(3):
        p = max(range(i, 3), key=lambda k: abs(a[k][i]))
        if abs(a[p][i]) < 1e-9:
            return None
        a[i], a[p] = a[p], a[i]
        for k in range(3):
            if k != i:
                f = a[k][i] / a[i][i]
                for j in range(i, 4):
                    a[k][j] -= f * a[i][j]
    return tuple(a[i][3] / a[i][i] for i in range(3))


def fit(pairs, rng):
    best = None
    n = len(pairs)
    for _ in range(DRAWS):
        sol = lstsq3(rng.sample(pairs, 3))
        if sol is None:
            continue
        c1, c2, b = sol
        inl = [p for p in pairs if abs(p[0] - (c1 * p[1] + c2 * p[2] + b)) <= INLIER_MM]
        if best is None or len(inl) > len(best):
            best = inl
    if not best or len(best) < 3:
        return None
    sol = lstsq3(best)
    if sol is None:
        return None
    c1, c2, b = sol
    res = sorted(abs(p[0] - (c1 * p[1] + c2 * p[2] + b)) for p in best)
    return {"c1": c1, "c2": c2, "inliers": len(best), "pairs": n, "median_res": res[len(res) // 2], "pts": best}


def decide(view_rows, plan, centre, rng, mirror=False, shuffle=False, foreign=False):
    pts = plan
    if shuffle:
        keys = sorted(plan)
        vals = [plan[k] for k in keys]
        random.Random(SEED).shuffle(vals)
        pts = dict(zip(keys, vals))
    acc = defaultdict(list)
    for r in view_rows:
        if not r["id"].isdigit():
            continue
        vid = str(int(r["id"]) + 1) if foreign else r["id"]
        if vid in pts:
            acc[vid].append(-r["x"] if mirror else r["x"])
    pairs = [(sum(v) / len(v), pts[k][0], pts[k][1]) for k, v in sorted(acc.items())]
    info = {"pairs": len(pairs), "distinct_points": len({(round(p[1]), round(p[2])) for p in pairs})}
    if info["distinct_points"] < MIN_POINTS:
        return None, {**info, "why": "few_points", "fit_pass": False}
    if VARIANT == "D1":
        return decide_d1(pairs, centre, info)
    f = fit(pairs, rng)
    if f is None:
        return None, {**info, "why": "no_fit", "fit_pass": False}
    scale = math.hypot(f["c1"], f["c2"])
    az = math.degrees(math.atan2(-f["c1"], f["c2"])) % 360  # right = (-sin az, cos az)
    face = min(FACES, key=lambda a: abs((az - a + 180) % 360 - 180))
    dev = abs((az - face + 180) % 360 - 180)
    info.update(az=round(az, 3), face=face, dev=round(dev, 3), scale=round(scale, 4), inliers=f["inliers"],
                median_res=round(f["median_res"], 1))
    fit_ok = (f["inliers"] >= MIN_INLIER_SHARE * len(pairs) and abs(scale - 1) <= SCALE_TOL and dev <= ANGLE_TOL
              and f["median_res"] <= MAX_MEDIAN_RES)
    info["fit_pass"] = fit_ok
    if not fit_ok:
        return None, {**info, "why": "fit_gate"}
    nx, ny = math.cos(math.radians(face)), math.sin(math.radians(face))
    side = sum((p[1] - centre[0]) * nx + (p[2] - centre[1]) * ny for p in f["pts"]) / len(f["pts"])
    info["side_mm"] = round(side, 1)
    if side <= 0:
        return None, {**info, "why": "side_gate"}
    return face, {**info, "why": "answer"}


def decide_d1(pairs, centre, info):
    """Diagnostic D1: fixed scale 1, per-face offset vote (median), registered in the contract before running."""
    votes = {}
    for az in FACES:
        rx, ry = -math.sin(math.radians(az)), math.cos(math.radians(az))
        e = [p[0] - (p[1] * rx + p[2] * ry) for p in pairs]
        b = sorted(e)[len(e) // 2]
        inl = [p for p, ei in zip(pairs, e) if abs(ei - b) <= INLIER_MM]
        votes[az] = inl
    order = sorted(FACES, key=lambda a: (-len(votes[a]), a))
    face, runner = order[0], order[1]
    inl = votes[face]
    share = len(inl) / len(pairs)
    margin = share - len(votes[runner]) / len(pairs)
    distinct = len({(round(p[1]), round(p[2])) for p in inl})
    info.update(face=face, share=round(share, 4), margin=round(margin, 4), inliers=len(inl), inlier_distinct=distinct)
    fit_ok = distinct >= MIN_POINTS and share >= MIN_INLIER_SHARE and margin >= D1_MARGIN
    info["fit_pass"] = fit_ok
    if not fit_ok:
        return None, {**info, "why": "fit_gate"}
    nx, ny = math.cos(math.radians(face)), math.sin(math.radians(face))
    side = sum((p[1] - centre[0]) * nx + (p[2] - centre[1]) * ny for p in inl) / len(inl)
    info["side_mm"] = round(side, 1)
    if side <= 0:
        return None, {**info, "why": "side_gate"}
    return face, {**info, "why": "answer"}


def views(sheet, rows):
    out = []
    for cl in gap_clusters(rows):
        names = Counter(r["hidden_view"] for r in cl)
        name, cnt = names.most_common(1)[0]
        x0, x1 = min(r["x"] for r in cl), max(r["x"] for r in cl)
        if sheet == "L01":
            ov = {k: max(0.0, min(x1, b) - max(x0, a)) for k, (a, b, _) in GT_L01_X.items()}
            key = max(ov, key=ov.get)
            truth = GT_L01_X[key][2] if ov[key] > 0 else None
        else:
            key = next((k for k in GT_L02_NAME if name.startswith(f"О_АР_Ф_{k}")), None)
            truth = GT_L02_NAME.get(key)
        out.append({"sheet": sheet, "label": key, "truth": truth, "purity": round(cnt / len(cl), 4),
                    "n": len(cl), "x0": x0, "x1": x1, "rows": cl})
    return out


def one_run():
    t0 = time.perf_counter()
    data = {k: read_inserts(p) for k, (p, _) in INPUTS.items()}
    t_parse = time.perf_counter() - t0
    plan, centre = plan_points(data["L03"])
    rng = random.Random(SEED)
    out = []
    vlist = []
    for sheet in ("L01", "L02"):
        vlist += views(sheet, data[sheet])
    for v in vlist:
        if v["truth"] is None:
            out.append({"sheet": v["sheet"], "view": v["label"], "case": "untruthed", "n": v["n"]})
            continue
        width = v["x1"] - v["x0"]
        cases = [("full", v["rows"], {}), ("mirror", v["rows"], {"mirror": True}),
                 ("shuffle", v["rows"], {"shuffle": True}), ("foreign", v["rows"], {"foreign": True})]
        for fr in FRACTIONS:
            ln = fr * width
            for pos in POSITIONS:
                a = v["x0"] + pos * (width - ln)
                cases.append((f"crop{int(fr * 100)}@{pos}", [r for r in v["rows"] if a <= r["x"] <= a + ln], {}))
        for case, rows, kw in cases:
            pick, info = decide(rows, plan, centre, rng, **kw)
            kind = case if not case.startswith("crop") else "crop"
            perturb = kind in ("mirror", "shuffle", "foreign")
            verdict = "abstain" if pick is None else ("wrong" if perturb or pick != v["truth"] else "correct")
            out.append({"sheet": v["sheet"], "view": v["label"], "truth": v["truth"], "purity": v["purity"],
                        "case": case, "kind": kind, "pick": pick, "verdict": verdict, **info})
    return out, {"parse_s": round(t_parse, 3), "total_s": round(time.perf_counter() - t0, 3),
                 "plan_ids": len(plan), "plan_centre": [round(centre[0], 1), round(centre[1], 1)],
                 "views": [{k: v[k] for k in ("sheet", "label", "truth", "purity", "n")} for v in vlist]}


def summarize(rows):
    s = defaultdict(Counter)
    for r in rows:
        if "verdict" in r:
            s[f"{r['sheet']}.{r['kind']}"][r["verdict"]] += 1
            s[f"all.{r['kind']}"][r["verdict"]] += 1
            if r["kind"] == "mirror" and r.get("why") == "side_gate":
                s["all.mirror"]["exercised_side_gate"] += 1
    return {k: dict(v) for k, v in sorted(s.items())}


def main():
    out = Path(sys.argv[1])
    runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 3
    out.mkdir(parents=True, exist_ok=False)
    hashes = preflight()
    series = []
    for i in range(runs):
        rows, meta = one_run()
        payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, default=lambda o: None)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        (out / f"run{i + 1}.json").write_text(json.dumps({"meta": meta, "summary": summarize(rows), "rows": rows},
                                                         ensure_ascii=False, indent=1, default=lambda o: None),
                                              encoding="utf-8")
        series.append({"run": i + 1, "payload_sha256": digest, **meta, "summary": summarize(rows)})
        print(f"run {i + 1}: {meta['total_s']} s payload {digest[:16]}", flush=True)
    walls = sorted(s["total_s"] for s in series)
    receipt = {"schema": "view-face-elementid-receipt/1", "card": "t_12b1fbb1 (#179)", "variant": VARIANT,
               "harness_sha256": sha256(__file__), "inputs": {
        k: {"path": INPUTS[k][0], "sha256": hashes[k]} for k in INPUTS},
        "identical_payloads": len({s["payload_sha256"] for s in series}) == 1,
        "wall_s": {"median": walls[len(walls) // 2], "spread": round(walls[-1] - walls[0], 3)},
        "series": series}
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(series[0]["summary"], ensure_ascii=False))
    print("identical", receipt["identical_payloads"], "wall", receipt["wall_s"])


if __name__ == "__main__":
    main()
