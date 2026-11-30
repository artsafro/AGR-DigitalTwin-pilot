"""Round 205 harness (OBSERVE): official NPM V006 vs the unchanged byte rule on embedded atlas PNGs.

Usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r205/run.py OUT [--phase P]
Phases: official (3 CLI runs per fixture), readback (3 production readbacks + extraction parity + byte rule),
perturb (constructed controls), fix (tex_core lossless-first on W failing images). Default: all.
Fixtures are read-only and SHA-256 pinned; production code is imported, never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import time
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "adapters" / "max" / "agr_tools"))

EV = "G:/Мой диск/AGR-evidence"
FIXTURES = {
    "W": (f"{EV}/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip",
          "ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d"),
    "A1": (f"{EV}/559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip",
           "8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3"),
    "A2": (f"{EV}/1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip",
           "0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe"),
    "A3": ("C:/x/staropetrovskiy-maf-claude/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip",
           "5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f"),
}
W_TEX = Path(f"{EV}/1979-moskovsky-sosh1200/outputs/site-npm-v001/_tex")
SCOPE = [f"V00{i}" for i in range(1, 8)]
SIG = b"\x89PNG\r\n\x1a\n"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def preflight(out: Path) -> dict[str, Path]:
    pinned = {}
    for fid, (src, want) in FIXTURES.items():
        data = Path(src).read_bytes()
        got = sha(data)
        if got != want:
            raise SystemExit(f"HASH DRIFT {fid} {src} {got}")
        dst = out / "in" / fid / Path(src).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            dst.write_bytes(data)
        if sha(dst.read_bytes()) != want:
            raise SystemExit(f"HASH DRIFT copy {dst}")
        pinned[fid] = dst
    return pinned


def scoped_fails(report: dict) -> dict:
    st = {s["id"]: s["status"] for s in report["stages"]}
    return {k: st.get(k, "absent") for k in SCOPE}


def phase_official(out: Path, pinned: dict[str, Path]) -> None:
    for fid, z in pinned.items():
        for r in (1, 2, 3):
            dst = out / f"official_{fid}_r{r}.json"
            if dst.exists():
                continue
            t0 = time.time()
            p = subprocess.run(["uv", "run", "--offline", "--locked", "python", "tools/qa/validate_package.py",
                                str(z), "--scene", "--profile", "npm", "--json"], cwd=ROOT,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            wall = round(time.time() - t0, 3)
            (out / f"official_{fid}_r{r}.err").write_text(p.stderr, encoding="utf-8")
            try:
                rep = json.loads(p.stdout)
            except json.JSONDecodeError:
                (out / f"official_{fid}_r{r}.stdout").write_text(p.stdout, encoding="utf-8")
                print(f"{fid} r{r} rc={p.returncode} NOT JSON wall={wall}")
                continue
            rep["_r205"] = {"rc": p.returncode, "wall_s": wall}
            dst.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{fid} r{r} rc={p.returncode} wall={wall} {scoped_fails(rep)}", flush=True)


def embedded_pngs(data: bytes) -> list[bytes]:
    """Every complete PNG stream (signature .. IEND) inside the FBX bytes, chunk-walked with CRC checks."""
    found, i = [], 0
    while (i := data.find(SIG, i)) >= 0:
        j, ok = i + 8, False
        while j + 12 <= len(data):
            n, kind = struct.unpack(">I4s", data[j:j + 8])
            end = j + 12 + n
            if end > len(data) or zlib.crc32(data[j + 4:j + 8 + n]) != struct.unpack(">I", data[j + 8 + n:end])[0]:
                break
            j = end
            if kind == b"IEND":
                ok = True
                break
        if ok:
            found.append(data[i:j])
            i = j
        else:
            i += 8
    return found


def phase_readback(out: Path, pinned: dict[str, Path]) -> None:
    from twinqa.png import npm_texture_findings
    from twinqa.profiles import load_profiles
    from twinqa.scene import readback

    profile = load_profiles().profile("npm")
    res = {}
    for fid, z in pinned.items():
        with zipfile.ZipFile(z) as zf:
            members = {n: zf.read(n) for n in zf.namelist() if n.lower().endswith(".fbx")}
        for name, data in members.items():
            fbx = out / "fbx" / fid / name
            fbx.parent.mkdir(parents=True, exist_ok=True)
            if not fbx.exists():
                fbx.write_bytes(data)
            pngs = embedded_pngs(data)
            ext = sorted(sha(p) for p in pngs)
            runs = []
            for r in (1, 2, 3):
                t0 = time.time()
                rb = readback(fbx)
                imgs = [{k: i.get(k) for k in ("name", "size", "packed", "packed_bytes", "packed_sha256")}
                        for i in rb.get("images", [])]
                runs.append({"wall_s": round(time.time() - t0, 3), "readback_ok": rb.get("readback_ok"),
                             "images": imgs})
                print(f"{fid} {name} readback r{r} {runs[-1]['wall_s']} s, {len(imgs)} images", flush=True)
            rb_sha = [sorted(i["packed_sha256"] for i in run["images"] if i["packed"]) for run in runs]
            by_sha = {i["packed_sha256"]: i["name"] for i in runs[0]["images"] if i["packed"]}
            named = {}
            for p in pngs:
                named.setdefault(by_sha.get(sha(p), f"unmatched_{sha(p)[:12]}"), p)
            findings = [f.__dict__ if hasattr(f, "__dict__") else f for f in npm_texture_findings(named, profile)]
            findings = [{k: f.get(k) for k in ("status", "name", "observed")} if isinstance(f, dict) else str(f)
                        for f in findings]
            entry = {"fbx_sha256": sha(data), "extracted": len(pngs),
                     "extracted_bytes": sorted(len(p) for p in pngs),
                     "parity_readback": all(s == sorted(set(ext)) or s == ext for s in rb_sha),
                     "parity_detail": {"extracted_unique": len(set(ext)), "readback_packed": [len(s) for s in rb_sha],
                                       "readback_deterministic": all(s == rb_sha[0] for s in rb_sha)},
                     "byte_rule": findings,
                     "byte_rule_fail": [f for f in findings if isinstance(f, dict) and f["status"] == "fail"],
                     "runs": runs}
            if fid == "W":
                tex = {sha(p.read_bytes()): p.name for p in W_TEX.glob("*.png")}
                entry["parity_tex_dir"] = {"tex_files": len(tex), "extracted_in_tex": sum(s in tex for s in set(ext)),
                                           "tex_in_extracted": sum(s in set(ext) for s in tex)}
            res[f"{fid}/{name}"] = entry
            print(f"{fid} {name}: extracted {len(pngs)}, parity {entry['parity_readback']}, "
                  f"byte-rule fails {len(entry['byte_rule_fail'])}", flush=True)
    (out / "readback.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


def _png(w: int, h: int, channels: int, pad: int = 0, seed: int = 0) -> bytes:
    import numpy as np
    rng = np.random.default_rng(seed)
    px = rng.integers(0, 256, (h, w, channels), dtype=np.uint8)
    raw = b"".join(b"\x00" + px[y].tobytes() for y in range(h))
    ctype = {3: 2, 4: 6}[channels]

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    head = SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ctype, 0, 0, 0))
    body = chunk(b"IDAT", zlib.compress(raw, 1))
    tail = chunk(b"IEND", b"")
    if pad:
        n = pad - len(head) - len(body) - len(tail) - 12
        assert n >= 0, n
        body += chunk(b"prVt", b"\x00" * n)
    return head + body + tail


def phase_perturb(out: Path) -> None:
    from twinqa.png import npm_texture_findings
    from twinqa.profiles import load_profiles
    profile = load_profiles().profile("npm")
    lim = profile["textures"]["max_file_bytes"]
    cases = {"P1_at_limit": _png(512, 512, 3, pad=lim), "P2_over_limit": _png(512, 512, 3, pad=lim + 1),
             "P4_rgba": _png(512, 512, 4, seed=1)}
    res = {"max_file_bytes": lim}
    for k, b in cases.items():
        fs = npm_texture_findings({k + ".png": b}, profile)
        res[k] = {"bytes": len(b), "findings": [(f.status, f.name) if hasattr(f, "status") else
                                                (f["status"], f["name"]) for f in fs]}
        print(k, res[k], flush=True)
    rbp = out / "readback.json"
    if rbp.exists():
        rb = json.loads(rbp.read_text(encoding="utf-8"))
        res["P3_accepted_fail_counts"] = {k: len(v["byte_rule_fail"]) for k, v in rb.items() if not k.startswith("W/")}
    (out / "perturb.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


def phase_fix(out: Path, run: int = 1) -> None:
    import numpy as np
    import tex_core
    from PIL import Image
    import io
    rb = json.loads((out / "readback.json").read_text(encoding="utf-8"))
    w = next(v for k, v in rb.items() if k.startswith("W/"))
    data = (out / "fbx" / "W" / next(k for k in rb if k.startswith("W/")).split("/", 1)[1]).read_bytes()
    pngs = {sha(p): p for p in embedded_pngs(data)}
    names = {i["packed_sha256"]: i["name"] for i in w["runs"][0]["images"] if i["packed"]}
    fails = {f["observed"].split(":")[0] for f in w["byte_rule_fail"] if f["name"] == "atlas file size"}
    from twinqa.png import npm_texture_findings
    from twinqa.profiles import load_profiles
    profile = load_profiles().profile("npm")
    opts = tex_core.format_options({})
    res = {"opts": opts, "images": {}}
    for s, p in sorted(pngs.items(), key=lambda kv: names.get(kv[0], "")):
        name = names.get(s, s[:12])
        if name not in fails:
            continue
        t0 = time.time()
        row = tex_core.fix_one(name + ".png", p, opts)
        png = row.pop("png", None)
        rec = {k: v for k, v in row.items() if k not in ("tried",)}
        rec["tried"] = row.get("tried")
        rec["wall_s"] = round(time.time() - t0, 1)
        src = np.asarray(Image.open(io.BytesIO(p)).convert("RGB"), dtype=np.int16)
        if png is not None:
            dst = np.asarray(Image.open(io.BytesIO(png)).convert("RGB"), dtype=np.int16)
            rec.update(out_bytes=len(png), out_sha256=sha(png),
                       changed_pixel_fraction=float((np.abs(src - dst).max(axis=2) > 0).mean()),
                       pixel_identical=bool((src == dst).all()),
                       out_color_type=png[25], out_byte_rule=[(f.status, f.name) for f in
                                                              npm_texture_findings({name + ".png": png}, profile)])
        # independent lossless reference: Pillow optimize (same pixels by construction)
        buf = io.BytesIO()
        Image.open(io.BytesIO(p)).save(buf, "PNG", optimize=True)
        rec["pillow_optimize_bytes"] = buf.tell()
        rec["distinct_colours"] = int(len(np.unique(src.reshape(-1, 3), axis=0)))
        res["images"][name] = rec
        print(name, {k: rec.get(k) for k in ("bytes_in", "lossless_bytes", "encoding", "rmse", "out_bytes",
                                            "changed_pixel_fraction", "pillow_optimize_bytes", "reason",
                                            "wall_s")}, flush=True)
    (out / f"fix_r{run}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--phase", default="all", choices=["all", "official", "readback", "perturb", "fix"])
    ap.add_argument("--run", type=int, default=1, help="fix phase repeat index -> fix_r<run>.json")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    pinned = preflight(a.out)
    for ph in (["official", "readback", "perturb", "fix"] if a.phase == "all" else [a.phase]):
        {"official": lambda: phase_official(a.out, pinned), "readback": lambda: phase_readback(a.out, pinned),
         "perturb": lambda: phase_perturb(a.out), "fix": lambda: phase_fix(a.out, a.run)}[ph]()


if __name__ == "__main__":
    main()
