"""R221 report-only archive basename preflight (OBSERVE; research harness, not product code).

Reads ZIP member NAMES only (no bytes decoded, no Blender) and predicts whether the official
archive-level checks will report name-dependent failures, and which canonical stem would remove them.
Grammar is shared with the validator: VPM_ARCHIVE / NPM_ARCHIVE (tools/qa/validate_package.py) and
VPM_NAME (src/twinqa/png.py). It never renames anything; refusals are reported, not resolved.

Classes:
  clean      archive stem already binds every member name -> predict 0 name-dependent failures
  candidate  exactly one canonical stem C != stem binds every member -> predict failures on the
             original and 0 on a byte-identical copy named C.zip
  refuse     mismatch but no unique valid C (ambiguous main/Ground FBX, mixed addresses, invalid grammar)
"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "qa"))
from validate_package import NPM_ARCHIVE, VPM_ARCHIVE  # noqa: E402
from twinqa.png import VPM_NAME  # noqa: E402

# Finding names whose verdict depends on the archive basename (validate_package.py / twinqa/png.py).
NAME_FINDINGS = {"vpm": {("V001", "main FBX"), ("V001", "FBX set"), ("V007", "texture address")},
                 "npm": {("V001", "Ground FBX"), ("V012", "FBX names")}}


def _vpm(stem: str, names: list[str]) -> dict:
    fbx = [PurePosixPath(n).name for n in names if n.lower().endswith(".fbx")]
    pngs = [PurePosixPath(n).name for n in names if n.lower().endswith(".png")]
    mains = sorted({n[:-4] for n in fbx if not n[:-4].endswith("_Light")})
    lights = sorted({n[:-len("_Light.fbx")] for n in fbx if n[:-4].endswith("_Light")})
    addrs = sorted({m["address"] for p in pngs if (m := VPM_NAME.match(p))})

    def binds(c: str) -> bool:
        return (mains == [c] and all(l == c for l in lights)
                and all(a == c[3:] for a in addrs))

    if binds(stem):
        return {"class": "clean", "canonical": stem}
    if len(mains) != 1:
        return {"class": "refuse", "reason": f"main FBX stems {mains}"}
    c = mains[0]
    if not VPM_ARCHIVE.match(c):
        return {"class": "refuse", "reason": f"main FBX stem {c} not SM_{{Address}}"}
    if not binds(c):
        return {"class": "refuse", "reason": f"members disagree: lights {lights} addresses {addrs}"}
    return {"class": "candidate", "canonical": c}


def _npm(stem: str, names: list[str]) -> dict:
    fbx = [PurePosixPath(n).name for n in names if n.lower().endswith(".fbx")]
    # Ground-less (OKS-only) NPM packages are common: bind on Ground and numbered part stems together.
    part_any = re.compile(r"^(?P<s>.+)_(0[1-9]|1[0-9]|20)\.fbx$")
    stems = sorted({n[:-len("_Ground.fbx")] for n in fbx if n.endswith("_Ground.fbx")}
                   | {m["s"] for n in fbx if (m := part_any.match(n))})

    def binds(c: str) -> bool:
        part = re.compile(rf"^{re.escape(c)}_(0[1-9]|1[0-9]|20)\.fbx$")
        return (stems == [c] and NPM_ARCHIVE.match(c) is not None
                and all(n == f"{c}_Ground.fbx" or part.match(n) for n in fbx))

    if binds(stem):
        return {"class": "clean", "canonical": stem}
    if len(stems) != 1:
        return {"class": "refuse", "reason": f"Ground/part FBX stems {stems}"}
    c = stems[0]
    if not binds(c):
        return {"class": "refuse", "reason": f"members do not bind {c}: {sorted(fbx)}"}
    return {"class": "candidate", "canonical": c}


def preflight(zip_path: Path, profile: str) -> dict:
    with zipfile.ZipFile(zip_path) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]
    stem = zip_path.stem
    out = (_vpm if profile == "vpm" else _npm)(stem, names)
    out.update(stem=stem, profile=profile, members=len(names))
    return out


if __name__ == "__main__":
    import json
    for p in sys.argv[1:]:
        prof = "vpm" if Path(p).name.startswith("SM_") else "npm"
        print(json.dumps(preflight(Path(p), prof), ensure_ascii=False))
