"""Round 197 (OBSERVE): per-mesh intra/inter-component split of the V004 topology count of a ZIP.

Driver for decompose_blender.py (see its docstring for the method). Reads the ZIP only,
extracts each FBX member to a fresh temporary directory, runs the Blender side through the
project runner (dt_ai.core.blender_runner, as twinqa.scene.readback does) and, with
--official, checks parity of `total` against topo_breakdown.py's official readback counts.
A member Blender cannot import (e.g. a lights-only FBX) is recorded `not_measured`.
(Attempt 1, a pure-Python split through tools/qa/archive_diff.py with the counter's internal
broad phase, ran > 6 min on KPP1 NPM without finishing and could not share the readback's
BVH candidates; replaced by this parity-by-construction route.)

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package/decompose.py ZIP OUT.json
       [--official TOPO.json] [--inject]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
SCRIPT = Path(__file__).with_name("decompose_blender.py")
LIMIT = 100  # standards/{NPM,VPM}_STANDARD.yaml geometry.duplicate_or_self_intersection_count_max


def run_member(fbx: Path, tmp: Path, inject: bool) -> dict:
    from dt_ai.core.blender_runner import run_blender
    out = tmp / f"{fbx.stem}.split.json"
    args = [str(fbx), str(out)] + (["--inject"] if inject else [])
    return run_blender(SCRIPT, args, output_json=out, timeout=1800, log_path=tmp / f"{fbx.stem}.log")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--official", type=Path)
    ap.add_argument("--inject", action="store_true")
    a = ap.parse_args(argv)
    if a.out.exists() or a.out.resolve() == a.zip.resolve():
        print(f"refuse: {a.out} exists or aliases the input")
        return 2
    zip_bytes = a.zip.read_bytes()
    official = {}
    if a.official:
        for m in json.loads(a.official.read_text(encoding="utf-8"))["members"]:
            for mesh in m["meshes"]:
                official[(Path(m["member"]).name, mesh["name"])] = mesh["topology"]
    out = {"zip": a.zip.name, "zip_sha256": hashlib.sha256(zip_bytes).hexdigest(),
           "script_sha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(), "members": []}
    t0 = time.perf_counter()
    with zipfile.ZipFile(a.zip) as zf, tempfile.TemporaryDirectory() as tmp:
        for name in sorted(n for n in zf.namelist() if n.lower().endswith(".fbx")):
            data = zf.read(name)
            fbx = Path(tmp) / Path(name).name
            fbx.write_bytes(data)
            rec = {"member": name, "sha256": hashlib.sha256(data).hexdigest(), "meshes": []}
            try:
                rb = run_member(fbx, Path(tmp), a.inject)
            except Exception as exc:  # recorded as not measured, never hidden
                rec["not_measured"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                out["members"].append(rec)
                continue
            if rb.get("error"):
                rec["not_measured"] = rb["error"][:200]
            for row in rb.get("meshes", []):
                ref = official.get((Path(name).name, row["name"]))
                if ref and "error" not in ref:
                    row["official_total"] = ref["duplicates_and_self_intersections"]
                    row["parity"] = ref == {k: row["total"].get(k) for k in ref}
                row["fails_v004_limit"] = row["total"]["duplicates_and_self_intersections"] > LIMIT
                row["component_local_can_pass"] = row["best_component_local_total"] <= LIMIT
                row["inter_only_fix_can_pass"] = row["remaining_if_only_inter_removed"] <= LIMIT
                rec["meshes"].append(row)
                inj = row.get("inject") or {}
                print(name, row["name"], row["polygons"], "comps", row["components"],
                      "total", row["total"]["duplicates_and_self_intersections"],
                      "official", row.get("official_total"), "parity", row.get("parity"),
                      "inter", row["inter_self_intersections"], "share", row["inter_share"],
                      "best_local", row["best_component_local_total"],
                      "inj_inter", inj.get("inter_self_intersections"), "inj_intra", inj.get("intra_self_intersections"),
                      "wall", row["wall_s"], flush=True)
            out["members"].append(rec)
    out["wall_s"] = round(time.perf_counter() - t0, 3)
    if a.zip.read_bytes() != zip_bytes:
        print("refuse: input changed during the run")
        return 2
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wall_s", out["wall_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
