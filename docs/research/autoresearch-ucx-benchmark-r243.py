"""R243 OBSERVE: the unchanged `agr ucx --resolve` step on Mashi (C2) + Skolkovo/KPP1 controls.

Pattern: n/a | new-case: docs/research/autoresearch-ucx-benchmark-r243.py - R243 OBSERVE harness (no production code)
See docs/research/autoresearch-ucx-benchmark-r243.md (contract frozen at 641a1994 before this series).
Usage: uv run --offline python docs/research/autoresearch-ucx-benchmark-r243.py NEW_EMPTY_DIR
"""

from __future__ import annotations

import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from dt_ai.geometry import ucx_command
from twinqa import scene
from twinqa.profiles import load_profiles

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "methods"))
from methods_metrics import ucx_check, ucx_meshes  # noqa: E402

BANK = Path("C:/x/ev_t_5a655922/r241/in")
CASES = {
    "mashi": ("SM_MashiPoryvaevoj_34_001.fbx", "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd"),
    "skolkovo": ("SM_BolshoyBulvar_64.fbx", "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014"),
    "kpp1_v005": ("SM_Kpp_1.fbx", "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398"),
    "ac08_v010": ("SM_Nku_1.fbx", "ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b"),
    "tow02_v005": ("SM_Vyatskaya_Vl_47_49_013_Main.fbx", "ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a"),
}
RESOLVED = ("mashi", "skolkovo", "kpp1_v005")
INTER, C1 = "UCX intersections", "UCX coverage and offsets"
BUDGET_S = 2400
KEEP = ("pairs_resolved", "pairs_ambiguous", "left", "intersections_before", "intersections_after",
        "model_to_ucx_before_max_m", "model_to_ucx_max_m", "model_to_ucx_limit_m", "within_D134", "D134_not_worse",
        "ucx_triangles", "within_D012", "not_convex", "skipped")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gating(row):
    """Non-pass gating checks of a scorer row, C1 placeholder listed separately."""
    bad = sorted(k for k, v in row["checks"].items() if v != "pass" and "advisory" not in k)
    return {"non_pass": bad, "excluding_C1": [k for k in bad if k != C1]}


def face_cut_reasons(core, small, large, target):
    """Mirror of ucx10_core._face_cut with a reason per candidate plane (identity frame; diagnostic only)."""
    reasons, best = {}, None
    for n in large["normals"]:
        off = core._span(large, n)[1] + target
        hi = core._span(small, n)[1]
        if hi - off < core.MIN_THICK_M:
            reasons["thin_before_cut"] = reasons.get("thin_before_cut", 0) + 1
            continue
        try:
            cut = core._clip(small, (-n[0], -n[1], -n[2]), -off, clean=True)
        except ValueError:
            reasons["clip_error"] = reasons.get("clip_error", 0) + 1
            continue
        if core._thickness(cut, n) < core.MIN_THICK_M - core.TOL_M:
            reasons["thin_after_cut"] = reasons.get("thin_after_cut", 0) + 1
            continue
        if not core._hull_core().convexity(core._float32(cut["verts"]), cut["tris"])["ok"]:
            reasons["float32_non_convex"] = reasons.get("float32_non_convex", 0) + 1
            continue
        removed = small["volume"] - cut["volume"]
        reasons["ok"] = reasons.get("ok", 0) + 1
        if best is None or removed < best:
            best = removed
    return {"planes": len(large["normals"]), "reasons": reasons,
            "best_removed_m3": None if best is None else round(best, 9)}


def diagnose(rb, ambiguous, target):
    core = ucx_command._ucx10()
    hulls = {m["name"]: m["hull"] for m in ucx_meshes(rb) if m.get("hull")}
    out = []
    for item in ambiguous:
        a, b = (s.strip() for s in item["item"].split(" / "))
        pa, pb = core.piece(hulls[a]["verts"], hulls[a]["tris"]), core.piece(hulls[b]["verts"], hulls[b]["tris"])
        small, large = (b, a) if pa["volume"] >= pb["volume"] else (a, b)
        ps, pl = (pb, pa) if small == b else (pa, pb)
        gap, _ = core.separation(pa, pb)
        out.append({"pair": [a, b], "sat_gap_mm": round(gap * 1000, 3), "small": small, "large": large,
                    "volume_small_m3": round(ps["volume"], 6), "volume_large_m3": round(pl["volume"], 6),
                    "production_cut_small": face_cut_reasons(core, ps, pl, target),
                    "swap_cut_large_would": face_cut_reasons(core, pl, ps, target)})
    return out


def run(out):
    started = time.monotonic()
    src = {k: BANK / k / name for k, (name, _) in CASES.items()}
    for k, p in src.items():
        if sha(p) != CASES[k][1]:
            raise ValueError(f"digest mismatch: {p}")
    blender = scene.find_blender()
    version = subprocess.run([blender, "--version"], check=True, capture_output=True, text=True,
                             timeout=30).stdout.splitlines()[0]
    if version != "Blender 5.1.2":
        raise RuntimeError(f"unexpected Blender: {version}")
    out.mkdir(parents=True, exist_ok=False)
    local = {}
    for key, p in src.items():
        dst = out / "in" / key / p.name
        dst.parent.mkdir(parents=True)
        shutil.copyfile(p, dst)
        local[key] = dst
    receipt = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), "blender": version,
               "inputs": {k: {"source": str(p), "sha256": CASES[k][1]} for k, p in src.items()},
               "runs": [], "status": "inconclusive"}

    def save():
        receipt["wall_s"] = round(time.monotonic() - started, 2)
        (out / "receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def left():
        rem = int(BUDGET_S - (time.monotonic() - started))
        if rem <= 0:
            raise TimeoutError("40-minute budget exhausted")
        return rem

    profile = load_profiles().profile("vpm")
    try:
        for i in range(3):
            trial = {"as_is": {}, "resolve": {}}
            receipt["runs"].append(trial)
            for key, p in local.items():
                t0 = time.monotonic()
                rb = scene.readback(p, blender, timeout=min(600, left()))
                if not rb.get("readback_ok"):
                    raise RuntimeError(f"{key}: readback failed")
                row = ucx_check(rb, profile)
                trial["as_is"][key] = {"status": row["status"], "checks": row["checks"], **gating(row),
                                       "wall_s": round(time.monotonic() - t0, 2)}
                print(i + 1, "as_is", key, row["status"], flush=True)
                save()
            for key in RESOLVED:
                left()
                t0 = time.monotonic()
                # OUT keeps the delivered file name: V012 derives the Address from it (attempt 1 named it
                # `<key>_resolved.fbx` and every OUT got `UCX names: review`, a harness artefact)
                dst = out / f"run{i + 1}" / key / local[key].name
                dst.parent.mkdir(parents=True)
                code = ucx_command.main([str(local[key]), str(dst), "Main", "--resolve"])
                rep = json.loads(Path(str(dst) + ".agr_ucx.json").read_text(encoding="utf-8"))
                drv_path = Path(str(dst) + ".ucx_resolve.json")
                drv = json.loads(drv_path.read_text(encoding="utf-8")) if drv_path.is_file() else {}
                res = {"exit": code, "steps_ok": {k: v.get("ok") for k, v in rep["steps"].items()
                                                  if isinstance(v, dict)},
                       "passed_checks": rep.get("passed_checks"), **{k: drv.get(k) for k in KEEP},
                       "pairs": [{k: p.get(k) for k in ("a", "b", "gap_before_m", "code", "action", "clipped",
                                                        "volume_removed_m3", "gap_after_m")}
                                 for p in drv.get("pairs", [])],
                       "ambiguous": drv.get("ambiguous", []),
                       "out_sha256": sha(dst) if dst.is_file() else None}
                if dst.is_file():
                    rb = scene.readback(dst, blender, timeout=min(600, left()))
                    row = ucx_check(rb, profile)
                    res.update(status=row["status"], checks=row["checks"], **gating(row))
                    if i == 0 and res["ambiguous"]:
                        res["ambiguous_diagnostic"] = diagnose(rb, res["ambiguous"], drv.get("gap_m", 0.003))
                res["wall_s"] = round(time.monotonic() - t0, 2)
                trial["resolve"][key] = res
                print(i + 1, "resolve", key, code, res.get("status"), res.get("intersections_after"),
                      res.get("pairs_ambiguous"), res["wall_s"], flush=True)
                save()
        got = receipt["runs"]
        arm_o = [sum(r["status"] != "pass" for r in t["as_is"].values()) for t in got]
        arm_r = [sum((t["resolve"]["mashi"] if k == "mashi" else r)["status"] != "pass"
                     for k, r in t["as_is"].items()) for t in got]
        receipt["metric"] = {name: {"counts": v, "median": statistics.median(v), "range": [min(v), max(v)]}
                             for name, v in (("O_delivered", arm_o), ("R_mashi_resolved", arm_r))}
        receipt["paired_deltas"] = [b - a for a, b in zip(arm_o, arm_r, strict=True)]
        ctrl_clean = all(
            not any(p["code"] == "ucx_overlap" for p in t["resolve"][k]["pairs"])
            and t["resolve"][k]["checks"] == t["as_is"][k]["checks"]
            for t in got for k in ("skolkovo", "kpp1_v005"))
        mashi = [t["resolve"]["mashi"] for t in got]
        receipt["controls_clean"] = ctrl_clean
        if ctrl_clean:
            if all(m["checks"][INTER] == "pass" and m["intersections_after"] == 0 and m["pairs_ambiguous"] == 0
                   for m in mashi):
                receipt["status"] = "confirmed"
            elif (all(m["checks"][INTER] == "fail" or m["pairs_ambiguous"] for m in mashi)
                  and mashi[0]["ambiguous"] == mashi[1]["ambiguous"] == mashi[2]["ambiguous"]):
                receipt["status"] = "refuted"
    except (RuntimeError, TimeoutError, KeyError) as err:
        receipt["stop_reason"] = f"{type(err).__name__}: {err}"
    finally:
        for k, p in src.items():
            receipt["inputs"][k].update(source_after=sha(p), copy_after=sha(local[k]) if k in local else None)
        if any(x["sha256"] != x["source_after"] or x["sha256"] != x["copy_after"] for x in receipt["inputs"].values()):
            receipt["status"] = "inconclusive"
            receipt["stop_reason"] = "input parity failed"
        save()
    print(receipt.get("metric"), receipt["status"], receipt.get("stop_reason"))
    return 0 if receipt["status"] != "inconclusive" else 1


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1])))
