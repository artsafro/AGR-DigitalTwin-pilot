"""R247: Mashi UCX intersections, 3ds Max-native FBX readback vs Blender readback (OBSERVE).

Replay: uv run --offline python docs/research/autoresearch-ucx-benchmark-r247/run.py NEW_EMPTY_DIR
Needs the hash-identical R241 copies, Blender 5.1.2 and 3ds Max 2024 (batch via hermes_kanban dcc_batch.py).
Both arms are scored by the unchanged production seam twinqa.scene._ucx_pair_findings. No scene is saved.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from twinqa import scene

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "methods"))
from methods_metrics import ucx_meshes  # noqa: E402

BANK = Path("C:/x/ev_t_5a655922/r241/in")
CASES = {
    "mashi": ("SM_MashiPoryvaevoj_34_001.fbx", "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd"),
    "skolkovo": ("SM_BolshoyBulvar_64.fbx", "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014"),
    "kpp1_v005": ("SM_Kpp_1.fbx", "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398"),
}
DCC = "C:/Users/artsafro/hermes_kanban/scripts/dcc_batch.py"
UNIT_M = {"#meters": 1.0, "#centimeters": 0.01, "#millimeters": 0.001, "#inches": 0.0254, "#feet": 0.3048,
          "#kilometers": 1000.0, "#miles": 1609.344}
INTER = "UCX intersections"
BUDGET_S = 45 * 60


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def base_name(name):
    return re.sub(r"\.\d{3}$", "", name)


def trace(meshes):
    """Production findings plus every overlapping pair (names sorted, SAT depth mm) - same seam as R242."""
    findings = {f.name: f.status for f in scene._ucx_pair_findings(meshes, "r247")}
    pieces = [scene._ucx_piece(m) for m in meshes]
    overlaps, sat_pairs = [], 0
    for left, right in itertools.combinations(pieces, 2):
        if left["reason"] or right["reason"]:
            continue
        if scene.bbox_gap(scene.bounds(left["hull"][0]), scene.bounds(right["hull"][0])) > scene.NEIGHBOUR_M:
            continue
        sat_pairs += 1
        sep = scene.sat_separation(left["hull"], right["hull"])
        if sep < -scene.OVERLAP_EPS_M:
            a, b = sorted((base_name(left["name"]), base_name(right["name"])))
            overlaps.append({"pair": f"{a}|{b}", "sat_depth_mm": round(-sep * 1000, 3)})
    overlaps.sort(key=lambda r: r["pair"])
    unsupported = sorted(p["name"] for p in pieces if p["reason"])
    return {"checks": findings, "pieces": len(pieces), "sat_pairs": sat_pairs, "overlaps": overlaps,
            "unsupported": unsupported}


def extents(meshes):
    out = {}
    for m in meshes:
        v = m["hull"]["verts"]
        lo = [min(p[i] for p in v) for i in range(3)]
        hi = [max(p[i] for p in v) for i in range(3)]
        out[base_name(m["name"])] = sorted(h - l for h, l in zip(hi, lo))
    return out


def parity(blender_meshes, max_meshes):
    eb, em = extents(blender_meshes), extents(max_meshes)
    worst = 0.0
    for name in set(eb) & set(em):
        worst = max(worst, max(abs(a - b) for a, b in zip(eb[name], em[name])))
    ok = set(eb) == set(em) and len(blender_meshes) == len(max_meshes) and worst <= 0.001
    return {"ok": ok, "blender_pieces": len(blender_meshes), "max_pieces": len(max_meshes),
            "only_blender": sorted(set(eb) - set(em))[:10], "only_max": sorted(set(em) - set(eb))[:10],
            "max_extent_diff_mm": round(worst * 1000, 4)}


def max_meshes(dump):
    scale = UNIT_M["#" + dump["system_type"].lstrip("#")] * float(dump["system_scale"])
    return [{"name": m["name"], "hull": {"verts": [tuple(c * scale for c in p) for p in m["verts"]],
                                         "tris": [tuple(t) for t in m["tris"]]}} for m in dump["meshes"]]


def max_run(local, run_dir, remaining):
    jobs = run_dir / "jobs.txt"
    outs = {k: run_dir / f"{k}_max.json" for k in local}
    jobs.write_text("".join(f"{p.as_posix()}|{outs[k].as_posix()}\n" for k, p in local.items()), encoding="utf-8")
    env = {**os.environ, "R247_JOBS": jobs.as_posix()}
    t0 = time.monotonic()
    proc = subprocess.run([sys.executable, DCC, "max", "--version", "2024", "--file", str(HERE / "dump_ucx.ms"),
                           "--timeout", str(min(1200, remaining)), "--wait", "600", "--card",
                           os.environ.get("HERMES_KANBAN_TASK", "manual"), "--out", str(run_dir / "dcc.json")],
                          env=env, capture_output=True, timeout=min(1200, remaining) + 700)
    wall = round(time.monotonic() - t0, 2)
    err = Path(str(jobs) + ".error.txt")
    if err.exists() or not Path(str(jobs) + ".done").exists():
        raise RuntimeError(f"max batch failed rc={proc.returncode}: {err.read_text(errors='replace') if err.exists() else ''}"
                           f" {proc.stdout[-400:]!r}")
    return {k: json.loads(o.read_text(encoding="utf-8")) for k, o in outs.items()}, wall


def controls():
    def cube(name, x):
        tris = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
                (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]
        return {"name": name, "hull": {"verts": [(x + (i >> 2), (i >> 1) & 1, i & 1) for i in range(8)], "tris": tris}}
    return {label: trace([cube("UCX_a", 0.0), cube("UCX_b", 1.0 + gap)])["checks"][INTER]
            for label, gap in (("gap_4mm", 0.004), ("touch", 0.0), ("overlap_2_3mm", -0.0023))}


def run(out):
    started = time.monotonic()
    src = {k: BANK / k / name for k, (name, _) in CASES.items()}
    for k, p in src.items():
        if sha(p) != CASES[k][1]:
            raise ValueError(f"digest mismatch: {p}")
    blender = scene.find_blender()
    if not blender:
        raise RuntimeError("Blender 5.1.2 unavailable")
    version = subprocess.run([blender, "--version"], check=True, capture_output=True, text=True,
                             timeout=30).stdout.splitlines()[0]
    if version != "Blender 5.1.2":
        raise RuntimeError(f"unexpected Blender: {version}")
    out.mkdir(parents=True, exist_ok=False)
    receipt = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), "blender": version,
               "max": "3ds Max 2024 batch (FBXIMP)", "eps_m": scene.OVERLAP_EPS_M,
               "inputs": {k: {"source": str(p), "sha256": CASES[k][1]} for k, p in src.items()},
               "controls": controls(), "runs": [], "status": "inconclusive"}

    def save():
        receipt["wall_s"] = round(time.monotonic() - started, 2)
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    try:
        for i in range(3):
            run_dir = out / f"run{i + 1}"
            local = {}
            for key, p in src.items():
                dst = run_dir / "in" / key / p.name
                dst.parent.mkdir(parents=True)
                shutil.copyfile(p, dst)
                if sha(dst) != CASES[key][1]:
                    raise ValueError(f"copy digest mismatch: {dst}")
                local[key] = dst
            trial = {}
            receipt["runs"].append(trial)
            remaining = int(BUDGET_S - (time.monotonic() - started))
            if remaining <= 60:
                raise TimeoutError("45-minute budget exhausted")
            dumps, max_wall = max_run(local, run_dir, remaining)
            for key, p in local.items():
                remaining = int(BUDGET_S - (time.monotonic() - started))
                if remaining <= 0:
                    raise TimeoutError("45-minute budget exhausted")
                t0 = time.monotonic()
                rb = scene.readback(p, blender, timeout=min(600, remaining))
                if not rb.get("readback_ok"):
                    raise RuntimeError(f"{key}: {rb.get('error', 'readback unsuccessful')}")
                bm = [m for m in ucx_meshes(rb) if m.get("hull")]
                mm = max_meshes(dumps[key])
                trial[key] = {"blender": trace(bm), "max": trace(mm), "parity": parity(bm, mm),
                              "max_import_ok": dumps[key]["import_ok"],
                              "max_units": [dumps[key]["system_type"], dumps[key]["system_scale"]],
                              "blender_wall_s": round(time.monotonic() - t0, 2), "max_batch_wall_s": max_wall,
                              "copy_after": sha(p)}
                b, m = trial[key]["blender"], trial[key]["max"]
                print(i + 1, key, "B", b["checks"].get(INTER), len(b["overlaps"]), "M", m["checks"].get(INTER),
                      len(m["overlaps"]), "parity", trial[key]["parity"]["ok"], flush=True)
                save()
        receipt["status"] = decide(receipt)
    finally:
        for k, p in src.items():
            receipt["inputs"][k]["source_after"] = sha(p)
        save()
    return receipt


def decide(receipt):
    runs = receipt["runs"]
    if receipt["controls"] != {"gap_4mm": "pass", "touch": "pass", "overlap_2_3mm": "fail"}:
        return "inconclusive"
    if any(r["copy_after"] != CASES[k][1] or not r["parity"]["ok"] for t in runs for k, r in t.items()):
        return "inconclusive"
    clean = all(t[k][arm]["overlaps"] == [] and t[k][arm]["sat_pairs"] > 0
                for t in runs for k in ("skolkovo", "kpp1_v005") for arm in ("blender", "max"))
    if not clean:
        return "inconclusive"
    pairs = {arm: [tuple(o["pair"] for o in t["mashi"][arm]["overlaps"]) for t in runs] for arm in ("blender", "max")}
    receipt["mashi_overlap_counts"] = {arm: [len(p) for p in v] for arm, v in pairs.items()}
    receipt["mashi_overlap_median"] = {arm: statistics.median(len(p) for p in v) for arm, v in pairs.items()}
    if all(len(p) == 0 for p in pairs["max"]) and all(len(p) == 8 for p in pairs["blender"]):
        return "confirmed"
    same = all(pm == pb and len(pm) == 8 for pm, pb in zip(pairs["max"], pairs["blender"], strict=True))
    depth_ok = all(abs(a["sat_depth_mm"] - b["sat_depth_mm"]) <= 0.1 for t in runs
                   for a, b in zip(t["mashi"]["max"]["overlaps"], t["mashi"]["blender"]["overlaps"], strict=True))
    return "refuted" if same and depth_ok else "inconclusive"


if __name__ == "__main__":
    print(json.dumps({k: v for k, v in run(Path(sys.argv[1])).items() if k != "runs"}, indent=1)[:3000])
