"""#181 OBSERVE harness: view -> face by id-free 3D point registration (Revit DWG inserts vs Revit FBX census bboxes).

Contract: docs/research/autoresearch-view-face-pointreg.md (frozen in e837bd9b, Amendment A before any scoring).
Usage: uv run --offline --extra cad python docs/research/autoresearch-view-face-pointreg/run.py <out dir> [--runs 3]
       [--variant PV|P] [--census-dir <dir with <group>.objects.json>]
View names are read only to label truth (#179 views()); ElementIds are not used.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

INPUTS = {
    "L01": ("C:/x/kpp1/r1209/dxf/L01.dxf", "f2b6dda8e93ad7d692efbeed78520bdb2bfd981d078c06a413f64bd687006111"),
    "L02": ("C:/x/ev_t_12b1fbb1/dxf/L02.dxf", "59977aea4a5fa4f4433e2531ca0fca4208020e6d34ea63587d5e21e5663e2c9d"),
    "L03": ("C:/x/kpp1/r1209/dxf/L03.dxf", "72f9397e6d924c0595379464ff70505208730952f94fbcbe13e9751af8910406"),
}
CENSUS_DIR = "C:/Users/artsafro/AGR-DigitalTwin/.claude/worktrees/laughing-hawking-e62961/jobs/KPP1/outputs/census-v001"
CENSUS = {  # <group>.objects.json SHA-256; walls_int excluded (interior)
    "curtain": "c486ee9f10963a590409affe440a4ee9c8906cbcb708765a3ac005e12425d0e3",
    "floors": "2426a468684d00a8f07d56d8bb565ae1ff2514559f1e27d403dc1f6eacd1286f",
    "generic": "6eb1537c1d62d6ff18b449041e1f03c36f215de4a84cece66c59aada909fc7b3",
    "openings": "5cdf48050ca844cff05c2af8ede7ad11c6b9107d912745f9fc4900b430293af8",
    "roofs": "9ef357449fc28d71cc81944ae6b5bc2a75e347a4db06c5f1410a33241f1746df",
    "stairs_rails_equip": "bbb77703146c82e5081472c169a5cff57d0005123443bd0f7e47ebaa14599aa4",
    "walls_ext": "46c328dabf0f5bedb00d6fca251a8fd7fc21454a192d8cdaa8ced41cd8f6824a",
}
FACES = [0, 90, 180, 270]
GT_L01_X = {"1-4": (0, 27000, 270), "4-1": (43955, 70955, 90), "В-А": (81848, 92848, 180), "А-В": (102956, 113956, 0)}
GT_L02_NAME = {"1-4": 270, "4-1": 90, "В-А": 180, "А-В": 0}
GAP = 3000.0
FRACTIONS = (0.25, 0.4, 0.6)
POSITIONS = (0.0, 0.5, 1.0)
MIN_EXTENT = 50.0
SIZE_TOL = 150.0
POS_TOL = 150.0
BIN = 200.0
MIN_POINTS = 4
MIN_SHARE = 0.6
MARGIN = 0.2
FRAME_TOL = 600.0
FRAME_MARGIN = 0.1
OCCLUDE_MM = 100.0
ID_RE = re.compile(r"-(\d{3,9}|V\d+)-(?!.*-(?:\d{3,9}|V\d+)-)")


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


VARIANT = arg("--variant", "PV")


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def preflight(census_dir: str) -> dict:
    got = {}
    for key, (path, want) in INPUTS.items():
        got[key] = sha256(path)
        if got[key] != want:
            raise SystemExit(f"preflight: {key} {path} sha256 {got[key]} != {want}")
    for g, want in CENSUS.items():
        p = f"{census_dir}/{g}.objects.json"
        got[g] = sha256(p)
        if got[g] != want:
            raise SystemExit(f"preflight: census {p} sha256 {got[g]} != {want}")
    return got


def read_inserts(path: str) -> list[dict]:
    """Insert records: hidden view name (truth only), geometry centre and extent (mm). The id is not kept."""
    import ezdxf
    from ezdxf import bbox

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
        c, s = ext.center, ext.size
        rows.append({"hidden_view": e.dxf.name[m.end():], "x": c.x, "y": c.y, "w": s.x, "h": s.y})
    return rows


def read_census(census_dir: str) -> list[tuple]:
    boxes = []
    for g in CENSUS:
        for o in json.loads(Path(f"{census_dir}/{g}.objects.json").read_text(encoding="utf-8-sig")):
            mn, mx = o["min"], o["max"]
            boxes.append(tuple(v * 1000.0 for v in (*mn, *mx)))
    return sorted(boxes)


def gap_clusters(rows):
    rows = sorted(rows, key=lambda r: (r["x"], r["y"]))
    out, cur = [], [rows[0]]
    for r in rows[1:]:
        if r["x"] - cur[-1]["x"] > GAP:
            out.append(cur)
            cur = []
        cur.append(r)
    out.append(cur)
    return out


def vote(drawn, model, tol_pos, size_ok):
    """drawn/model: (a, b, w, h). Returns (t, matched drawn indices) for the best 200 mm translation bin."""
    bins = defaultdict(list)
    for i, (a, b, w, h) in enumerate(drawn):
        for (u, z, mw, mh) in model:
            if size_ok and (abs(w - mw) > SIZE_TOL or abs(h - mh) > SIZE_TOL):
                continue
            bins[(math.floor((u - a) / BIN), math.floor((z - b) / BIN))].append((u - a, z - b))
    if not bins:
        return None, set()
    best = max(sorted(bins), key=lambda k: sum(len(bins.get((k[0] + i, k[1] + j), ())) for i in (-1, 0, 1)
                                               for j in (-1, 0, 1)))
    votes = [v for i in (-1, 0, 1) for j in (-1, 0, 1) for v in bins.get((best[0] + i, best[1] + j), ())]
    t = (statistics.median(v[0] for v in votes), statistics.median(v[1] for v in votes))
    matched = set()
    for i, (a, b, w, h) in enumerate(drawn):
        for (u, z, mw, mh) in model:
            if size_ok and (abs(w - mw) > SIZE_TOL or abs(h - mh) > SIZE_TOL):
                continue
            if abs(u - a - t[0]) <= tol_pos and abs(z - b - t[1]) <= tol_pos:
                matched.add(i)
                break
    return t, matched


def face_points(boxes, az, visible=False):
    """Project census boxes on face az: (u, z, w, h) mm. visible=True (variant PV) drops a box whose projected centre
    is covered by another box lying entirely in front of it (back depth > its front depth + OCCLUDE_MM)."""
    rx, ry = -math.sin(math.radians(az)), math.cos(math.radians(az))
    nx, ny = math.cos(math.radians(az)), math.sin(math.radians(az))
    rec = []
    for x0, y0, z0, x1, y1, z1 in boxes:
        us = (x0 * rx + y0 * ry, x1 * rx + y1 * ry, x0 * rx + y1 * ry, x1 * rx + y0 * ry)
        ds = (x0 * nx + y0 * ny, x1 * nx + y1 * ny, x0 * nx + y1 * ny, x1 * nx + y0 * ny)
        rec.append((min(us), max(us), z0, z1, min(ds), max(ds)))
    pts = []
    for i, (u0, u1, z0, z1, d0, d1) in enumerate(rec):
        uc, zc = (u0 + u1) / 2, (z0 + z1) / 2
        if visible and any(j != i and b[0] <= uc <= b[1] and b[2] <= zc <= b[3] and b[4] > d1 + OCCLUDE_MM
                           for j, b in enumerate(rec)):
            continue
        pts.append((round(uc, 3), zc, round(u1 - u0, 3), z1 - z0))
    return pts


def frame_check(plan_rows, boxes):
    """L03 plan insert centres vs census XY centres under 8 orientations; identity must win (no elevation truth)."""
    drawn = [(r["x"], r["y"], 0.0, 0.0) for r in plan_rows]
    scores = {}
    for rot in (0, 90, 180, 270):
        for mir in (False, True):
            c, s = round(math.cos(math.radians(rot))), round(math.sin(math.radians(rot)))
            model = []
            for x0, y0, _, x1, y1, _ in boxes:
                x, y = (x0 + x1) / 2, (y0 + y1) / 2
                if mir:
                    x = -x
                model.append((c * x - s * y, s * x + c * y, 0.0, 0.0))
            _, matched = vote(drawn, model, FRAME_TOL, size_ok=False)
            scores[f"rot{rot}{'m' if mir else ''}"] = round(len(matched) / len(drawn), 4)
    order = sorted(scores, key=lambda k: (-scores[k], k))
    ok = order[0] == "rot0" and scores["rot0"] - scores[order[1]] >= FRAME_MARGIN
    return ok, scores


def decide(rows, faces, mirror=False, flip=False):
    drawn = [(-r["x"] if mirror else r["x"], -r["y"] if flip else r["y"], r["w"], r["h"]) for r in rows
             if r["w"] >= MIN_EXTENT and r["h"] >= MIN_EXTENT]
    info = {"drawn": len(drawn)}
    if len(drawn) < MIN_POINTS:
        return None, {**info, "why": "few_points", "exercised": False}
    shares = {}
    for az in FACES:
        _, matched = vote(drawn, faces[az], POS_TOL, size_ok=True)
        shares[az] = (len(matched) / len(drawn), len(matched))
    order = sorted(FACES, key=lambda a: (-shares[a][0], a))
    face, runner = order[0], order[1]
    share, n = shares[face]
    margin = share - shares[runner][0]
    info.update(face=face, share=round(share, 4), margin=round(margin, 4), matched=n,
                shares={str(a): round(shares[a][0], 4) for a in FACES}, exercised=share > 0)
    if n < MIN_POINTS or share < MIN_SHARE or margin < MARGIN:
        return None, {**info, "why": "gate"}
    return face, {**info, "why": "answer"}


def views(sheet, rows):
    out = []
    for cl in gap_clusters(rows):
        name, cnt = Counter(r["hidden_view"] for r in cl).most_common(1)[0]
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


def one_run(census_dir):
    t0 = time.perf_counter()
    data = {k: read_inserts(p) for k, (p, _) in INPUTS.items()}
    boxes = read_census(census_dir)
    t_parse = time.perf_counter() - t0
    plan_rows = max(gap_clusters(data["L03"]), key=len)
    frame_ok, frame_scores = frame_check(plan_rows, boxes)
    meta = {"parse_s": round(t_parse, 3), "census_boxes": len(boxes), "plan_points": len(plan_rows),
            "frame_ok": frame_ok, "frame_scores": frame_scores}
    if not frame_ok:
        meta["total_s"] = round(time.perf_counter() - t0, 3)
        return [{"case": "frame_unverified"}], meta
    faces = {az: face_points(boxes, az, visible=VARIANT == "PV") for az in FACES}
    out, vlist = [], []
    for sheet in ("L01", "L02"):
        vlist += views(sheet, data[sheet])
    for v in vlist:
        if v["truth"] is None:
            out.append({"sheet": v["sheet"], "view": v["label"], "case": "untruthed", "n": v["n"]})
            continue
        width = v["x1"] - v["x0"]
        cases = [("full", v["rows"], {}), ("mirror", v["rows"], {"mirror": True}), ("flip", v["rows"], {"flip": True})]
        for fr in FRACTIONS:
            ln = fr * width
            for pos in POSITIONS:
                a = v["x0"] + pos * (width - ln)
                cases.append((f"crop{int(fr * 100)}@{pos}", [r for r in v["rows"] if a <= r["x"] <= a + ln], {}))
        for case, rows, kw in cases:
            pick, info = decide(rows, faces, **kw)
            kind = "crop" if case.startswith("crop") else case
            perturb = kind in ("mirror", "flip")
            verdict = "abstain" if pick is None else ("wrong" if perturb or pick != v["truth"] else "correct")
            out.append({"sheet": v["sheet"], "view": v["label"], "truth": v["truth"], "purity": v["purity"],
                        "case": case, "kind": kind, "pick": pick, "verdict": verdict, **info})
    meta["total_s"] = round(time.perf_counter() - t0, 3)
    meta["views"] = [{k: v[k] for k in ("sheet", "label", "truth", "purity", "n")} for v in vlist]
    return out, meta


def summarize(rows):
    s = defaultdict(Counter)
    for r in rows:
        if "verdict" in r:
            for key in (f"{r['sheet']}.{r['kind']}", f"all.{r['kind']}"):
                s[key][r["verdict"]] += 1
                if r.get("exercised"):
                    s[key]["exercised"] += 1
    return {k: dict(v) for k, v in sorted(s.items())}


def main():
    out = Path(sys.argv[1])
    runs = int(arg("--runs", 3))
    census_dir = arg("--census-dir", CENSUS_DIR)
    out.mkdir(parents=True, exist_ok=False)
    hashes = preflight(census_dir)
    series = []
    for i in range(runs):
        rows, meta = one_run(census_dir)
        payload = json.dumps(rows, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        summary = summarize(rows)
        (out / f"run{i + 1}.json").write_text(json.dumps({"meta": meta, "summary": summary, "rows": rows},
                                                         ensure_ascii=False, indent=1), encoding="utf-8")
        series.append({"run": i + 1, "payload_sha256": digest, **meta, "summary": summary})
        print(f"run {i + 1}: {meta['total_s']} s frame_ok={meta['frame_ok']} payload {digest[:16]}", flush=True)
    walls = sorted(s["total_s"] for s in series)
    receipt = {"schema": "view-face-pointreg-receipt/1", "card": "t_6cb2d7d1 (#181)", "variant": VARIANT,
               "harness_sha256": sha256(__file__), "census_dir": census_dir,
               "inputs": {k: {"path": INPUTS[k][0], "sha256": hashes[k]} for k in INPUTS},
               "census": {g: hashes[g] for g in CENSUS},
               "identical_payloads": len({s["payload_sha256"] for s in series}) == 1,
               "wall_s": {"median": walls[len(walls) // 2], "spread": round(walls[-1] - walls[0], 3)},
               "series": series}
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(series[0]["frame_scores"]), json.dumps(series[0]["summary"], ensure_ascii=False))
    print("identical", receipt["identical_payloads"], "wall", receipt["wall_s"])


if __name__ == "__main__":
    main()
