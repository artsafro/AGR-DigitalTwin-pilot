"""#187 — frozen #185 OF (MV visibility + size-orphan filter + #181 decide) transferred UNCHANGED to PSU275 (OBSERVE).

Out-of-sample transfer of the KPP1-tuned stack to a second Revit-album / Revit-FBX pair (TEC26 PSU275 main building,
Фасады.dwg + 26_ПСУ275_АР_МЭП_RVT22 FBX). Frozen pieces are loaded from git and hash-checked:
  #181 pointreg run.py (read_inserts / gap_clusters / decide / constants), #183 vis_blender.py (ray grid),
  #185 orphan.py (SizeOrphanFilter).
Adaptations forced by the fixture (contract, not tuning): one FBX instead of 7 Revit group FBX + census -> every mesh
object is a census row (MV visibility decides what is exterior); view truth from the facade titles (hidden from the
matcher, nearest-title-x rule), no L03 frame preflight (no plan inserts with ids).

Usage: uv run --offline --locked --extra cad python run.py <fresh out dir> --dxf <fasady_noobj.dxf> --fbx <psu275.fbx>
       [--blender <exe>] [--pairs 3]
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import sys
import time
import types
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "pointreg": ("226d08fce6895cf3c2f5adf5879704e3339de572", "docs/research/autoresearch-view-face-pointreg/run.py",
                 "536ee3ddb6cae8b3c13144480c54048ee5f454291a68d6c9d925a03fab5efd73"),
    "vis": ("a01dfe2c411e9d6788a1d3415ab644e3eab3ac99", "docs/research/autoresearch-view-face-meshvis/vis_blender.py",
            "22220af7cffc918a6e6b3ae5c8b0e03ef6b1c145d974ec58b19d743e5a0e0faf"),
    "orphan": ("277a1ed3c761cdeaa85cf4a32cb2b3ec3e6b0561", "docs/research/autoresearch-view-face-orphan/orphan.py",
               "79e3cbe5d36a9732427be2d54aa6e575a09181bef0bcf5f6b78744d420d43ec0"),
}
INPUT_HASH = {
    "dxf": "0df0b811aecde04e6334c85979f9ed8101d38168393c8376d7584a1e1fed4baf",
    "fbx": "79cfa836412c461549b40175cd85211a0e6af2705c5b3f2014fe7ab42673e727",
}
# Truth (contract): axis-naming convention, numeric axes along +x, letter axes along +y, first-named axis on the
# viewer's left. Face az = outward normal (cos az, sin az); right vector (-sin az, cos az) as in #181.
TRUTH = {"1'-9": 270, "9-1'": 90, "А-Г": 0, "Г-А": 180}
TITLE_RE = re.compile(r"^\s*Фасад\s+(\S+)\s*$")
BUDGET_S = 1200
BLENDER = "C:/Program Files/Blender Foundation/Blender 4.4/blender.exe"


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def load(key: str) -> tuple[types.ModuleType, str]:
    rev, path, want = PINS[key]
    raw = subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=HERE)
    if sha(raw) != want:
        raise SystemExit(f"PIN {key} hash mismatch")
    if key == "vis":
        return None, raw.decode("utf-8")
    mod = types.ModuleType(key)
    mod.__file__ = path
    if key == "pointreg":
        sys.argv += [] if "--variant" in sys.argv else ["--variant", "PV"]
    exec(compile(raw, path, "exec"), mod.__dict__)
    return mod, ""


def titles(dxf: str) -> dict[str, float]:
    from ezdxf import recover

    doc, _ = recover.readfile(dxf)
    out = {}
    for e in doc.modelspace().query("TEXT MTEXT"):
        t = e.dxf.text if e.dxftype() == "TEXT" else e.plain_text()
        m = TITLE_RE.match(t)
        if m and m.group(1) in TRUTH:
            if m.group(1) in out:
                raise SystemExit(f"duplicate title {m.group(1)}")
            out[m.group(1)] = e.dxf.insert.x
    if set(out) != set(TRUTH):
        raise SystemExit(f"titles found {sorted(out)}")
    return out


def blender_census(blender: str, fbx: str, vis_src: Path, out: Path) -> dict:
    t0 = time.perf_counter()
    p = subprocess.run([blender, "-b", "--factory-startup", "--python", str(HERE / "census_blender.py"), "--",
                        "--fbx", fbx, "--out", str(out), "--vis-src", str(vis_src)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 or "CENSUS " not in p.stdout:
        raise SystemExit(f"blender failed {p.returncode} {p.stdout[-400:]} {p.stderr[-400:]}")
    data = json.loads(out.read_text(encoding="utf-8"))
    data["wall_s"] = round(time.perf_counter() - t0, 3)
    return data


def mv_faces(pr, census: dict) -> tuple[dict, dict]:
    """#183 MV: an object contributes its #181 bbox point on face az iff its mesh has >= 1 ray hit there."""
    faces, trace = {}, {}
    for fi, az in enumerate(pr.FACES):
        pts = []
        for o, h in zip(census["objects"], census["hits"], strict=True):
            if h[fi] > 0:
                box = tuple(v * 1000.0 for v in (*o["min"], *o["max"]))
                pts += pr.face_points([box], az)
        faces[az] = sorted(pts)
        trace[az] = len(pts)
    return faces, trace


def cases_for(pr, view):
    width = view["x1"] - view["x0"]
    out = [("full", view["rows"], {}), ("mirror", view["rows"], {"mirror": True}),
           ("flip", view["rows"], {"flip": True})]
    for fr in pr.FRACTIONS:
        ln = fr * width
        for pos in pr.POSITIONS:
            a = view["x0"] + pos * (width - ln)
            out.append((f"crop{int(fr * 100)}@{pos}", [r for r in view["rows"] if a <= r["x"] <= a + ln], {}))
    return out


def score(pr, orphan_mod, views, faces):
    filt = orphan_mod.SizeOrphanFilter(faces, min_extent=pr.MIN_EXTENT, size_tol=pr.SIZE_TOL)
    rows = []
    for v in views:
        for case, crow, kw in cases_for(pr, v):
            kind = "crop" if case.startswith("crop") else case
            for arm in ("MV", "OF"):
                use, dropped = (crow, []) if arm == "MV" else filt.split(crow)
                pick, info = pr.decide(use, faces, **kw)
                perturb = kind in ("mirror", "flip")
                verdict = "abstain" if pick is None else ("wrong" if perturb or pick != v["truth"] else "correct")
                rows.append({"arm": arm, "cluster": v["cluster"], "view": v["view"], "truth": v["truth"],
                             "case": case, "kind": kind, "pick": pick, "verdict": verdict,
                             "dropped": len(dropped), **info})
    return rows


def summarize(rows):
    s = defaultdict(Counter)
    for r in rows:
        s[f"{r['arm']}.{r['kind']}"][r["verdict"]] += 1
    return {k: dict(v) for k, v in sorted(s.items())}


def one(pr, orphan_mod, vis_src, args, work: Path, i: int):
    t0 = time.perf_counter()
    census = blender_census(args["blender"], args["fbx"], vis_src, work / f"census_{i}.json")
    tt = titles(args["dxf"])
    inserts = pr.read_inserts(args["dxf"])
    views = []
    for k, cl in enumerate(pr.gap_clusters(inserts)):
        x0, x1 = min(r["x"] for r in cl), max(r["x"] for r in cl)
        name = min(tt, key=lambda t: (abs(tt[t] - (x0 + x1) / 2), t))
        views.append({"cluster": k, "view": name, "truth": TRUTH[name], "n": len(cl), "x0": x0, "x1": x1,
                      "rows": [{key: r[key] for key in ("x", "y", "w", "h")} for r in cl]})
    faces, trace = mv_faces(pr, census)
    rows = score(pr, orphan_mod, views, faces)
    meta = {"objects": len(census["objects"]), "rays": census["rays"], "vis_s": census.get("vis_s"),
            "import_s": census["import_s"], "blender_wall_s": census["wall_s"], "blender": census["blender"],
            "mv_points": trace, "titles": tt, "inserts": len(inserts),
            "views": [{k: v[k] for k in ("cluster", "view", "truth", "n", "x0", "x1")} for v in views],
            "total_s": round(time.perf_counter() - t0, 3)}
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False).encode("utf-8")
    hits = json.dumps(census["hits"]).encode()
    return rows, meta, sha(payload), sha(hits)


def main():
    out = Path(sys.argv[1])
    argv = sys.argv[2:]
    args = {"blender": BLENDER, "pairs": "3"}
    args.update({a[2:]: argv[i + 1] for i, a in enumerate(argv) if a.startswith("--") and i + 1 < len(argv)})
    if out.exists():
        raise SystemExit("out dir must be fresh")
    out.mkdir(parents=True)
    for k in ("dxf", "fbx"):
        got = sha(Path(args[k]).read_bytes())
        if got != INPUT_HASH[k]:
            raise SystemExit(f"input {k} hash {got} != {INPUT_HASH[k]}")
    pr, _ = load("pointreg")
    orphan_mod, _ = load("orphan")
    _, vis_raw = load("vis")
    vis_src = out / "vis_blender_183.py"
    vis_src.write_text(vis_raw, encoding="utf-8")
    start = time.perf_counter()
    runs = []
    for i in range(int(args["pairs"])):
        if i and (time.perf_counter() - start) + 1.15 * runs[0]["meta"]["total_s"] > BUDGET_S:
            runs.append({"status": "budget_stop"})
            break
        rows, meta, digest, hits_digest = one(pr, orphan_mod, vis_src, args, out, i)
        runs.append({"meta": meta, "digest": digest, "hits_digest": hits_digest, "summary": summarize(rows)})
        (out / f"rows_{i}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    done = [r for r in runs if "digest" in r]
    receipt = {"pins": PINS, "inputs": INPUT_HASH, "truth": TRUTH, "runs": runs,
               "stable": len({r["digest"] for r in done}) == 1 and len({r["hits_digest"] for r in done}) == 1,
               "samples_s": [r["meta"]["total_s"] for r in done],
               "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()}
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"stable": receipt["stable"], "samples_s": receipt["samples_s"],
                      "summary": done[0]["summary"] if done else None}, ensure_ascii=False))


if __name__ == "__main__":
    main()
