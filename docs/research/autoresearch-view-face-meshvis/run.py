"""#183 OBSERVE: replay the #181 point vote with true mesh visibility (candidate MV) instead of bbox occlusion (PV).

Contract: docs/research/autoresearch-view-face-meshvis.md (frozen in 1629fa99 before this code).
Usage: uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-meshvis/run.py <fresh dir>
       [--evidence-root <dir>] [--blender <exe>]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import subprocess
import sys
import time
import types
from collections import Counter
from pathlib import Path
from unittest.mock import patch

REV = "226d08fce6895cf3c2f5adf5879704e3339de572"
SOURCE = "docs/research/autoresearch-view-face-pointreg/run.py"
SOURCE_HASH = "536ee3ddb6cae8b3c13144480c54048ee5f454291a68d6c9d925a03fab5efd73"
PV_HASH = "db475443bd0c0d8cc2ebe01ed6083839d60044d56bd42b09091df5e4b1a7fecb"
EVIDENCE = Path("G:/Мой диск/AGR-evidence")
BLENDER = "C:/Program Files/Blender Foundation/Blender 4.4/blender.exe"
FILES = {
    "L01": "180-view-face-dwg-suffix/L01.dxf",
    "L02": "179-view-face-elementid/dxf/L02.dxf",
    "L03": "180-view-face-dwg-suffix/L03.dxf",
}
CENSUS_REL = "181-view-face-pointreg/census-v001"
FBX_REL = "183-view-face-meshvis/source-v001"
FBX = {
    "curtain": "8e32ee3288bae96593537d67dba86ede5d2eb58294a18313759f35f9141a1e53",
    "floors": "2e92cc18e8b6fd19bf11e0b71d327fe7c7dae130fc2aa928e34614061f946c82",
    "generic": "a93db49577d2e01280390c7fed03264055a085467cac3418aaef411c97ea5381",
    "openings": "1f5239a8562ec3523252cd26a6141ff714f5eb6ccbdc2ddf40f72c58693e6f1f",
    "roofs": "ff7485346c72a8d025ba06b8fcafd69e8a70a85a1f9ce8e4b01a2096642ae6b8",
    "stairs_rails_equip": "a16bff047cd1e8a235f2174cf6c7cfc1d2f1df52cb5a859e350a3d1efda03fa1",
    "walls_ext": "905860ad985dee450382e945862892a1735982b7b83456137eb1614c5642a947",
}
SIDECAR = Path(__file__).with_name("vis_blender.py")
BUDGET_S = 600
FACES = (0, 90, 180, 270)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(data) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")


def load_baseline() -> types.ModuleType:
    raw = subprocess.check_output(["git", "show", f"{REV}:{SOURCE}"])
    if digest(raw) != SOURCE_HASH:
        raise ValueError("predecessor source changed")
    mod = types.ModuleType("pointreg181")
    mod.__file__ = SOURCE
    exec(compile(raw, SOURCE, "exec"), mod.__dict__)
    mod.__dict__["VARIANT"] = "PV"
    return mod


def tagged_census(census: Path, groups) -> list[tuple[str, int, tuple]]:
    """(group, row index in its census file, box mm), sorted by box like #181 read_census (stable for ties)."""
    out = []
    for g in groups:
        rows = json.loads((census / f"{g}.objects.json").read_text(encoding="utf-8-sig"))
        out += [(g, i, tuple(v * 1000.0 for v in (*r["min"], *r["max"]))) for i, r in enumerate(rows)]
    return sorted(out, key=lambda t: t[2])


def project(box, az):
    """#181 face_points projection of one box: (u0, u1, z0, z1, d0, d1)."""
    x0, y0, z0, x1, y1, z1 = box
    rx, ry = -math.sin(math.radians(az)), math.cos(math.radians(az))
    nx, ny = math.cos(math.radians(az)), math.sin(math.radians(az))
    us = (x0 * rx + y0 * ry, x1 * rx + y1 * ry, x0 * rx + y1 * ry, x1 * rx + y0 * ry)
    ds = (x0 * nx + y0 * ny, x1 * nx + y1 * ny, x0 * nx + y1 * ny, x1 * nx + y0 * ny)
    return min(us), max(us), z0, z1, min(ds), max(ds)


def point(rec):
    u0, u1, z0, z1, _, _ = rec
    return (round((u0 + u1) / 2, 3), (z0 + z1) / 2, round(u1 - u0, 3), z1 - z0)


def pv_keep(recs, occlude_mm):
    """Replica of the #181 PV predicate per row (parity-checked against the pinned face_points)."""
    keep = []
    for i, (u0, u1, z0, z1, d0, d1) in enumerate(recs):
        uc, zc = (u0 + u1) / 2, (z0 + z1) / 2
        keep.append(not any(j != i and b[0] <= uc <= b[1] and b[2] <= zc <= b[3] and b[4] > d1 + occlude_mm
                            for j, b in enumerate(recs)))
    return keep


def mesh_points(tagged, hits, az, pv_flags):
    """MV: an object contributes its #181 point iff its mesh has >= 1 ray hit on face az."""
    fi = FACES.index(az)
    recs = [project(b, az) for _, _, b in tagged]
    points = []
    trace = Counter()
    for (g, i, _), rec, pv in zip(tagged, recs, pv_flags, strict=True):
        mv = hits[g][str(i)][fi] > 0
        if mv:
            points.append(point(rec))
        trace[("kept" if mv else "hidden") + ("" if mv == pv else ".vs_pv")] += 1
        if mv != pv:
            trace[f"{'restored' if mv else 'dropped'}.{g}"] += 1
    return points, dict(sorted(trace.items()))


def run_sidecar(blender, root, out_json):
    start = time.perf_counter()
    proc = subprocess.run([blender, "-b", "--factory-startup", "--python", str(SIDECAR), "--",
                           "--src", str(root / FBX_REL), "--census", str(root / CENSUS_REL), "--out", str(out_json)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or "VIS 1040" not in proc.stdout:
        raise ValueError(f"blender sidecar failed: {proc.returncode} {proc.stdout[-500:]} {proc.stderr[-500:]}")
    data = json.loads(out_json.read_text(encoding="utf-8"))
    data["wall_s"] = round(time.perf_counter() - start, 3)
    return data


def arm(mod, root, vis=None):
    start = time.perf_counter()
    census = root / CENSUS_REL
    paths = {k: (str(root / FILES[k]), sha) for k, (_, sha) in mod.INPUTS.items()}
    perturbations, trace = [], {}
    decide, face_points = mod.decide, mod.face_points
    tagged = None

    def read_census(directory):
        nonlocal tagged
        tagged = tagged_census(Path(directory), mod.CENSUS)
        return [b for _, _, b in tagged]

    def project_mv(boxes, az, visible):
        if tagged is None or not visible or boxes != [b for _, _, b in tagged]:
            raise ValueError("projection does not use the frozen PV census")
        recs = [project(b, az) for b in boxes]
        flags = pv_keep(recs, mod.OCCLUDE_MM)
        if Counter(point(r) for r, k in zip(recs, flags) if k) != Counter(face_points(boxes, az, visible=True)):
            raise ValueError("PV replica parity failed")
        points, trace[az] = mesh_points(tagged, vis["hits"], az, flags)
        return points

    def decide_traced(rows, faces, **kw):
        changed = sum((kw.get("mirror", False) and r["x"] != -r["x"]) or (kw.get("flip", False) and r["y"] != -r["y"])
                      for r in rows if r["w"] >= mod.MIN_EXTENT and r["h"] >= mod.MIN_EXTENT)
        perturbations.append(changed if kw else None)
        return decide(rows, faces, **kw)

    with patch.object(mod, "INPUTS", paths), patch.object(mod, "decide", decide_traced):
        hashes = mod.preflight(str(census))
        if vis is not None:
            with patch.object(mod, "read_census", read_census), patch.object(mod, "face_points", project_mv):
                rows, meta = mod.one_run(str(census))
        else:
            rows, meta = mod.one_run(str(census))
    if not meta["frame_ok"] or len(rows) != 120 or len(perturbations) != len(rows):
        raise ValueError("invalid frame or fixture scope")
    return {"rows": rows, "trace": trace, "perturbations": perturbations, "inputs": hashes,
            "summary": mod.summarize(rows), "sha256": digest(canonical(rows)),
            "seconds": round(time.perf_counter() - start, 3)}


def fbx_preflight(root):
    got = {g: digest((root / FBX_REL / f"{g}.fbx").read_bytes()) for g in FBX}
    if got != FBX:
        raise ValueError(f"FBX hash preflight failed: {got}")
    return got


def pair(mod, root, blender, workdir):
    start = time.perf_counter()
    baseline = arm(mod, root)
    if baseline["sha256"] != PV_HASH:
        raise ValueError(f"historical PV row parity failed: {baseline['sha256']}")
    fbx = fbx_preflight(root)
    vis = run_sidecar(blender, root, workdir / "vis.json")
    trial = arm(mod, root, vis=vis)
    trial["blender_s"] = vis["wall_s"]
    trial["seconds"] = round(trial["seconds"] + vis["wall_s"], 3)
    trial["vis_sha256"] = digest(canonical(vis["hits"]))
    trial["rays"] = vis["rays"]
    if baseline["inputs"] != trial["inputs"] or baseline["perturbations"] != trial["perturbations"]:
        raise ValueError("A/B input parity failed")
    fields = ("sheet", "view", "kind", "case", "truth", "purity", "drawn")
    changes = Counter()
    full_witness = []
    for a, b, changed in zip(baseline["rows"], trial["rows"], trial["perturbations"], strict=True):
        if any(a.get(k) != b.get(k) for k in fields):
            raise ValueError("A/B fixture parity failed")
        if changed == 0:
            changes[f"{a['kind']}.not_exercised"] += 1
        if a.get("pick") != b.get("pick"):
            changes[f"{a['kind']}.pick_changed"] += 1
        if a.get("verdict") != b.get("verdict"):
            changes[f"{a['kind']}.{a.get('verdict')}->{b.get('verdict')}"] += 1
        if a.get("kind") == "full" and a.get("verdict") == "correct":
            full_witness.append({"sheet": a["sheet"], "view": a["view"], "truth": a["truth"], "before": a["share"],
                                 "after_true_share": b.get("shares", {}).get(str(a["truth"])),
                                 "after": b["verdict"], "true_side_trace": trial["trace"][a["truth"]]})
    return {"PV": baseline, "MV": trial, "fbx": fbx, "changes": dict(sorted(changes.items())),
            "full_witness": full_witness, "seconds": round(time.perf_counter() - start, 3)}


def write(path, data):
    path.write_bytes(canonical(data) + b"\n")


def verdict(first, stable, status):
    t = first["MV"]["summary"]
    tr = first["MV"]["trace"]
    restored = sum(v for d in tr.values() for k, v in d.items() if k.startswith("restored."))
    dropped = sum(v for d in tr.values() for k, v in d.items() if k.startswith("dropped."))
    exercised = restored > 0
    gate = (exercised and len(first["full_witness"]) == 1 and first["full_witness"][0]["after"] == "correct"
            and t["all.full"].get("correct", 0) >= 6 and t["all.crop"].get("correct", 0) >= 50
            and t["all.full"].get("correct", 0) + t["all.crop"].get("correct", 0) >= 56
            and not any(t[f"all.{k}"].get("wrong", 0) for k in ("full", "crop", "mirror", "flip"))
            and all(n is None or n > 0 for n in first["MV"]["perturbations"]))
    hyp = "inconclusive" if status != "complete" or not stable or not exercised else ("confirmed" if gate else "refuted")
    return hyp, {"restored_vs_pv": restored, "dropped_vs_pv": dropped if dropped else "not_exercised"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--evidence-root", type=Path, default=EVIDENCE)
    parser.add_argument("--blender", default=BLENDER)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    mod = load_baseline()
    runs = []
    for i in range(3):
        work = args.output / f"pair-{i + 1}"
        work.mkdir()
        result = pair(mod, args.evidence_root, args.blender, work)
        write(args.output / f"pair-{i + 1}.json", result)
        runs.append(result)
        print(f"pair {i + 1}: {result['seconds']} s", flush=True)
        if time.perf_counter() - start + result["seconds"] * (2 - i) > BUDGET_S:
            break
    stable = len({(r["PV"]["sha256"], r["MV"]["sha256"], r["MV"]["vis_sha256"], digest(canonical(r["MV"]["trace"])))
                  for r in runs}) == 1
    status = "complete" if len(runs) == 3 and time.perf_counter() - start <= BUDGET_S else "budget_stop"
    first = runs[0]
    hyp, exercise = verdict(first, stable, status)
    times = {k: [r[k]["seconds"] for r in runs] for k in ("PV", "MV")}
    times["pair"] = [r["seconds"] for r in runs]
    times["blender"] = [r["MV"]["blender_s"] for r in runs]
    receipt = {"schema": "view-face-meshvis-receipt/1", "card": "t_64714288 (#183)", "status": status,
               "hypothesis": hyp, "stable": stable, "exercise": exercise,
               "inputs": first["PV"]["inputs"], "fbx": first["fbx"], "vis_sha256": first["MV"]["vis_sha256"],
               "rays": first["MV"]["rays"], "evidence_root": args.evidence_root.as_posix(), "predecessor": REV,
               "lock_sha256": digest(Path("uv.lock").read_bytes()),
               "runner_sha256": digest(Path(__file__).read_bytes()), "sidecar_sha256": digest(SIDECAR.read_bytes()),
               "python": sys.version.split()[0],
               "wall": {k: {"samples": v, "median": statistics.median(v), "spread": round(max(v) - min(v), 3)}
                        for k, v in times.items()},
               "changes": first["changes"], "full_witness": first["full_witness"], "trace": first["MV"]["trace"],
               "PV": first["PV"]["summary"], "MV": first["MV"]["summary"],
               "copies": {f"pair-{i + 1}.json": digest((args.output / f"pair-{i + 1}.json").read_bytes())
                          for i in range(len(runs))}}
    write(args.output / "receipt.json", receipt)
    print(json.dumps({k: receipt[k] for k in ("status", "hypothesis", "exercise", "PV", "MV", "wall")},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
