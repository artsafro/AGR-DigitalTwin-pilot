"""Round 223 (OBSERVE): Light FBX zero-OuterAngle spot importer refusal vs official `--scene` coverage.

Usage (repo root): uv run --offline --locked python docs/research/autoresearch-delivery-package-r223/run.py OUT_DIR
Child mode (used internally): run.py --child cand|null <validator args>
Contract: docs/research/autoresearch-delivery-package-r223.md (frozen before the first validator run).
"""
import hashlib
import json
import re
import shutil
import statistics
import struct
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GUARD = HERE / "readback_guard.py"
SCOPE = [f"V00{i}" for i in range(1, 8)]
E = (Path("G:/Мой диск/AGR-evidence/1104-elv-delivered/SM_Elevatornaya_1.zip"),
     "23aac6a5f42579e8d30ce64dcaab275f2cfabf16b51aa5141d7f6a75113b2dc9")
K = (Path("G:/Мой диск/AGR-assets/KPP1/delivered-customer-2026-11-14/SM_77_05_0009005_117_Ground.zip"),
     "a7dc3745ac587f9669e14d7020182495058eb648434006ad6269ea66b792f778")
BUDGET_S = 3600.0


def sha(path_or_bytes):
    h = hashlib.sha256()
    if isinstance(path_or_bytes, bytes):
        h.update(path_or_bytes)
    else:
        with open(path_or_bytes, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def child(mode, argv):
    sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools" / "qa")]
    import twinqa.scene as scene
    if mode == "cand":
        scene.READBACK = GUARD
    import validate_package
    return validate_package.main(argv)


def light_member(names):
    return next(n for n in names if n.lower().endswith("_light.fbx"))


def zero_first_outer(data: bytes) -> tuple[bytes, int]:
    """Binary FBX P record: S'OuterAngle' S'Number' S'' S'A..' D<8>; set the first one's double to 0.0."""
    key = b"S" + struct.pack("<I", 10) + b"OuterAngle"
    at = data.index(key) + len(key)
    for _ in range(3):  # three more string props
        assert data[at:at + 1] == b"S", data[at:at + 8]
        n = struct.unpack_from("<I", data, at + 1)[0]
        at += 5 + n
    assert data[at:at + 1] == b"D", data[at:at + 8]
    old = struct.unpack_from("<d", data, at + 1)[0]
    assert old != 0.0
    return data[:at + 1] + struct.pack("<d", 0.0) + data[at + 9:], at + 1


def build_j(k_zip: Path, out: Path) -> dict:
    with zipfile.ZipFile(k_zip) as src, zipfile.ZipFile(out, "w") as dst:
        light = light_member(src.namelist())
        changed, survivors = None, {}
        for info in src.infolist():
            data = src.read(info)
            if info.filename == light:
                new, offset = zero_first_outer(data)
                changed = {"member": light, "offset": offset, "before": sha(data), "after": sha(new)}
                data = new
            else:
                survivors[info.filename] = sha(data)
            dst.writestr(info, data, compress_type=info.compress_type)
    with zipfile.ZipFile(out) as chk:
        diff = [n for n, h in survivors.items() if sha(chk.read(n)) != h]
    assert not diff, diff
    return {"zip": str(out), "sha256": sha(out), "changed": changed, "survivors_identical": len(survivors)}


TMP = re.compile(r"[A-Za-z]:[\\/][^\s'\"]*?(tmp|Temp)[^\s'\"]*", re.I)


def score(report: dict, light: str) -> dict:
    stages = {s["id"]: s for s in report["stages"]}
    items = sorted((s["id"], f["name"], f["status"], str(f.get("evidence")), TMP.sub("<tmp>", str(f.get("observed"))))
                   for s in report["stages"] for f in s["findings"])
    m2 = sum(1 for sid in SCOPE if sid in stages for f in stages[sid]["findings"]
             if f["status"] == "not_run" and light in str(f.get("evidence")))
    light_items = [i for i in items if light in i[3]]
    return {"M1": sum(stages[s]["status"] == "fail" for s in SCOPE if s in stages), "M2": m2,
            "statuses": {s: stages[s]["status"] for s in SCOPE if s in stages}, "passed": report.get("passed"),
            "finding_hash": sha(json.dumps(items, ensure_ascii=False).encode()),
            "nonlight_hash": sha(json.dumps([i for i in items if light not in i[3]], ensure_ascii=False).encode()),
            "light_findings": light_items, "notes": [TMP.sub("<tmp>", n) for n in report.get("notes", [])],
            "failing": sorted({(i[0], i[1]) for i in items if i[2] == "fail" and i[0] in SCOPE})}


def validate(mode, target: Path, log: Path) -> tuple[dict, float, int]:
    args = [str(target), "--scene", "--profile", "vpm", "--json"]
    cmd = (["uv", "run", "--offline", "--locked", "agr", "validate", *args] if mode == "official" else
           ["uv", "run", "--offline", "--locked", "python", str(Path(__file__).resolve()), "--child", mode, *args])
    t = time.perf_counter()
    with open(log.with_suffix(".out"), "wb") as so, open(log.with_suffix(".err"), "wb") as se:
        code = subprocess.run(cmd, cwd=ROOT, stdout=so, stderr=se, timeout=1800).returncode
    secs = time.perf_counter() - t
    return json.loads(log.with_suffix(".out").read_text(encoding="utf-8")), secs, code


def light_readback(zip_path: Path, mode: str, out: Path) -> dict:
    sys.path[:0] = [str(ROOT / "src")]
    import twinqa.scene as scene
    with zipfile.ZipFile(zip_path) as zf:
        name = light_member(zf.namelist())
        fbx = out / f"{mode}-{name}"
        fbx.write_bytes(zf.read(name))
    scene.READBACK = GUARD if mode == "cand" else ROOT / "tools" / "blender" / "fbx_readback.py"
    try:
        rb = scene.readback(fbx)
    except (OSError, RuntimeError) as exc:
        return {"readback_ok": False, "error": str(exc).splitlines()[-1][:200] if str(exc) else repr(exc)}
    return {"readback_ok": rb.get("readback_ok"), "objects": len(rb.get("other_objects", [])),
            "substituted": (rb.get("light_guard") or {}).get("substituted"), "error": rb.get("error")}


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=False)
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    pre = {}
    for tag, (p, want) in {"E": E, "K": K}.items():
        got = sha(p)
        if got != want:
            raise SystemExit(f"preflight: {p} sha256 {got} != {want}")
        pre[tag] = {"zip": str(p), "sha256": got}
    j = build_j(K[0], out / K[0].name)
    pre["J"] = j
    with zipfile.ZipFile(E[0]) as zf:
        e_light = light_member(zf.namelist())
        pre["E"]["light_sha256"] = sha(zf.read(e_light))
    with zipfile.ZipFile(K[0]) as zf:
        k_light = light_member(zf.namelist())
        pre["K"]["light_sha256"] = sha(zf.read(k_light))
    fixtures = {"E": (E[0], e_light), "K": (K[0], k_light), "J": (Path(j["zip"]), k_light)}
    plan = [("E0", "E", "official"), ("K0", "K", "official"), ("E1", "E", "cand"), ("K1", "K", "cand"),
            ("J0", "J", "official"), ("J1", "J", "cand")]
    res = {"head": head, "preflight": pre, "arms": {}, "light_readback": {}, "status": "running"}
    rec_path = out / "result.json"
    spent = 0.0
    for tag, (zp, _l) in fixtures.items():
        for mode in ("official", "cand"):
            res["light_readback"][f"{tag}-{mode}"] = light_readback(zp, mode, out)
    for rnd in range(3):
        for arm, fx, mode in plan:
            zp, light = fixtures[fx]
            rep, secs, code = validate(mode, zp, out / f"{arm}-r{rnd + 1}")
            spent += secs
            row = score(rep, light) | {"sec": round(secs, 3), "exit": code}
            res["arms"].setdefault(arm, []).append(row)
            print(arm, rnd + 1, row["M1"], row["M2"], row["statuses"], round(secs, 1), flush=True)
            if rnd == 0 and arm == "K0":
                proj = spent / 2 * 19
                res["projection_s"] = round(proj, 1)
                if proj > BUDGET_S:
                    res["status"] = "fallback_scope_needed"
                    rec_path.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
                    raise SystemExit(f"projection {proj:.0f} s > {BUDGET_S} s: rerun with the frozen member scope")
            rec_path.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    rep, secs, code = validate("null", E[0], out / "N-r1")
    spent += secs
    res["arms"]["N"] = [score(rep, e_light) | {"sec": round(secs, 3), "exit": code}]
    summ = {}
    for arm, rows in res["arms"].items():
        summ[arm] = {"M1": [r["M1"] for r in rows], "M1_median": statistics.median(r["M1"] for r in rows),
                     "M2": [r["M2"] for r in rows], "M2_median": statistics.median(r["M2"] for r in rows),
                     "hash_stable": len({r["finding_hash"] for r in rows}) == 1,
                     "nonlight_hash_stable": len({r["nonlight_hash"] for r in rows}) == 1,
                     "passed": [r["passed"] for r in rows], "sec": [r["sec"] for r in rows]}
    a = res["arms"]
    summ["paired_E1_minus_E0_M2"] = [x["M2"] - y["M2"] for x, y in zip(a["E1"], a["E0"])]
    summ["paired_E1_minus_E0_M1"] = [x["M1"] - y["M1"] for x, y in zip(a["E1"], a["E0"])]
    summ["K1_eq_K0_hash"] = [x["finding_hash"] == y["finding_hash"] for x, y in zip(a["K1"], a["K0"])]
    summ["J1_nonlight_eq_K1"] = [x["nonlight_hash"] == y["nonlight_hash"] for x, y in zip(a["J1"], a["K1"])]
    summ["N_eq_E0_hash"] = a["N"][0]["finding_hash"] == a["E0"][0]["finding_hash"]
    res.update(summary=summ, wall_validator_s=round(spent, 3), status="complete")
    rec_path.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        raise SystemExit(child(sys.argv[2], sys.argv[3:]))
    main(sys.argv[1])
