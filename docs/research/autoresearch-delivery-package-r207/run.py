"""Autoresearch #207 (OBSERVE) series runner. Pattern: n/a | new-case: research harness.

uv run --offline --locked python docs/research/autoresearch-delivery-package-r207/run.py <new_out_dir>
Contract: ../autoresearch-delivery-package-r207.md. Read-only on the pinned packages (hash preflight before and
after); every state is a new ZIP under <out>. Writes <out>/receipt.json.
"""
import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BLENDER = "C:/Program Files/Blender Foundation/Blender 5.1/blender.exe"
WORKER = HERE / "blender_r207.py"
FIXTURES = {
    "W": ("C:/x/ar205/in/W/0000_MoskovskySosh1200.zip",
          "ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d"),
    "S": ("C:/x/ar205/in/A3/0205_ProezdStaropetrovskyi_ZU_7_A.zip",
          "5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f"),
    "A2": ("C:/x/ar205/in/A2/0000_Kpp_1.zip",
           "0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe"),
    "A1": ("C:/x/ar205/in/A1/0000_Nku_1.zip",
           "8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3"),
}
STATES = {"W": ["N", "R"], "S": ["N", "R"], "A2": ["N", "R", "K", "KR"], "A1": []}
VSTAGES = {f"V00{i}" for i in range(1, 8)}
MAF = ("MAF smoothing", "MAF flipped normals")
PIX_TOL = 8  # max channel |diff| > 8/255 counts as changed


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(cmd, log):
    t = time.time()
    with open(log, "w", encoding="utf-8") as f:
        rc = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
    return rc, round(time.time() - t, 3)


def blender(args, log):
    return run([BLENDER, "-b", "--factory-startup", "-noaudio", "--python", str(WORKER), "--", *args], log)


def official(z, out_json, log):
    t = time.time()
    with open(out_json, "w", encoding="utf-8") as f, open(log, "w", encoding="utf-8") as e:
        rc = subprocess.run(["uv", "run", "--offline", "--locked", "python", "tools/qa/validate_package.py",
                             str(z), "--scene", "--profile", "npm", "--json"], cwd=ROOT, stdout=f, stderr=e).returncode
    d = json.loads(Path(out_json).read_text(encoding="utf-8"))
    st = {s["id"]: s["status"] for s in d["stages"]}
    failing = sorted([s["id"], f["name"]] for s in d["stages"] if s["id"] in VSTAGES
                     for f in s["findings"] if f["status"] == "fail")
    maf = {f["name"]: [f["status"], f["observed"][-160:]] for s in d["stages"] for f in s["findings"]
           if f["name"] in MAF}
    return {"rc": rc, "wall_s": round(time.time() - t, 3), "failed_v001_v007": sum(
        1 for k, v in st.items() if k in VSTAGES and v == "fail"), "stages": st, "failing_findings": failing,
        "maf": maf, "code_commit": d.get("code_commit"), "target_sha256": d.get("target_sha256")}


def build_zip(src_zip, member, fbx, out):
    with zipfile.ZipFile(src_zip) as zi, zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as zo:
        for info in zi.infolist():
            data = Path(fbx).read_bytes() if info.filename == member else zi.read(info.filename)
            zo.writestr(info.filename, data, compress_type=info.compress_type)


def pixdiff(a_dir, b_dir):
    out = {}
    for pa in sorted(Path(a_dir).glob("*.png")):
        pb = Path(b_dir) / pa.name
        a = np.asarray(Image.open(pa).convert("RGB"), dtype=np.int16)
        b = np.asarray(Image.open(pb).convert("RGB"), dtype=np.int16)
        out[pa.stem] = round(float((np.abs(a - b).max(axis=2) > PIX_TOL).mean()) * 100, 4)
    return out


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    rec = {"contract": "docs/research/autoresearch-delivery-package-r207.md", "pix_tol": PIX_TOL,
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                      text=True).stdout.strip(),
           "worker_sha256": sha(WORKER), "fixtures": {}}
    for fid, (src, want) in FIXTURES.items():
        d = out / fid
        d.mkdir()
        z = d / Path(src).name
        shutil.copyfile(src, z)
        got = sha(z)
        if got != want:
            raise SystemExit(f"HASH DRIFT {fid} {got}")
        with zipfile.ZipFile(z) as zf:
            members = [i.filename for i in zf.infolist()]
            ground = [m for m in members if m.endswith("_Ground.fbx")]
            if ground:
                zf.extract(ground[0], d / "O")
        f = {"zip_sha256": got, "members": members, "ground_member": ground[0] if ground else None,
             "states": {}}
        rec["fixtures"][fid] = f
        zips = {"O": z}
        if ground:
            o_fbx = d / "O" / ground[0]
            for s in STATES[fid] + (["R"] if "R" in STATES[fid] else []):
                tag = s if s not in f["states"] else s + "2"
                fbx = d / tag / ground[0]
                fbx.parent.mkdir()
                rc, w = blender(["derive", str(o_fbx), str(fbx), s, str(d / f"derive_{tag}.json")],
                                d / f"derive_{tag}.log")
                rep = json.loads((d / f"derive_{tag}.json").read_text(encoding="utf-8"))
                f["states"][tag] = {"derive_rc": rc, "derive_wall_s": w, "derive": rep,
                                    "fbx_sha256": sha(fbx)}
                if tag != "R2":
                    zips[tag] = d / f"{tag}_{z.name}"
                    build_zip(z, ground[0], fbx, zips[tag])
            r1, r2 = f["states"].get("R"), f["states"].get("R2")
            if r1 and r2:
                f["derive_deterministic"] = {
                    "fbx_bytes_equal": r1["fbx_sha256"] == r2["fbx_sha256"],
                    "geom_equal": all(r1["derive"]["meshes"][k]["geom_out"] == r2["derive"]["meshes"][k]["geom_out"]
                                      for k in r1["derive"]["meshes"]),
                    "step_equal": all(r1["derive"]["meshes"][k].get("step") == r2["derive"]["meshes"][k].get("step")
                                      for k in r1["derive"]["meshes"])}
        for tag, zp in zips.items():
            runs = [official(zp, d / f"official_{tag}_r{r}.json", d / f"official_{tag}_r{r}.err") for r in (1, 2, 3)]
            f["states"].setdefault(tag, {})["official"] = runs
            f["states"][tag]["m1_median"] = statistics.median(r["failed_v001_v007"] for r in runs)
            f["states"][tag]["official_identical"] = all(
                (r["stages"], r["failing_findings"], r["maf"]) == (runs[0]["stages"], runs[0]["failing_findings"],
                                                                   runs[0]["maf"]) for r in runs)
            f["states"][tag]["zip_sha256"] = sha(zp)
        if ground:
            rd = {}
            rc, w = blender(["render", str(o_fbx), str(d / "render_O"), "-"], d / "render_O.log")
            rd["O"] = {"rc": rc, "wall_s": w}
            cams = d / "render_O" / "cams.json"
            rc, w = blender(["render", str(o_fbx), str(d / "render_O2"), str(cams), str(d / "render_O")],
                            d / "render_O2.log")
            rd["O2"] = {"rc": rc, "wall_s": w}
            for s in STATES[fid]:
                rc, w = blender(["render", str(d / s / ground[0]), str(d / f"render_{s}"), str(cams),
                                 str(d / "render_O")], d / f"render_{s}.log")
                rd[s] = {"rc": rc, "wall_s": w}
            for s in ["O2"] + STATES[fid]:
                rd[s]["moves_vs_O"] = json.loads((d / f"render_{s}" / "render.json").read_text(
                    encoding="utf-8"))["moves"]
                rd[s]["pix_vs_O"] = pixdiff(d / "render_O", d / f"render_{s}")
            if "R" in STATES[fid]:
                rd["R"]["pix_vs_N"] = pixdiff(d / "render_N", d / "render_R")
            if "KR" in STATES[fid]:
                rd["KR"]["pix_vs_N"] = pixdiff(d / "render_N", d / "render_KR")
            f["render"] = rd
        if sha(src) != want:
            raise SystemExit(f"SOURCE CHANGED {fid}")
        (out / "receipt.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
        print(fid, "done", round(time.time() - t0, 1), flush=True)
    rec["wall_s"] = round(time.time() - t0, 3)
    (out / "receipt.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print("R207-SERIES-OK", rec["wall_s"])


if __name__ == "__main__":
    main()
