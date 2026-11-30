"""Autoresearch #215 post-hoc (OBSERVE, after the frozen series; not keep evidence).

uv run --offline --locked python docs/research/autoresearch-delivery-package-r215/posthoc.py <series_dir>
1. U2 (second derive of the same step, different float bytes) -> one official run: does the U verdict transfer?
2. Look-gate calibration view: flat light + one colour per material (marking = white), renders O (cams), N, U, D;
   the frozen D control must now exceed the 0.5 % gate, else the look result stays not measured.
Writes <series_dir>/posthoc.json.
"""
import json
import os
import sys
from pathlib import Path

import run as r

series = Path(sys.argv[1])
d = series / "W"
member = json.loads((series / "receipt.json").read_text(encoding="utf-8"))["W"]["ground_member"]
z = d / Path(r.W[0]).name
out: dict = {"runner_sha256": r.sha(Path(__file__))}
u2zip = d / f"U2_{z.name}"
if not u2zip.exists():
    r.build_zip(z, member, d / "U2" / member, u2zip)
out["U2_official"] = r.official(u2zip, d / "official_U2_r1.json", d / "official_U2_r1.err")
out["U2_zip_sha256"] = r.sha(u2zip)
os.environ["R215_FLAT_MATCOLOR"] = "1"
o_fbx = d / "O" / member
rc = {"O": r.blender(["render", str(o_fbx), str(d / "flat_O"), "-", "-"], d / "flat_O.log")}
cams = d / "flat_O" / "cams.json"
for s in ("N", "U", "D"):
    rc[s] = r.blender(["render", str(d / s / member), str(d / f"flat_{s}"), str(cams), "-"], d / f"flat_{s}.log")
out["flat_rc"] = rc
out["flat_pix_vs_N"] = {s: r.pixdiff(d / "flat_N", d / f"flat_{s}") for s in ("O", "U", "D")}
out["flat_max_vs_N"] = {s: max(v.values()) for s, v in out["flat_pix_vs_N"].items()}
(series / "posthoc.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("R215-POSTHOC-OK", out["flat_max_vs_N"], out["U2_official"]["failed_v001_v007"])
