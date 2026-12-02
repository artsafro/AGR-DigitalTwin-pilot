"""R241 harness: UCX benchmark status as-is vs with only the `UCX coverage and offsets` placeholder removed.

Pattern: new-case: docs/research/autoresearch-ucx-benchmark-r241/run.py - R241 OBSERVE harness (no production code).

    uv run python docs/research/autoresearch-ucx-benchmark-r241/run.py OUT_DIR [--runs 3]

OBSERVE: inputs are copied to OUT/in (SHA-256 checked before and after), every run is a fresh Blender readback,
nothing in src/ or tools/ is changed. Writes OUT/receipt.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "methods"))

import methods_metrics as mm  # noqa: E402
from twinqa.profiles import load_profiles  # noqa: E402
from twinqa.scene import find_blender, readback, scene_findings  # noqa: E402

PLACEHOLDER = "UCX coverage and offsets"
NATIVE = "C:/Users/artsafro/agr-pilot/AGR-DigitalTwin/.worktrees/t_5c83c0d0/tmp/2187-native-v1"
CASES = [  # id, path, sha256, role in the ONE number
    ("skolkovo", "C:/x/t_46c46a77/in/SM_BolshoyBulvar_64.fbx",
     "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014", "etalon"),
    ("mashi", "C:/x/t_46c46a77/in/SM_MashiPoryvaevoj_34_001.fbx",
     "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd", "etalon"),
    ("kpp1_v005", f"{NATIVE}/inputs/kpp1/SM_Kpp_1.fbx",
     "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398", "etalon"),
    ("ac08_v010", "G:/Мой диск/AGR-evidence/1016-ac08-ucx/readback/v010/SM_Nku_1.fbx",
     "ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b", "etalon"),
    ("tow02_v005", "C:/Users/artsafro/.AGR-DigitalTwin_pilot/jobs/vyatskaya-tow02/outputs/export-v005/"
     "SM_Vyatskaya_Vl_47_49_013_Main.fbx",
     "ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a", "etalon"),
    ("kpp1_v007", "C:/x/t_46c46a77/in/SM_Kpp_1.fbx",
     "5b0869a1f989fe9cfc98fb8c89c874f097b42fb7bd3571138a73700941bf6238", "beside"),
    ("K2_tow02_section_boxes", f"{NATIVE}/out/tow02/section-boxes/SM_Vyatskaya_Vl_47_49_013.fbx",
     "08c51a3b31110a5aab68f7f0232461ae126fc4c769c7b3bae3022f4dc8cd01f7", "known_bad"),
]
MUTATIONS = [("K0_ac08_null_reexport", "ac08_v010", "null", "parity"),
             ("K1_ac08_open_face", "ac08_v010", "open_face", "known_bad")]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def status_of(gating: dict) -> str:
    if not gating:
        return "open"
    if any(v == "fail" for v in gating.values()):
        return "fail"
    return "pass" if all(v == "pass" for v in gating.values()) else "open"


def score(rb: dict, profile) -> dict:
    as_is = mm.ucx_check(rb, profile)
    gating = {k: v for k, v in as_is["checks"].items() if "advisory" not in k}
    cf = {k: v for k, v in gating.items() if k != PLACEHOLDER}
    found = scene_findings(rb, "vpm", "oks", profile)
    placeholder_fired = sum(1 for f in found.get("V010", []) if f.name == PLACEHOLDER and f.status == "not_run")
    own = as_is["status"]
    if own != status_of(gating):
        raise SystemExit(f"harness gating differs from ucx_check: {own} vs {status_of(gating)}")
    return {"as_is": own, "cf_C1": status_of(cf), "placeholder_fired": placeholder_fired,
            "non_pass_gating": {k: v for k, v in gating.items() if v != "pass"},
            "pieces": as_is["pieces"], "closed_convex": as_is["closed_convex"],
            "piece_reasons": as_is["piece_reasons"], "ucx_tris": as_is["triangles"],
            "limit": as_is["limit_triangles"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--runs", type=int, default=3)
    a = ap.parse_args()
    out = a.out
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"refuse: {out} is not empty")
    (out / "in").mkdir(parents=True, exist_ok=True)
    blender = find_blender()
    profile = load_profiles().profile("vpm")
    receipt = {"head": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                                      text=True).stdout.strip(), "blender": blender, "inputs": {}, "runs": {}}
    copies = {}
    for cid, path, want, role in CASES:
        src = Path(path)
        before = sha(src)
        if before != want:
            raise SystemExit(f"refuse: {cid} sha256 {before} != {want}")
        dst = out / "in" / cid / src.name
        dst.parent.mkdir(parents=True)
        shutil.copy2(src, dst)
        copies[cid] = dst
        receipt["inputs"][cid] = {"role": role, "source": path, "sha256": want, "copy_sha256": sha(dst)}
    for mid, base, mode, role in MUTATIONS:
        dst = out / "in" / mid / copies[base].name
        dst.parent.mkdir(parents=True)
        proc = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                               str(HERE / "mutate_blender.py"), "--", str(copies[base]), str(dst), mode],
                              capture_output=True, text=True, timeout=600)
        if proc.returncode or not dst.exists():
            raise SystemExit(f"mutation {mid} failed: {proc.stderr[-800:]}")
        copies[mid] = dst
        receipt["inputs"][mid] = {"role": role, "base": base, "mode": mode, "sha256": sha(dst),
                                  "log": [ln for ln in proc.stdout.splitlines() if ln.startswith("R241")]}
    for cid in copies:
        receipt["runs"][cid] = []
        for i in range(a.runs):
            t = time.perf_counter()
            rb = readback(copies[cid], blender)
            if not rb.get("readback_ok"):
                receipt["runs"][cid].append({"error": str(rb.get("error"))[:400]})
                continue
            r = score(rb, profile)
            r["wall_s"] = round(time.perf_counter() - t, 2)
            receipt["runs"][cid].append(r)
            print(cid, i + 1, r["as_is"], r["cf_C1"], r["non_pass_gating"], flush=True)
    for cid, path, want, role in CASES:
        receipt["inputs"][cid]["source_sha256_after"] = sha(Path(path))
    counts = {"as_is": [], "cf_C1": []}
    etalons = [c for c, _, _, role in CASES if role == "etalon"]
    for i in range(a.runs):
        for key in counts:
            counts[key].append(sum(1 for c in etalons if receipt["runs"][c][i].get(key) != "pass"))
    receipt["one_number"] = {k: {"per_run": v, "median": statistics.median(v)} for k, v in counts.items()}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(receipt["one_number"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
