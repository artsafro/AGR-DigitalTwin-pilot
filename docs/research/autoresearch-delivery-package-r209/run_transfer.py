"""#209 transfer series T (frozen before running): Staropetrovskiy VPM pkg_customer + v001..v007 with stored raw SINTEZ.

Archive-only official run (no --scene: 679 s/run with scene, #201), so V003/V004/V005 are not measured here.
Usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r209/run_transfer.py NEW_OUT_DIR
ZIPs are read in place (no build.json sidecar exists there); full-manifest hash preflight first.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run import MAP, ROOT, STAGES, sha  # noqa: E402

BASE = Path("C:/x/staropetrovskiy-maf-claude/site5/sintez_vpm")
ZIP = "SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip"
PINS = {
    "customer": ("ed7ac5b9556a4da7baaacf85e13b1bb396e9981da9fdb066eea0af9d727fde98", "9d17be0b3f7f03cfa8a1d52dcdb7387d20161d2d8c08997ec876b4743bf3da2b"),
    "v001": ("9122bcdd6ad4d459a01a74ce8a4f9f61ec99ed60a6bf80d03fbcc1ac39d827f6", "e364fd74d401dcd3e5c787924cf5be161b36d0bc98e28db507d6057b2c4f94b5"),
    "v002": ("ba292463cf7d2f7571dc2c94405dfd7b9fb47fad03ba433f5132ac0e5e5c61db", "3df6c089ed24892483772acb96876ef369a7cb2c3b72bb69357517d55366eca7"),
    "v003": ("8067cb50e19b930b67bf11165668fe739809a4029677ae5e3c0be0fb24f83329", "bd9b8190b25c6e15a86b3d2571cf29cd701195f0df599da3e0a5c5d38e85cc93"),
    "v004": ("a05e10fb59b83364de4ef64557e3f9060f2dfcb2e1d93a1032ed1c7eb087b783", "33a3dc3a2a76ee3e7014a548f4117fe290ddaf541b0325e5ef7b4b888fc10ad3"),
    "v005": ("ad2c4cf72b9a41c72275ceaf3c7ae38bbf50cd1ae576de126463fed2e6bd486d", "a1a4423b5108db09e2acf7a9d94fe9a009ac0bf580edf83ae8dda42cddde1df4"),
    "v006": ("8a24b78038ac53012b62ec709608084b94581e46990e1a06d950772258ddea9b", "71648715bfd7a01495207d7c7bcfb90ba83300badbd116669bcc137199162fdf"),
    "v007": ("32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0", "10a08a06b52015b3731e16cc461590f0ed8604e66a71e944e8af9b3f401d14ce"),
}
NOT_MEASURED = {"V003", "V004", "V005"}  # scene stages, archive-only run


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=False)
    bad = [f"{v}: {p}" for v, (zs, rs) in PINS.items()
           for p, s in ((BASE / f"pkg_{v}" / ZIP, zs), (BASE / f"result_{v}.json", rs)) if sha(p) != s]
    if bad:
        print("PREFLIGHT FAIL", bad)
        return 2
    rec, tot = {}, {"agree_fail": 0, "miss": 0, "ours_only": 0, "agree_ok": 0, "not_measured": 0}
    for v in PINS:
        orc = {r["req_num"]: r["state"] for r in json.loads((BASE / f"result_{v}.json").read_text(encoding="utf-8"))["hp"]
               if r.get("auto")}
        reps = []
        for i in range(3):
            cmd = ["uv", "run", "--offline", "--locked", "python", "tools/qa/validate_package.py",
                   str(BASE / f"pkg_{v}" / ZIP), "--profile", "vpm", "--json"]
            t = time.perf_counter()
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            (out / f"{v}.run{i + 1}.json").write_text(p.stdout, encoding="utf-8")
            d = json.loads(p.stdout)
            reps.append({"wall_s": round(time.perf_counter() - t, 3),
                         "stages": {s["id"]: s["status"] for s in d["stages"] if s["id"] in STAGES},
                         "fail_findings": {s["id"]: sorted(f["name"] for f in s["findings"] if f["status"] == "fail")
                                           for s in d["stages"] if s["id"] in STAGES}})
        st = reps[0]["stages"]
        cells = {}
        for s in STAGES:
            failed = sorted(r for r, x in MAP["hp"].items() if x == s and orc.get(r) == "failed")
            known = [orc.get(r) for r, x in MAP["hp"].items() if x == s and orc.get(r) in ("failed", "verified")]
            ours = st.get(s, "absent")
            if s in NOT_MEASURED:
                c = "not_measured"
            elif failed:
                c = "agree_fail" if ours == "fail" else "miss"
            elif ours == "fail":
                c = "ours_only"
            else:
                c = "agree_ok" if known else "not_measured"
            tot[c] += 1
            cells[s] = {"class": c, "ours": ours, "sintez_failed": failed}
        rec[v] = {"stable_3of3": all(r["stages"] == st for r in reps), "wall_s": [r["wall_s"] for r in reps],
                  "failed_count_archive_only": [sum(x == "fail" for x in r["stages"].values()) for r in reps],
                  "cells": cells, "ours_fail_findings": reps[0]["fail_findings"],
                  "sintez_failed_all": sorted(r for r, x in orc.items() if x == "failed")}
        print(v, rec[v]["failed_count_archive_only"], rec[v]["wall_s"],
              {s: (c["class"], c["ours"], c["sintez_failed"]) for s, c in cells.items() if c["class"] in ("miss", "ours_only", "agree_fail")},
              flush=True)
    (out / "transfer.json").write_text(json.dumps({"totals": tot, "packages": rec}, ensure_ascii=False, indent=1),
                                       encoding="utf-8")
    print(json.dumps(tot))
    return 0


if __name__ == "__main__":
    sys.exit(main())
