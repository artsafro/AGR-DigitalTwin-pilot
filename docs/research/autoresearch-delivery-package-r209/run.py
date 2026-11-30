"""#209 OBSERVE: official V001-V007 vs stored SINTEZ 1.6.1 verdicts on the same real ZIP bytes.

Usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r209/run.py NEW_OUT_DIR [--runs 3]
No SINTEZ / 3ds Max run; stored SINTEZ outputs are read only. Inputs are hash-pinned (preflight aborts on drift)
and copied alone into NEW_OUT_DIR/in/<fixture>/ so no sidecar beside the original is picked up.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EV = Path("G:/Мой диск/AGR-evidence")
STAGES = ["V001", "V002", "V003", "V004", "V005", "V006", "V007"]

# (fixture id, zip path, zip sha256, profile, oracle path, oracle sha256, oracle kind)
K = "1278-kpp1-package/sintez-v00{}/"
A = "559-tec26-oks-ac08-pilot-v0{}/"
RAW, SUM = "raw", "summary"
FIXTURES = [
    ("kpp-v001-npm", K.format(1) + "0000_Kpp_1.zip", "de8fd557b1c79e8745a42d664fa3ee8f3192be8c4096b73a31f569e197a02f66", "npm",
     K.format(1) + "agr_check.json", "d5cf7546fa68d1f8e328549873655f07d51d7d2d20ea86d94149af74bbbd5348", RAW),
    ("kpp-v001-vpm", K.format(1) + "SM_Kpp_1.zip", "1e7dde5aecab253054d720ae4778775117c7db2a5cab95874dff8eac90d385f1", "vpm",
     K.format(1) + "agr_check.json", "d5cf7546fa68d1f8e328549873655f07d51d7d2d20ea86d94149af74bbbd5348", RAW),
    ("kpp-v002-npm", K.format(2) + "0000_Kpp_1.zip", "c5e0a867a6ac1026e53d8fcedb1ad5a8c1548489130ecbe8191da1d6d8c41fcb", "npm",
     K.format(2) + "agr_check.json", "83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f", RAW),
    ("kpp-v002-vpm", K.format(2) + "SM_Kpp_1.zip", "3f4876addc766993fee18b8050518df4d7fb1241a9724bbe7986020c3193129b", "vpm",
     K.format(2) + "agr_check.json", "83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f", RAW),
    ("kpp-v003-npm", K.format(3) + "0000_Kpp_1.zip", "c5e0a867a6ac1026e53d8fcedb1ad5a8c1548489130ecbe8191da1d6d8c41fcb", "npm",
     K.format(3) + "agr_check.json", "16d849ab6d4fc3704effefe5b799aeaf2cec1f765cc53cd2b7a6e01f844435c6", RAW),
    ("kpp-v003-vpm", K.format(3) + "SM_Kpp_1.zip", "ce2465a70698e0b8ec01517f571e53451323b1fc3ca709fd07dd1ca90d0a8ea3", "vpm",
     K.format(3) + "agr_check.json", "16d849ab6d4fc3704effefe5b799aeaf2cec1f765cc53cd2b7a6e01f844435c6", RAW),
    ("kpp-v004-npm", K.format(4) + "0000_Kpp_1.zip", "800bb2af034255f9662837cf080c324fdc9f9dc3975751874386b5d3a4fca972", "npm",
     K.format(4) + "agr_check.json", "16d849ab6d4fc3704effefe5b799aeaf2cec1f765cc53cd2b7a6e01f844435c6", RAW),
    ("kpp-v004-vpm", K.format(4) + "SM_Kpp_1.zip", "6c6b03b4e12c942eda4bbae4d2a543efc6319f6af770da5a9854ac56e2a0947d", "vpm",
     K.format(4) + "agr_check.json", "16d849ab6d4fc3704effefe5b799aeaf2cec1f765cc53cd2b7a6e01f844435c6", RAW),
    ("ac08-v007-npm", A.format("07") + "0000_Nku_1.zip", "0d1fa6c036bb553459dd0e9baec8be4ace8bc61d5acea6aab585d713f2292d0f", "npm",
     A.format("07") + "sintez-summary.json", "58403e6cacc2bbc4c24c1d221028ba04c8ed1d0563848dccb0485c7b38918187", SUM),
    ("ac08-v007-vpm", A.format("07") + "SM_Nku_1.zip", "271ee11bf78200ef883814a4ac108ef289098d0f106da01e8d9fc57da888c295", "vpm",
     A.format("07") + "sintez-summary.json", "58403e6cacc2bbc4c24c1d221028ba04c8ed1d0563848dccb0485c7b38918187", SUM),
    ("ac08-v009-npm", A.format("09") + "0000_Nku_1.zip", "d61546cd6163bd653a75373d0b7110422ab6d1dc5718c23d799850fce6fe5cde", "npm",
     A.format("09") + "sintez-summary.json", "47d8a2023d18fbbf3abbb44cca9b7f1f9ef4992bbd77608aa9bdcac0e2b186df", SUM),
    ("ac08-v009-vpm", A.format("09") + "SM_Nku_1.zip", "d9d8178fd1ebbd06fe961f02d454c94fe013e6afc762e9b2565f0cbb9c5b0b14", "vpm",
     A.format("09") + "sintez-summary.json", "47d8a2023d18fbbf3abbb44cca9b7f1f9ef4992bbd77608aa9bdcac0e2b186df", SUM),
    ("ac08-v010-npm", A.format("10") + "0000_Nku_1.zip", "8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3", "npm",
     A.format("10") + "sintez-summary.json", "d7fcb7cad11529c49de70c7b60f6ae52cb87fb6d3a27931a82e771be5e00eb4d", SUM),
    ("ac08-v010-vpm", A.format("10") + "SM_Nku_1.zip", "2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb", "vpm",
     A.format("10") + "sintez-summary.json", "d7fcb7cad11529c49de70c7b60f6ae52cb87fb6d3a27931a82e771be5e00eb4d", SUM),
]

# Frozen before measuring (contract §Mapping). hp = VPM side, lp = NPM side. Unlisted auto reqs are out of V001-V007.
MAP = {
    "lp": {"2.1.1": "V001", "2.1.2": "V001", "2.1.6": "V001",
           "1.1.1": "V002", "1.2.1": "V002",
           "2.3.11": "V003", "2.3.6": "V003",
           "2.3.7": "V004", "2.3.14": "V004",
           "2.5.13": "V005",
           "2.5.1": "V006", "2.5.2": "V006", "2.5.3": "V006", "2.5.5": "V006", "2.5.6": "V006", "2.5.7": "V006",
           "2.5.9": "V006", "2.5.11": "V006", "2.5.12": "V006", "4.1.2": "V006"},
    "hp": {"2.1.1": "V001", "2.1.2": "V001", "2.2.1": "V001", "2.5.1.1": "V001",
           "1.1.1": "V002", "1.2.1": "V002",
           "2.3.17": "V003", "2.3.9": "V003",
           "2.3.11": "V004", "2.3.18": "V004",
           "2.5.1.2": "V007", "2.5.1.3": "V007", "2.5.1.4": "V007", "2.5.1.6": "V007", "2.5.1.8": "V007",
           "2.5.1.9": "V007", "2.5.3.1": "V007", "2.5.3.3": "V007", "2.5.3.4": "V007", "4.1.2": "V007"},
}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def oracle(path: Path, kind: str, side: str) -> dict:
    """req -> 'failed' | 'verified' | 'undefined' | 'not_failed' (summary files list failures only)."""
    d = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    if kind == RAW:
        for r in d[side]:
            if r.get("auto"):
                out[r["req_num"]] = r["state"]
    else:
        failed = {r["req"] for r in d["failed"][side]}
        for req in MAP[side]:
            out[req] = "failed" if req in failed else "not_failed"
        for req in failed:
            out[req] = "failed"
    return out


def ours(zip_path: Path, profile: str, out: Path) -> dict:
    cmd = ["uv", "run", "--offline", "--locked", "python", "tools/qa/validate_package.py", str(zip_path),
           "--scene", "--profile", profile, "--json"]
    t = time.perf_counter()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    wall = round(time.perf_counter() - t, 3)
    out.write_text(p.stdout, encoding="utf-8")
    d = json.loads(p.stdout)
    st = {s["id"]: s["status"] for s in d["stages"] if s["id"] in STAGES}
    fails = {s["id"]: sorted(f["name"] for f in s["findings"] if f["status"] == "fail")
             for s in d["stages"] if s["id"] in STAGES}
    return {"wall_s": wall, "exit": p.returncode, "stages": st, "fail_findings": fails,
            "failed_count": sum(v == "fail" for v in st.values()), "report_sha256": sha(out),
            "code_commit": d.get("code_commit")}


def main() -> int:
    out = Path(sys.argv[1])
    runs = int(sys.argv[sys.argv.index("--runs") + 1]) if "--runs" in sys.argv else 3
    out.mkdir(parents=True, exist_ok=False)
    pre = []
    for fid, z, zs, prof, o, os_, kind in FIXTURES:  # preflight: full manifest hash check before any run
        for p, s in ((EV / z, zs), (EV / o, os_)):
            got = sha(p)
            if got != s:
                pre.append(f"{p}: {got} != {s}")
    if pre:
        print("PREFLIGHT FAIL\n" + "\n".join(pre))
        return 2
    rec = {"round": 209, "runs": runs, "fixtures": {}}
    t0 = time.perf_counter()
    for fid, z, zs, prof, o, os_, kind in FIXTURES:
        side = "lp" if prof == "npm" else "hp"
        d = out / "in" / fid
        d.mkdir(parents=True)
        zc = d / Path(z).name
        shutil.copyfile(EV / z, zc)
        assert sha(zc) == zs
        orc = oracle(EV / o, kind, side)
        reps = [ours(zc, prof, out / f"{fid}.run{i + 1}.json") for i in range(runs)]
        rec["fixtures"][fid] = {"zip": z, "zip_sha256": zs, "profile": prof, "oracle": o, "oracle_sha256": os_,
                                "oracle_kind": kind, "side": side, "sintez": orc, "ours": reps}
        print(fid, [r["failed_count"] for r in reps], [r["wall_s"] for r in reps], flush=True)
    rec["series_wall_s"] = round(time.perf_counter() - t0, 3)
    (out / "raw.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", out / "raw.json", rec["series_wall_s"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
