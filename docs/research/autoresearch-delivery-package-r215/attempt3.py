"""Autoresearch #215 attempt 3 (OBSERVE): state C = U + weld/dissolve degenerates at 1e-5 m, official x3.

uv run --offline --locked python docs/research/autoresearch-delivery-package-r215/attempt3.py <series_dir>
Reuses the attempt-2 series dir (O FBX, original ZIP copy). Writes <series_dir>/attempt3.json.
"""
import json
import statistics
import sys
from pathlib import Path

import run as r

series = Path(sys.argv[1])
d = series / "W"
member = json.loads((series / "receipt.json").read_text(encoding="utf-8"))["W"]["ground_member"]
z = d / Path(r.W[0]).name
if r.sha(z) != r.W[1]:
    raise SystemExit("HASH DRIFT")
o_fbx = d / "O" / member
out: dict = {"runner_sha256": r.sha(Path(__file__)), "worker_sha256": r.sha(r.WORKER)}
for tag in ("C", "C2"):
    fbx = d / tag / member
    fbx.parent.mkdir()
    rc, w = r.blender(["derive", str(o_fbx), str(fbx), "C", str(d / f"derive_{tag}.json")], d / f"derive_{tag}.log")
    out[tag] = {"derive_rc": rc, "derive_wall_s": w, "fbx_sha256": r.sha(fbx),
                "derive": json.loads((d / f"derive_{tag}.json").read_text(encoding="utf-8"))}
out["deterministic_geom"] = out["C"]["derive"]["out"]["geom"] == out["C2"]["derive"]["out"]["geom"]
zc = d / f"C_{z.name}"
r.build_zip(z, member, d / "C" / member, zc)
runs = [r.official(zc, d / f"official_C_r{i}.json", d / f"official_C_r{i}.err") for i in (1, 2, 3)]
out["official"] = runs
ok = all(x["failed_v001_v007"] is not None for x in runs)
out["m1_median"] = statistics.median(x["failed_v001_v007"] for x in runs) if ok else None
out["official_identical"] = ok and all((x["stages"], x["failing_findings"]) == (runs[0]["stages"],
                                       runs[0]["failing_findings"]) for x in runs)
rc = r.blender(["render", str(d / "C" / member), str(d / "render_C"), str(d / "render_O" / "cams.json"), str(o_fbx)],
               d / "render_C.log")
out["surface_vs_O"] = json.loads((d / "render_C" / "render.json").read_text(encoding="utf-8"))["surface"]
if r.sha(r.W[0]) != r.W[1]:
    raise SystemExit("SOURCE CHANGED")
(series / "attempt3.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("R215-ATTEMPT3-OK", out["m1_median"], [x["failed_v001_v007"] for x in runs])
