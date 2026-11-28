"""Replay the #181 point vote with one conservative opening visibility ablation."""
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
FILES = {
    "L01": "180-view-face-dwg-suffix/L01.dxf",
    "L02": "179-view-face-elementid/dxf/L02.dxf",
    "L03": "180-view-face-dwg-suffix/L03.dxf",
}
BUDGET_S = 480


def aperture_points(tagged, az):
    """PV projection with a target-local exemption; never pierce a wall for other targets."""
    c, s = math.cos(math.radians(az)), math.sin(math.radians(az))
    projected = []
    for group, (x0, y0, z0, x1, y1, z1) in tagged:
        us = [-s*x + c*y for x in (x0, x1) for y in (y0, y1)]
        ds = [c*x + s*y for x in (x0, x1) for y in (y0, y1)]
        projected.append((group, min(us), max(us), z0, z1, min(ds), max(ds)))
    points = []
    trace = {"restored": [], "still_blocked_openings": []}
    for i, (group, u0, u1, z0, z1, d0, d1) in enumerate(projected):
        uc, zc = (u0 + u1) / 2, (z0 + z1) / 2
        relieved = blocked = False
        for j, (other, v0, v1, h0, h1, q0, _) in enumerate(projected):
            if j == i or not (v0 <= uc <= v1 and h0 <= zc <= h1 and q0 > d1 + 100):
                continue
            if (group == "openings" and other == "walls_ext" and u1-u0 > d1-d0
                    and v0 <= u0 <= u1 <= v1 and h0 <= z0 <= z1 <= h1 and q0 <= d1 + 350):
                relieved = True
            else:
                blocked = True
                break
        if blocked:
            if group == "openings":
                trace["still_blocked_openings"].append(i)
        else:
            points.append((round(uc, 3), zc, round(u1-u0, 3), z1-z0))
            if relieved:
                trace["restored"].append(i)
    return points, trace


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")


def load_baseline() -> types.SimpleNamespace:
    raw = subprocess.check_output(["git", "show", f"{REV}:{SOURCE}"])
    if digest(raw) != SOURCE_HASH:
        raise ValueError("predecessor source changed")
    mod = types.ModuleType("pointreg181")
    mod.__file__ = SOURCE
    exec(compile(raw, SOURCE, "exec"), mod.__dict__)
    mod.__dict__["VARIANT"] = "PV"
    return mod  # type: ignore[return-value]  # dynamic namespace of the pinned historical runner


def census_with_groups(census, groups):
    tagged = []
    for group in groups:
        for row in json.loads((census / f"{group}.objects.json").read_text(encoding="utf-8-sig")):
            tagged.append((group, tuple(v * 1000.0 for v in (*row["min"], *row["max"]))))
    return sorted(tagged, key=lambda item: item[1])


def arm(mod, root, candidate):
    start = time.perf_counter()
    census = root / "181-view-face-pointreg/census-v001"
    paths = {k: (str(root / FILES[k]), sha) for k, (_, sha) in mod.INPUTS.items()}
    trace = {}
    perturbations = []
    decide = mod.decide
    face_points = mod.face_points
    tagged = None

    def read_census(directory):
        nonlocal tagged
        tagged = census_with_groups(Path(directory), mod.CENSUS)
        return [b for _, b in tagged]

    def project(boxes, az, visible):
        if tagged is None or not visible or boxes != [b for _, b in tagged]:
            raise ValueError("projection does not use the frozen PV census")
        points, trace[az] = aperture_points(tagged, az)
        original = Counter(face_points(boxes, az, visible=True))
        adjusted = Counter(points)
        if original - adjusted or sum((adjusted - original).values()) != len(trace[az]["restored"]):
            raise ValueError("candidate projection does not differ solely by restored opening points")
        return points

    def decide_traced(rows, faces, **kw):
        changed = sum(
            (kw.get("mirror", False) and r["x"] != -r["x"])
            or (kw.get("flip", False) and r["y"] != -r["y"])
            for r in rows if r["w"] >= mod.MIN_EXTENT and r["h"] >= mod.MIN_EXTENT
        )
        perturbations.append(changed if kw else None)
        return decide(rows, faces, **kw)

    with patch.object(mod, "INPUTS", paths), patch.object(mod, "decide", decide_traced):
        hashes = mod.preflight(str(census))
        if candidate:
            with patch.object(mod, "read_census", read_census), patch.object(mod, "face_points", project):
                rows, meta = mod.one_run(str(census))
        else:
            rows, meta = mod.one_run(str(census))
    if not meta["frame_ok"] or len(rows) != 120 or len(perturbations) != len(rows):
        raise ValueError("invalid frame or fixture scope")
    return {"rows": rows, "trace": trace, "perturbations": perturbations, "inputs": hashes,
            "summary": mod.summarize(rows), "sha256": digest(canonical(rows)),
            "seconds": round(time.perf_counter() - start, 3)}


def pair(mod, root):
    start = time.perf_counter()
    baseline = arm(mod, root, candidate=False)
    if baseline["sha256"] != PV_HASH:
        raise ValueError(f"historical PV row parity failed: {baseline['sha256']}")
    trial = arm(mod, root, candidate=True)
    if baseline["inputs"] != trial["inputs"] or baseline["perturbations"] != trial["perturbations"]:
        raise ValueError("A/B input parity failed")
    fields = ("sheet", "view", "kind", "case", "truth", "purity", "drawn")
    changes = Counter()
    full_witness = []
    for a, b, changed in zip(baseline["rows"], trial["rows"], trial["perturbations"], strict=True):
        if any(a[k] != b[k] for k in fields):
            raise ValueError("A/B fixture parity failed")
        if changed == 0:
            changes[f"{a['kind']}.not_exercised"] += 1
        if a["pick"] != b["pick"]:
            changes[f"{a['kind']}.pick_changed"] += 1
        if a["kind"] == "full" and a["verdict"] == "correct":
            full_witness.append({"sheet": a["sheet"], "view": a["view"], "truth": a["truth"],
                                 "before": a["share"], "after_true_share": b["shares"][str(a["truth"])],
                                 "after": b["verdict"], "restored_on_true_side": len(trial["trace"][a["truth"]]["restored"])})
    return {"PV": baseline, "OA": trial, "changes": dict(changes), "full_witness": full_witness,
            "seconds": round(time.perf_counter() - start, 3)}


def write(path, data):
    path.write_bytes(canonical(data) + b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--evidence-root", type=Path, default=EVIDENCE)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    mod = load_baseline()
    runs = []
    for i in range(3):
        result = pair(mod, args.evidence_root)
        write(args.output / f"pair-{i + 1}.json", result)
        runs.append(result)
        print(f"pair {i + 1}: {result['seconds']} s", flush=True)
        if time.perf_counter() - start + result["seconds"] * (2 - i) > BUDGET_S:
            break
    stable = len({(r["PV"]["sha256"], r["OA"]["sha256"], digest(canonical(r["OA"]["trace"]))) for r in runs}) == 1
    first = runs[0]
    totals = first["OA"]["summary"]
    trace = first["OA"]["trace"]
    exercised = any(t["restored"] for t in trace.values()) and any(t["still_blocked_openings"] for t in trace.values())
    native_gate = (
        exercised and len(first["full_witness"]) == 1 and first["full_witness"][0]["after"] == "correct"
        and totals["all.full"].get("correct", 0) >= 6 and totals["all.crop"].get("correct", 0) >= 50
        and not any(totals[f"all.{k}"].get("wrong", 0) for k in ("full", "crop", "mirror", "flip"))
        and all(n is None or n > 0 for n in first["OA"]["perturbations"])
    )
    status = "complete" if len(runs) == 3 and time.perf_counter() - start <= BUDGET_S else "budget_stop"
    conclusion = "inconclusive" if status != "complete" or not stable or not exercised else (
        "confirmed" if native_gate else "refuted"
    )
    times = {key: [r[key]["seconds"] for r in runs] for key in ("PV", "OA")}
    times["pair"] = [r["seconds"] for r in runs]
    times["OA-minus-PV"] = [round(r["OA"]["seconds"] - r["PV"]["seconds"], 3) for r in runs]
    receipt = {"status": status, "hypothesis": conclusion, "stable": stable, "native_exercised": exercised,
               "inputs": first["PV"]["inputs"], "evidence_root": args.evidence_root.as_posix(),
               "predecessor": REV, "lock_sha256": digest(Path("uv.lock").read_bytes()),
               "runner_sha256": digest(Path(__file__).read_bytes()), "python": sys.version.split()[0],
               "wall": {k: {"samples": v, "median": statistics.median(v), "spread": round(max(v)-min(v), 3)}
                        for k, v in times.items()}, "changes": first["changes"], "full_witness": first["full_witness"],
               "PV": first["PV"]["summary"], "OA": totals,
               "copies": {f"pair-{i + 1}.json": digest((args.output / f"pair-{i + 1}.json").read_bytes())
                          for i in range(len(runs))}}
    write(args.output / "receipt.json", receipt)
    print(json.dumps({k: receipt[k] for k in ("status", "hypothesis", "PV", "OA", "wall")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
