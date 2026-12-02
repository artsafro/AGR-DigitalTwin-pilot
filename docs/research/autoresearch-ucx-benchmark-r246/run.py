"""R246: bounded fresh confirmation of R244's missing-UCX cause."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

from twinqa import scene
from twinqa.profiles import load_profiles

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "tools" / "methods"))
import methods_metrics as mm  # noqa: E402

BANK = Path("C:/x/ev_t_5a655922/r241/in")
CASES = {
    "kpp1_v005": ("SM_Kpp_1.fbx", "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398"),
    "skolkovo": ("SM_BolshoyBulvar_64.fbx", "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014"),
    "mashi": ("SM_MashiPoryvaevoj_34_001.fbx", "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd"),
    "ac08_v010": ("SM_Nku_1.fbx", "ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b"),
    "tow02_v005": ("SM_Vyatskaya_Vl_47_49_013_Main.fbx", "ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a"),
}
BUILT = "K2_tow02_section_boxes"
PINS = {**CASES, BUILT: ("SM_Vyatskaya_Vl_47_49_013.fbx", "08c51a3b31110a5aab68f7f0232461ae126fc4c769c7b3bae3022f4dc8cd01f7")}
PRESENT = "UCX present"
BUDGET = "UCX triangle budget"
AC08 = "ac08_v010"
TOW = "tow02_v005"
WALL_S = 660


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def observe(rb, profile):
    result = mm.ucx_check(rb, profile)
    inventory = sorted([m["name"], m["triangles"]] for m in mm.model_meshes(rb))
    hard = sorted(name for name, status in result["checks"].items() if status == "fail" and "advisory" not in name)
    return {"model_inventory": inventory, "hard_failures": hard, **result}


def assess(runs):
    if len(runs) != 3 or any(set(r) != {*PINS, "null", "remove"} for r in runs):
        return {"status": "inconclusive"}
    counts = {"original": [sum(r[k]["status"] != "pass" for k in CASES) for r in runs],
              "ac08_null": [sum(r["null" if k == AC08 else k]["status"] != "pass" for k in CASES) for r in runs]}
    result = {"status": "inconclusive", "metric": {k: {"counts": v, "median": statistics.median(v),
              "range": [min(v), max(v)]} for k, v in counts.items()},
              "paired_deltas": [b - a for a, b in zip(*counts.values(), strict=True)]}
    facts = [{k: {field: value for field, value in row.items() if field not in {"fbx_sha256", "wall_s"}}
              for k, row in r.items()} for r in runs]
    result["unstable_cases"] = [k for k in runs[0] if any(f[k] != facts[0][k] for f in facts[1:])]
    controls = []
    findings = []
    for r in runs:
        base, null, removed, built, tow = (r[k] for k in (AC08, "null", "remove", BUILT, TOW))
        controls.append(bool(base["model_inventory"] and base["pieces"] == null["pieces"] > 0
                             and base["checks"] == null["checks"] and base["status"] == null["status"] == "open"
                             and base["model_inventory"] == null["model_inventory"] == removed["model_inventory"]
                             and removed["pieces"] == 0 and null["checks"].get(PRESENT) == "pass"
                             and removed["checks"].get(PRESENT) == "fail" and removed["status"] == "fail"
                             and removed["hard_failures"] == [PRESENT] and built["checks"].get(PRESENT) == "pass"
                             and built["checks"].get(BUDGET) == "fail"))
        findings.append(bool(tow["model_inventory"] and tow["pieces"] == 0 and tow["status"] == "fail"
                             and tow["checks"].get(PRESENT) == "fail" and tow["hard_failures"] == [PRESENT]))
    result.update(controls=controls, prediction=findings)
    if all(controls) and not result["unstable_cases"]:
        result["status"] = "confirmed" if all(findings) else "refuted" if not any(findings) else "inconclusive"
    return result


def main(out, bank):
    start = time.monotonic()
    sources = {k: bank / k / name for k, (name, _) in PINS.items()}
    blender = scene.find_blender()
    if blender is None:
        raise RuntimeError("Blender 5.1.2 unavailable")
    version = subprocess.check_output([blender, "--version"], text=True, timeout=20).splitlines()[0]
    if version != "Blender 5.1.2" or any(sha(p) != PINS[k][1] for k, p in sources.items()):
        raise ValueError("Blender version or input digest mismatch")
    out.mkdir(parents=True, exist_ok=False)
    os.environ["TWINQA_LOG_DIR"] = str(out / "logs")
    profile = load_profiles().profile("vpm")
    copies = {}
    inputs = {}
    for k, src in sources.items():
        path = out / "in" / k / src.name
        path.parent.mkdir(parents=True)
        shutil.copyfile(src, path)
        copy_sha = sha(path)
        if copy_sha != PINS[k][1]:
            raise ValueError(f"copy digest mismatch: {k}")
        copies[k] = path
        inputs[k] = {"source": str(src), "sha256": PINS[k][1], "copy_before": copy_sha}
    receipt = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), "blender": version,
               "inputs": inputs, "runs": [], "status": "inconclusive"}

    def remaining():
        seconds = int(WALL_S - (time.monotonic() - start))
        if seconds <= 0:
            raise TimeoutError(f"{WALL_S}s budget exhausted")
        return seconds

    def save():
        receipt["wall_s"] = round(time.monotonic() - start, 2)
        pending = out / "receipt.pending.json"
        pending.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
        pending.replace(out / "receipt.json")

    try:
        for i in range(3):
            paths = dict(copies)
            trial = {}
            receipt["runs"].append(trial)
            for mode in ("null", "remove"):
                src = copies[AC08]
                dst = out / f"trial-{i + 1}" / mode / src.name
                dst.parent.mkdir(parents=True)
                with (dst.parent / "export.log").open("xb") as log:
                    subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
                                    "--python", str(HERE / "mutate_blender.py"), "--", str(src), str(dst), mode],
                                   check=True, timeout=remaining(), stdout=log, stderr=subprocess.STDOUT)
                paths[mode] = dst
            for key, path in paths.items():
                tick = time.monotonic()
                digest = sha(path)
                rb = scene.readback(path, blender, timeout=remaining())
                if not rb.get("readback_ok") or sha(path) != digest:
                    raise ValueError(f"readback or operand parity failed: {key}")
                row = observe(rb, profile)
                trial[key] = {**row, "fbx_sha256": digest, "wall_s": round(time.monotonic() - tick, 2)}
                print(i + 1, key, row["status"], row["pieces"], row["hard_failures"], flush=True)
                save()
                remaining()
        receipt.update(assess(receipt["runs"]))
    except (ValueError, RuntimeError, TimeoutError, OSError, subprocess.SubprocessError) as exc:
        receipt.update(status="inconclusive", stop_reason=str(exc))
    finally:
        for k, row in inputs.items():
            row.update(source_after=sha(sources[k]), copy_after=sha(copies[k]))
            if row["source_after"] != row["sha256"] or row["copy_after"] != row["sha256"]:
                receipt.update(status="inconclusive", stop_reason=f"input parity failed: {k}")
        save()
    print(receipt.get("metric"), receipt["status"], receipt.get("stop_reason"), flush=True)
    return int(receipt["status"] == "inconclusive")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bank", type=Path, default=BANK)
    args = parser.parse_args()
    raise SystemExit(main(args.output.resolve(), args.bank.resolve()))
