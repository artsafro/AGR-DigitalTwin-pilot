"""#211 OBSERVE: V007 one-colour full-size map — per-PNG SINTEZ agreement, tolerance margin, collateral, card number.

Usage (repo root): uv run --offline --locked python docs/research/autoresearch-delivery-package-r211/run.py OUT STAGE
  STAGE: pins | scan | oracle | perturb | card | all
  internal: run.py wrap ZIP {base|p}   (one official validate_package.py process, P injected or not)
Contract: docs/research/autoresearch-delivery-package-r211.md. Production code is not edited: P lives here only.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
EV = Path("G:/Мой диск/AGR-evidence")
STAR = Path("C:/x/staropetrovskiy-maf-claude/site5/sintez_vpm")
PLACEHOLDER = 256  # standards/VPM_STANDARD.yaml textures.flat_placeholder.size_px
STAGES = ["V001", "V002", "V003", "V004", "V005", "V006", "V007"]
STAR_PKGS = ["customer"] + [f"v00{i}" for i in range(1, 8)]
STAR_ZIP = "SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip"
# Oracle packages: id -> (zip, oracle file, kind)
ORACLE = {f"kpp-v00{i}": (EV / f"1278-kpp1-package/sintez-v00{i}/SM_Kpp_1.zip",
                          EV / f"1278-kpp1-package/sintez-v00{i}/agr_check.json", "raw") for i in range(1, 5)}
ORACLE.update({f"ac08-v0{v}": (EV / f"559-tec26-oks-ac08-pilot-v0{v}/SM_Nku_1.zip",
                               EV / f"559-tec26-oks-ac08-pilot-v0{v}/sintez-summary.json", "summary")
               for v in ("07", "09", "10")})
ORACLE.update({f"star-{p}": (STAR / f"pkg_{p}" / STAR_ZIP, STAR / f"result_{p}.json", "raw") for p in STAR_PKGS})
ACCEPTED = {"d84d1df0": "KPP1 #1609 v004", "23aac6a5": "ELV delivered", "2fe98379": "AC08 v010", "32e415f8": "Star v007"}
WITNESS = {"1e7dde5a": "KPP1 #1278 v001", "3f4876ad": "KPP1 #1278 v002"}
CARD = {"kpp-v002": ORACLE["kpp-v002"][0], "kpp-v003": ORACLE["kpp-v003"][0], "ac08-v010": ORACLE["ac08-v010"][0],
        "kpp1609-v004": EV / "1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip",
        "elv": EV / "1104-elv-delivered/SM_Elevatornaya_1.zip"}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def p_fires(im: Image.Image) -> bool:
    """Candidate P (frozen): exactly one colour and not the 256 px placeholder."""
    return im.getcolors(1) is not None and im.size != (PLACEHOLDER, PLACEHOLDER)


def png_row(name: str, data: bytes) -> dict:
    im = Image.open(io.BytesIO(data))
    im.load()
    colors = im.getcolors(65)
    arr = np.asarray(im.convert("RGBA") if im.mode == "P" else im)
    rng = int((arr.reshape(-1, arr.shape[-1] if arr.ndim == 3 else 1).max(0).astype(int)
               - arr.reshape(-1, arr.shape[-1] if arr.ndim == 3 else 1).min(0).astype(int)).max())
    return {"name": name, "size": list(im.size), "mode": im.mode,
            "distinct": len(colors) if colors is not None else ">65", "range": rng, "P": p_fires(im)}


def scan_zip(path: str) -> dict:
    rows = []
    with zipfile.ZipFile(path) as z:
        for i in sorted(z.infolist(), key=lambda i: i.filename):
            if i.filename.lower().endswith(".png"):
                try:
                    rows.append(png_row(i.filename, z.read(i)))
                except Exception as exc:  # recorded, not hidden
                    rows.append({"name": i.filename, "error": repr(exc)})
    return {"path": path, "png": rows}


def stage_pins(out: Path):
    lst = [l.strip() for l in (out / "drive_vpm_zips.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
    paths = [str(EV / l[2:]) if l.startswith("./") else l for l in lst]
    paths += [str(STAR / f"pkg_{p}" / STAR_ZIP) for p in STAR_PKGS]
    paths += [str(p) for p in CARD.values()] + [str(z) for z, _, _ in ORACLE.values()]
    pins, seen = {}, {}
    for p in sorted(set(paths)):
        if "sokol" in p.lower():
            continue
        h = sha(Path(p))
        pins[p] = h
        seen.setdefault(h, p)
    oracle = {k: sha(o) for k, (_, o, _) in ORACLE.items()}
    (out / "pins.json").write_text(json.dumps({"zips": pins, "unique": seen, "oracle": oracle}, indent=1,
                                              ensure_ascii=False), encoding="utf-8")
    print("pins", len(pins), "unique", len(seen))


def preflight(out: Path) -> dict:
    pins = json.loads((out / "pins.json").read_text(encoding="utf-8"))
    return pins


def label(h: str) -> str:
    for k, v in ACCEPTED.items():
        if h.startswith(k):
            return "accepted: " + v
    for k, v in WITNESS.items():
        if h.startswith(k):
            return "witness: " + v
    return "unlabelled"


def stage_scan(out: Path):
    pins = preflight(out)
    uniq = pins["unique"]
    for run in (1, 2, 3):
        t = time.time()
        with ProcessPoolExecutor(6) as ex:
            res = dict(zip(uniq, ex.map(scan_zip, list(uniq.values()))))
        for h, r in res.items():
            r["label"] = label(h)
            if r["label"] == "unlabelled" and "FINAL-2026-10-22" in r["path"]:
                r["label"] = "delivered-by-path"  # contract addendum (before measuring)
        (out / f"scan{run}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
        print("scan run", run, round(time.time() - t, 1), "s", sha(out / f"scan{run}.json")[:12], flush=True)


def sintez_set(path: Path, kind: str) -> tuple[str, set[str]]:
    d = json.loads(path.read_text(encoding="utf-8"))
    s = json.dumps(d, ensure_ascii=False)
    if kind == "summary":
        fails = [r for r in d["failed"]["hp"] if r.get("req") == "2.5.3.1"]
        hit = bool(fails)
        names = set(re.findall(r"(T_[^\s\"\\:]+\.png)[^\"]{0,40}одноцвет", s)) if hit else set()
        return ("failed" if hit else "not_failed"), names
    reqs = [r for side in ("hp",) for r in _reqs(d, side) if r.get("req_num") == "2.5.3.1"]
    if not reqs:
        return "absent", set()
    r = reqs[0]
    return r.get("state", "?"), set(re.findall(r"(T_[^\s:]+\.png): одноцвет", r.get("errors", "")))


def _reqs(d, side):
    x = d.get(side, d)
    found = []

    def walk(o):
        if isinstance(o, dict):
            if "req_num" in o:
                found.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(x)
    return found


def stage_oracle(out: Path):
    pins = preflight(out)
    scans = [json.loads((out / f"scan{r}.json").read_text(encoding="utf-8")) for r in (1, 2, 3)]
    stable = scans[0] == scans[1] == scans[2]
    scan = scans[0]
    rows, fn, fp, tp, tn, margin = {}, 0, 0, 0, 0, []
    for k, (z, o, kind) in ORACLE.items():
        h = pins["zips"][str(z)]
        assert sha(o) == pins["oracle"][k], k
        state, flagged = sintez_set(o, kind)
        pngs = scan[h]["png"]
        ours = {Path(p["name"]).name for p in pngs if p.get("P")}
        names = {Path(p["name"]).name for p in pngs}
        f_n, f_p = sorted(flagged - ours), sorted(ours - flagged)
        fn += len(f_n)
        fp += len(f_p)
        tp += len(flagged & ours)
        tn += len(names - flagged - ours)
        rows[k] = {"zip_sha": h[:12], "label": label(h), "sintez_2531": state, "sintez_flagged": sorted(flagged),
                   "P": sorted(ours), "FN": f_n, "FP": f_p, "png": len(pngs), "unknown_names": sorted(flagged - names)}
        if state == "verified" or state == "not_failed":
            for p in pngs:
                if not p.get("P") and "error" not in p and p["size"] != [PLACEHOLDER, PLACEHOLDER]:
                    margin.append({"pkg": k, "name": Path(p["name"]).name, "size": p["size"], "mode": p["mode"],
                                   "distinct": p["distinct"], "range": p["range"], "sintez": state})
    margin.sort(key=lambda m: (m["distinct"] if isinstance(m["distinct"], int) else 99, m["range"]))
    coll = []
    for h, r in scan.items():
        hits = [p["name"] for p in r["png"] if p.get("P")]
        errs = [p["name"] for p in r["png"] if "error" in p]
        coll.append({"sha": h[:12], "label": r["label"], "path": r["path"], "png": len(r["png"]),
                     "P": hits, "errors": errs})
    res = {"scan_stable_3of3": stable, "per_png": {"TP": tp, "FN": fn, "FP": fp, "TN": tn}, "packages": rows,
           "margin_top10": margin[:10], "margin_n": len(margin), "collateral": coll}
    (out / "oracle.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"stable": stable, **res["per_png"]}))
    for k, r in rows.items():
        print(k, r["sintez_2531"], len(r["sintez_flagged"]), len(r["P"]), "FN", r["FN"], "FP", r["FP"], r["unknown_names"])
    for m in margin[:10]:
        print("margin", m)
    for c in coll:
        if c["P"] or c["errors"]:
            print("fires", c["sha"], c["label"], c["path"], len(c["P"]), c["P"][:6], "err", len(c["errors"]))
    print("unique zips", len(coll), "firing", sum(1 for c in coll if c["P"]))


def stage_perturb(out: Path):
    z, _, _ = ORACLE["kpp-v002"]
    with zipfile.ZipFile(z) as zf:
        base = Image.open(io.BytesIO(zf.read("T_Kpp_1_Diffuse_1.1004.png")))
        base.load()
    d = out / "perturb"
    d.mkdir(exist_ok=True)
    arr = np.asarray(base.convert("RGB")).copy()
    one = arr.copy()
    one[7, 11, 0] = (int(one[7, 11, 0]) + 1) % 256
    c = tuple(int(v) for v in arr[0, 0])
    small = Image.new("RGB", (256, 256), c)
    small_one = np.asarray(small).copy()
    small_one[3, 5, 0] = (int(small_one[3, 5, 0]) + 1) % 256
    imgs = {"s1_orig_2048": base, "s2_2048_one_pixel": Image.fromarray(one), "s3_256_flat": small,
            "s4_512_flat": Image.new("RGB", (512, 512), c), "s5_rgba_2048_flat": Image.new("RGBA", (2048, 2048), c + (255,)),
            "s6_256_one_pixel": Image.fromarray(small_one)}
    for n, im in imgs.items():
        im.save(d / f"{n}.png")
    runs = []
    for _ in range(3):
        runs.append({n: p_fires(Image.open(d / f"{n}.png")) for n in imgs})
    sys.path.insert(0, str(ROOT / "src"))
    from twinqa.png import vpm_texture_findings
    from twinqa.profiles import load_profiles
    prof = load_profiles().profile("vpm")
    existing = {}
    for n in imgs:
        name = "T_X_1_Diffuse_1.1001.png"
        f, _ = vpm_texture_findings({name: (d / f"{n}.png").read_bytes()}, prof, None)
        existing[n] = sorted({(x.status, x.name) for x in f if x.name not in ("map set",)})
    res = {"stable_3of3": runs[0] == runs[1] == runs[2], "P": runs[0], "existing_v007": existing,
           "sha256": {n: sha(d / f"{n}.png") for n in imgs}}
    (out / "perturb.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=list), encoding="utf-8")
    print(json.dumps(res["P"]), res["stable_3of3"])
    for n, e in existing.items():
        print(n, e)


def wrap(zp: str, mode: str) -> int:
    spec = importlib.util.spec_from_file_location("validate_package", ROOT / "tools/qa/validate_package.py")
    vp = importlib.util.module_from_spec(spec)
    sys.modules["validate_package"] = vp
    spec.loader.exec_module(vp)
    if mode == "p":
        orig = vp.vpm_texture_findings

        def patched(pngs, profile, prefix):
            out, sets = orig(pngs, profile, prefix)
            hits = []
            for name, data in sorted(pngs.items()):
                try:
                    im = Image.open(io.BytesIO(data))
                    if p_fires(im):
                        hits.append(vp.finding("fail", "flat placeholder size",
                                               f"{name}: one colour at {im.size[0]}x{im.size[1]}",
                                               "one-colour map = 256x256 placeholder (2.5.3.1, 2.5.3.4)", [22, 31], name))
                except Exception:
                    pass
            if hits:
                out = [f for f in out if f.status != "pass"] + hits
            return out, sets
        vp.vpm_texture_findings = patched
    return vp.main([zp, "--profile", "vpm", "--json"])


def stage_card(out: Path):
    pins = preflight(out)
    d = out / "card"
    res = {}
    for k, z in CARD.items():
        assert sha(z) == pins["zips"][str(z)], k
        res[k] = {}
        for mode in ("base", "p"):
            reps = []
            for run in (1, 2, 3):
                wd = d / k / f"{mode}{run}"
                wd.mkdir(parents=True, exist_ok=True)
                cp = wd / z.name
                shutil.copyfile(z, cp)
                t = time.time()
                p = subprocess.run([sys.executable, __file__, "wrap", str(cp), mode], cwd=ROOT,
                                   capture_output=True, text=True, encoding="utf-8")
                rep = json.loads(p.stdout)
                st = {s["id"]: s["status"] for s in rep["stages"] if s["id"] in STAGES}
                f7 = sorted({f["name"] for s in rep["stages"] if s["id"] == "V007" for f in s.get("findings", [])
                             if f.get("status") == "fail"})
                reps.append({"failed": sum(v == "fail" for v in st.values()), "stages": st, "v007_fail": f7,
                             "wall_s": round(time.time() - t, 2)})
            res[k][mode] = {"median": statistics.median(r["failed"] for r in reps), "runs": reps,
                            "stable": all(r["stages"] == reps[0]["stages"] for r in reps)}
            print(k, mode, [r["failed"] for r in reps], reps[0]["v007_fail"], [r["wall_s"] for r in reps], flush=True)
    (out / "card.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    if sys.argv[1] == "wrap":
        return wrap(sys.argv[2], sys.argv[3])
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    stage = sys.argv[2]
    for name, fn in [("pins", stage_pins), ("scan", stage_scan), ("oracle", stage_oracle),
                     ("perturb", stage_perturb), ("card", stage_card)]:
        if stage in (name, "all"):
            t = time.time()
            fn(out)
            print(f"[{name}] {time.time() - t:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
