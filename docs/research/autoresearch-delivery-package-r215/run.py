"""Autoresearch #215 (OBSERVE) series runner. Pattern: n/a | new-case: research harness.

uv run --offline --locked python docs/research/autoresearch-delivery-package-r215/run.py <new_out_dir>
Contract: ../autoresearch-delivery-package-r215.md. Read-only on the pinned packages (hash preflight before and
after); every state is a new ZIP under <out>. Writes <out>/receipt.json. Reuses the #207 runner shape.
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
WORKER = HERE / "blender_r215.py"
W = ("C:/x/ar205/in/W/0000_MoskovskySosh1200.zip",
     "ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d")
COLLATERAL = {
    "A2": ("C:/x/ar205/in/A2/0000_Kpp_1.zip", "0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe"),
    "S": ("C:/x/ar205/in/A3/0205_ProezdStaropetrovskyi_ZU_7_A.zip",
          "5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f"),
}
STATES = ["N", "U", "D"]
VSTAGES = {f"V00{i}" for i in range(1, 8)}
SECONDARY = ("ground skirt depth", "topology defects", "duplicate vertices", "co-directional clearance")
PIX_TOL = 8  # max channel |diff| > 8/255 counts as changed
LOOK_GATE = 0.5  # % changed pixels
CAP_S = 40 * 60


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
    d = json.loads(Path(out_json).read_text(encoding="utf-8") or "null")
    if d is None:  # official CLI crashed: record, never hide (attempt 1: GEOSException in V004 clearance)
        err = Path(log).read_text(encoding="utf-8", errors="replace").strip().splitlines()
        return {"rc": rc, "wall_s": round(time.time() - t, 3), "failed_v001_v007": None, "stages": None,
                "failing_findings": None, "secondary": None, "crash": err[-1][:300] if err else "no output"}
    st = {s["id"]: s["status"] for s in d["stages"]}
    failing = sorted([s["id"], f["name"]] for s in d["stages"] if s["id"] in VSTAGES
                     for f in s["findings"] if f["status"] == "fail")
    sec = {f["name"]: [f["status"], str(f.get("observed"))[:400]] for s in d["stages"] for f in s["findings"]
           if f["name"] in SECONDARY}
    return {"rc": rc, "wall_s": round(time.time() - t, 3), "failed_v001_v007": sum(
        1 for k, v in st.items() if k in VSTAGES and v == "fail"), "stages": st, "failing_findings": failing,
        "secondary": sec, "code_commit": d.get("code_commit"), "target_sha256": d.get("target_sha256")}


def build_zip(src_zip, member, fbx, out):
    with zipfile.ZipFile(src_zip) as zi, zipfile.ZipFile(out, "x", zipfile.ZIP_DEFLATED) as zo:
        for info in zi.infolist():
            data = Path(fbx).read_bytes() if info.filename == member else zi.read(info.filename)
            zo.writestr(info.filename, data, compress_type=info.compress_type)


def pixdiff(a_dir, b_dir):
    out = {}
    for pa in sorted(Path(a_dir).glob("*.png")):
        a = np.asarray(Image.open(pa).convert("RGB"), dtype=np.int16)
        b = np.asarray(Image.open(Path(b_dir) / pa.name).convert("RGB"), dtype=np.int16)
        out[pa.stem] = round(float((np.abs(a - b).max(axis=2) > PIX_TOL).mean()) * 100, 4)
    return out


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.time()
    rec = {"contract": "docs/research/autoresearch-delivery-package-r215.md", "pix_tol": PIX_TOL,
           "look_gate_pct": LOOK_GATE,
           "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                      text=True).stdout.strip(),
           "worker_sha256": sha(WORKER), "runner_sha256": sha(Path(__file__)), "collateral": {}}
    src, want = W
    d = out / "W"
    d.mkdir()
    z = d / Path(src).name
    shutil.copyfile(src, z)
    if sha(z) != want:
        raise SystemExit(f"HASH DRIFT W {sha(z)}")
    with zipfile.ZipFile(z) as zf:
        members = [i.filename for i in zf.infolist()]
        member = [m for m in members if m.endswith("_Ground.fbx")][0]
        zf.extract(member, d / "O")
    o_fbx = d / "O" / member
    f = {"zip_sha256": want, "members": members, "ground_member": member, "states": {}}
    rec["W"] = f
    zips = {"O": z}
    for tag in STATES + ["U2"]:
        s = tag[0]
        fbx = d / tag / member
        fbx.parent.mkdir()
        rc, w = blender(["derive", str(o_fbx), str(fbx), s, str(d / f"derive_{tag}.json")], d / f"derive_{tag}.log")
        f["states"][tag] = {"derive_rc": rc, "derive_wall_s": w, "fbx_sha256": sha(fbx),
                            "derive": json.loads((d / f"derive_{tag}.json").read_text(encoding="utf-8"))}
        if tag != "U2":
            zips[tag] = d / f"{tag}_{z.name}"
            build_zip(z, member, fbx, zips[tag])
    u, u2 = f["states"]["U"], f["states"]["U2"]
    f["derive_deterministic"] = {"fbx_bytes_equal": u["fbx_sha256"] == u2["fbx_sha256"],
                                 "geom_equal": u["derive"]["out"]["geom"] == u2["derive"]["out"]["geom"]}
    for r in (1, 2, 3):  # interleaved rounds: O N U D per round
        for tag, zp in zips.items():
            if time.time() - t0 > CAP_S:
                rec["budget_stop"] = {"after_s": round(time.time() - t0, 3), "round": r, "state": tag}
                break
            res = official(zp, d / f"official_{tag}_r{r}.json", d / f"official_{tag}_r{r}.err")
            f["states"].setdefault(tag, {}).setdefault("official", []).append(res)
        if "budget_stop" in rec:
            break
    for tag, zp in zips.items():
        runs = f["states"][tag].get("official", [])
        f["states"][tag]["zip_sha256"] = sha(zp)
        if len(runs) == 3 and all(r["failed_v001_v007"] is not None for r in runs):
            f["states"][tag]["m1_median"] = statistics.median(r["failed_v001_v007"] for r in runs)
            f["states"][tag]["official_identical"] = all(
                (r["stages"], r["failing_findings"]) == (runs[0]["stages"], runs[0]["failing_findings"]) for r in runs)
    rd = {}
    rd["O"] = dict(zip(("rc", "wall_s"), blender(["render", str(o_fbx), str(d / "render_O"), "-", "-"],
                                                 d / "render_O.log")))
    cams = d / "render_O" / "cams.json"
    rd["O2"] = dict(zip(("rc", "wall_s"), blender(["render", str(o_fbx), str(d / "render_O2"), str(cams), str(o_fbx)],
                                                  d / "render_O2.log")))
    for s in STATES:
        rd[s] = dict(zip(("rc", "wall_s"), blender(["render", str(d / s / member), str(d / f"render_{s}"), str(cams),
                                                    str(o_fbx)], d / f"render_{s}.log")))
    for s in ["O2"] + STATES:
        rd[s]["surface_vs_O"] = json.loads((d / f"render_{s}" / "render.json").read_text(encoding="utf-8"))["surface"]
        rd[s]["pix_vs_O"] = pixdiff(d / "render_O", d / f"render_{s}")
    for s in ("U", "D"):
        rd[s]["pix_vs_N"] = pixdiff(d / "render_N", d / f"render_{s}")
        rd[s]["max_pix_vs_N"] = max(rd[s]["pix_vs_N"].values())
    f["render"] = rd
    for cid, (csrc, cwant) in COLLATERAL.items():
        cd = out / cid
        cd.mkdir()
        if sha(csrc) != cwant:
            rec["collateral"][cid] = {"status": "not_measured", "why": "hash drift"}
            continue
        with zipfile.ZipFile(csrc) as zf:
            g = [m for m in zf.namelist() if m.endswith("_Ground.fbx")]
            if not g:
                rec["collateral"][cid] = {"status": "not_exercised", "why": "no Ground FBX"}
                continue
            zf.extract(g[0], cd)
        rc, _ = blender(["inventory", str(cd / g[0]), str(cd / "inventory.json")], cd / "inventory.log")
        inv = json.loads((cd / "inventory.json").read_text(encoding="utf-8"))
        fired = sum(v["marking_faces"] for v in inv.values())
        rec["collateral"][cid] = {"status": "exercised" if fired else "not_exercised", "marking_faces": fired,
                                  "inventory": inv}
    for p, want_h in [W] + list(COLLATERAL.values()):
        if sha(p) != want_h:
            raise SystemExit(f"SOURCE CHANGED {p}")
    rec["wall_s"] = round(time.time() - t0, 3)
    (out / "receipt.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print("R215-SERIES-OK", rec["wall_s"])


def posthoc(series):
    """Post-hoc (after the frozen series; not keep evidence): U2 official x1 + flat per-material look calibration."""
    import os
    d = series / "W"
    member = json.loads((series / "receipt.json").read_text(encoding="utf-8"))["W"]["ground_member"]
    z = d / Path(W[0]).name
    out: dict = {"runner_sha256": sha(Path(__file__))}
    u2zip = d / f"U2_{z.name}"
    if not u2zip.exists():
        build_zip(z, member, d / "U2" / member, u2zip)
    out["U2_official"] = official(u2zip, d / "official_U2_r1.json", d / "official_U2_r1.err")
    out["U2_zip_sha256"] = sha(u2zip)
    os.environ["R215_FLAT_MATCOLOR"] = "1"
    o_fbx = d / "O" / member
    rc = {"O": blender(["render", str(o_fbx), str(d / "flat_O"), "-", "-"], d / "flat_O.log")}
    cams = d / "flat_O" / "cams.json"
    for s in ("N", "U", "D"):
        rc[s] = blender(["render", str(d / s / member), str(d / f"flat_{s}"), str(cams), "-"], d / f"flat_{s}.log")
    os.environ.pop("R215_FLAT_MATCOLOR")
    out["flat_rc"] = rc
    out["flat_pix_vs_N"] = {s: pixdiff(d / "flat_N", d / f"flat_{s}") for s in ("O", "U", "D")}
    out["flat_max_vs_N"] = {s: max(v.values()) for s, v in out["flat_pix_vs_N"].items()}
    (series / "posthoc.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("R215-POSTHOC-OK", out["flat_max_vs_N"], out["U2_official"]["failed_v001_v007"])


def attempt3(series):
    """Attempt 3: state C = U + weld/dissolve degenerates at 1e-5 m, official x3, surface distances vs O."""
    d = series / "W"
    member = json.loads((series / "receipt.json").read_text(encoding="utf-8"))["W"]["ground_member"]
    z = d / Path(W[0]).name
    if sha(z) != W[1]:
        raise SystemExit("HASH DRIFT")
    o_fbx = d / "O" / member
    out: dict = {"runner_sha256": sha(Path(__file__)), "worker_sha256": sha(WORKER)}
    for tag in ("C", "C2"):
        fbx = d / tag / member
        fbx.parent.mkdir()
        rc, w = blender(["derive", str(o_fbx), str(fbx), "C", str(d / f"derive_{tag}.json")], d / f"derive_{tag}.log")
        out[tag] = {"derive_rc": rc, "derive_wall_s": w, "fbx_sha256": sha(fbx),
                    "derive": json.loads((d / f"derive_{tag}.json").read_text(encoding="utf-8"))}
    out["deterministic_geom"] = out["C"]["derive"]["out"]["geom"] == out["C2"]["derive"]["out"]["geom"]
    zc = d / f"C_{z.name}"
    build_zip(z, member, d / "C" / member, zc)
    runs = [official(zc, d / f"official_C_r{i}.json", d / f"official_C_r{i}.err") for i in (1, 2, 3)]
    out["official"] = runs
    ok = all(x["failed_v001_v007"] is not None for x in runs)
    out["m1_median"] = statistics.median(x["failed_v001_v007"] for x in runs) if ok else None
    out["official_identical"] = ok and all((x["stages"], x["failing_findings"]) == (runs[0]["stages"],
                                           runs[0]["failing_findings"]) for x in runs)
    blender(["render", str(d / "C" / member), str(d / "render_C"), str(d / "render_O" / "cams.json"), str(o_fbx)],
            d / "render_C.log")
    out["surface_vs_O"] = json.loads((d / "render_C" / "render.json").read_text(encoding="utf-8"))["surface"]
    if sha(W[0]) != W[1]:
        raise SystemExit("SOURCE CHANGED")
    (series / "attempt3.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("R215-ATTEMPT3-OK", out["m1_median"], [x["failed_v001_v007"] for x in runs])


if __name__ == "__main__":
    if sys.argv[1] in ("posthoc", "attempt3"):
        {"posthoc": posthoc, "attempt3": attempt3}[sys.argv[1]](Path(sys.argv[2]))
    else:
        main()
