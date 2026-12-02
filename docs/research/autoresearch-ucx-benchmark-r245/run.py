"""R245 harness: benchmark status as-is vs C1 replaced by a D134 R12/R13 finding (with / without R04-thin exclusion),
plus the localisation of over-limit model points on the accepted UCX etalons.

Pattern: new-case: docs/research/autoresearch-ucx-benchmark-r245/run.py - R245 OBSERVE harness (no production code).

    uv run --offline --locked python docs/research/autoresearch-ucx-benchmark-r245/run.py NEW_EMPTY_DIR [--runs 3]

OBSERVE: inputs are copied to OUT/in (SHA-256 checked before and after); every run is a fresh Blender readback and a
fresh `locate_blender.py` process; nothing in src/ or tools/ is changed. Writes OUT/receipt.json.
Contract: docs/research/autoresearch-ucx-benchmark-r245.md.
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
from twinqa.scene import find_blender, readback  # noqa: E402

PLACEHOLDER = "UCX coverage and offsets"
BUDGET_S = 45 * 60
NATIVE = "C:/Users/artsafro/agr-pilot/AGR-DigitalTwin/.worktrees/t_5c83c0d0/tmp/2187-native-v1"
CASES = [  # id, path, sha256, role, locate mode
    ("skolkovo", "C:/x/t_46c46a77/in/SM_BolshoyBulvar_64.fbx",
     "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014", "etalon", "none"),
    ("mashi", "C:/x/t_46c46a77/in/SM_MashiPoryvaevoj_34_001.fbx",
     "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd", "etalon", "none"),
    ("kpp1_v005", f"{NATIVE}/inputs/kpp1/SM_Kpp_1.fbx",
     "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398", "etalon", "none"),
    ("ac08_v010", "G:/Мой диск/AGR-evidence/1016-ac08-ucx/readback/v010/SM_Nku_1.fbx",
     "ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b", "etalon", "none"),
    ("tow02_v005", "C:/Users/artsafro/.AGR-DigitalTwin_pilot/jobs/vyatskaya-tow02/outputs/export-v005/"
     "SM_Vyatskaya_Vl_47_49_013_Main.fbx",
     "ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a", "etalon", "none"),
    ("Kgood_kpp1_section_boxes", f"{NATIVE}/out/kpp1/section-boxes/SM_Kpp_1.fbx",
     "bac8d7b9b2ba13defd9215f2830e73b88f72bf364517b27572a4c37222ab58e1", "constructed_good", "none"),
    ("Kbad_skolkovo_drop", "C:/x/t_46c46a77/in/SM_BolshoyBulvar_64.fbx",
     "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014", "known_bad", "drop_largest_hull"),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def status_of(gating: dict) -> str:
    if not gating:
        return "open"
    if any(v == "fail" for v in gating.values()):
        return "fail"
    return "pass" if all(v == "pass" for v in gating.values()) else "open"


def score(rb: dict, profile, loc: dict) -> dict:
    as_is = mm.ucx_check(rb, profile)
    gating = {k: v for k, v in as_is["checks"].items() if "advisory" not in k}
    if as_is["status"] != status_of(gating):
        raise SystemExit(f"harness gating differs from ucx_check: {as_is['status']} vs {status_of(gating)}")
    cf = {k: v for k, v in gating.items() if k != PLACEHOLDER}
    arms = {"as_is": as_is["status"]}
    if loc.get("status") == "ok":
        by = loc["over_by_class"]
        arms["cf_C1_D134"] = status_of({**cf, "D134": "fail" if loc["over"] else "pass"})
        arms["cf_C1_D134_R04"] = status_of({**cf, "D134": "fail" if by["glass"] + by["thick"] else "pass"})
    else:  # no hull: D134 not exercised -> the D134 finding is not_run (never a pass)
        arms["cf_C1_D134"] = arms["cf_C1_D134_R04"] = status_of({**cf, "D134": "not_run"})
    return {**arms, "non_pass_gating": {k: v for k, v in gating.items() if v != "pass"}}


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
    t0 = time.perf_counter()
    receipt = {"head": subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                                      text=True).stdout.strip(),
               "blender": subprocess.run([blender, "--version"], capture_output=True, text=True).stdout.splitlines()[0],
               "budget_s": BUDGET_S, "inputs": {}, "runs": {}}
    copies = {}
    for cid, path, want, role, mode in CASES:
        src = Path(path)
        before = sha(src)
        if before != want:
            raise SystemExit(f"refuse: {cid} sha256 {before} != {want}")
        dst = out / "in" / cid / src.name
        dst.parent.mkdir(parents=True)
        shutil.copy2(src, dst)
        copies[cid] = dst
        receipt["inputs"][cid] = {"role": role, "mode": mode, "source": path, "sha256": before,
                                  "copy_sha256": sha(dst)}
    stopped = None
    for i in range(a.runs):
        for cid, _, _, role, mode in CASES:
            if time.perf_counter() - t0 > BUDGET_S:
                stopped = f"budget {BUDGET_S} s reached before run {i + 1} {cid}"
                break
            t = time.perf_counter()
            lj = out / f"locate_{cid}_r{i + 1}.json"
            proc = subprocess.run([blender, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                                   str(HERE / "locate_blender.py"), "--", str(copies[cid]), str(lj), mode],
                                  capture_output=True, text=True, timeout=1200)
            if proc.returncode or not lj.exists():
                receipt["runs"].setdefault(cid, []).append({"error": proc.stderr[-800:] or proc.stdout[-800:]})
                continue
            loc = json.loads(lj.read_text(encoding="utf-8"))
            rb = readback(copies[cid], blender)
            if not rb.get("readback_ok"):
                receipt["runs"].setdefault(cid, []).append({"error": str(rb.get("error"))[:400], "locate": loc})
                continue
            r = score(rb, profile, loc) if mode == "none" else {"scorer": "not measured: in-memory hull drop"}
            r["locate"] = loc
            r["wall_s"] = round(time.perf_counter() - t, 2)
            receipt["runs"].setdefault(cid, []).append(r)
            print(cid, i + 1, {k: r.get(k) for k in ("as_is", "cf_C1_D134", "cf_C1_D134_R04")},
                  loc.get("over"), loc.get("over_by_class"), r["wall_s"], flush=True)
        if stopped:
            break
    receipt["stopped"] = stopped
    receipt["wall_s"] = round(time.perf_counter() - t0, 1)
    for cid, path, want, role, mode in CASES:
        receipt["inputs"][cid]["source_sha256_after"] = sha(Path(path))
    arms = ("as_is", "cf_C1_D134", "cf_C1_D134_R04")
    counts = {k: [] for k in arms}
    etalons = [c for c, _, _, role, _ in CASES if role == "etalon"]
    for i in range(a.runs):
        rows = [receipt["runs"].get(c, [])[i] if i < len(receipt["runs"].get(c, [])) else {} for c in etalons]
        if any(k not in r for r in rows for k in arms):
            continue
        for k in arms:
            counts[k].append(sum(1 for r in rows if r[k] != "pass"))
    receipt["one_number"] = {k: {"per_run": v, "median": statistics.median(v) if v else None}
                             for k, v in counts.items()}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(receipt["one_number"]), receipt["wall_s"], stopped)
    return 0


if __name__ == "__main__":
    sys.exit(main())
