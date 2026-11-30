"""#209 analysis: confusion per (fixture, stage) from run.py raw.json. Usage: analyze.py RAW.json OUT.json"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run import MAP, STAGES  # noqa: E402


def main() -> int:
    raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    res = {"cells": {}, "fixtures": {}, "totals": {}, "unmapped_sintez_failed": {}, "binding": {}}
    tot = {"agree_fail": 0, "miss": 0, "ours_only": 0, "agree_ok": 0, "not_measured": 0}
    for fid, f in raw["fixtures"].items():
        side, orc, reps = f["side"], f["sintez"], f["ours"]
        stable = all(r["stages"] == reps[0]["stages"] for r in reps)
        st = reps[0]["stages"]
        cells = {}
        for s in STAGES:
            reqs = {r: orc.get(r) for r, v in MAP[side].items() if v == s}
            failed = sorted(r for r, x in reqs.items() if x == "failed")
            known = [x for x in reqs.values() if x in ("failed", "verified", "not_failed")]
            ours = st.get(s, "absent")
            if failed:
                c = "agree_fail" if ours == "fail" else "miss"
            elif ours == "fail":
                c = "ours_only"
            elif not known:
                c = "not_measured"
            else:
                c = "agree_ok"
            tot[c] += 1
            cells[s] = {"class": c, "ours": ours, "sintez_failed": failed,
                        "ours_fail_findings": reps[0]["fail_findings"].get(s, [])}
        res["cells"][fid] = cells
        res["fixtures"][fid] = {"failed_count_runs": [r["failed_count"] for r in reps],
                                "failed_count_median": statistics.median(r["failed_count"] for r in reps),
                                "stable_3of3": stable, "wall_s": [r["wall_s"] for r in reps],
                                "sintez_failed_total": sorted(r for r, x in orc.items() if x == "failed"),
                                "code_commit": reps[0]["code_commit"]}
        res["unmapped_sintez_failed"][fid] = sorted(r for r, x in orc.items() if x == "failed" and r not in MAP[side])
    by_zip: dict[tuple, list] = {}
    for fid, f in raw["fixtures"].items():
        by_zip.setdefault((f["zip_sha256"], f["side"]), []).append(fid)
    for (z, side), fids in by_zip.items():
        if len(fids) > 1:
            same = all(raw["fixtures"][x]["sintez"] == raw["fixtures"][fids[0]]["sintez"] for x in fids)
            res["binding"]["same_zip:" + "+".join(fids)] = "oracle identical" if same else "oracle DIFFERS"
    by_orc: dict[tuple, list] = {}
    for fid, f in raw["fixtures"].items():
        by_orc.setdefault((f["oracle_sha256"], f["side"]), []).append(fid)
    for (o, side), fids in by_orc.items():
        zips = {raw["fixtures"][x]["zip_sha256"] for x in fids}
        if len(fids) > 1 and len(zips) > 1:
            res["binding"]["binding_suspect:" + "+".join(fids)] = "different ZIP bytes, byte-identical oracle"
    res["totals"] = tot
    Path(sys.argv[2]).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(tot))
    for fid, cells in res["cells"].items():
        fx = res["fixtures"][fid]
        print(fid, fx["failed_count_median"], "stable" if fx["stable_3of3"] else "UNSTABLE",
              " ".join(f"{s}:{c['class'][:6]}({c['ours'][:4]}|{','.join(c['sintez_failed'])})" for s, c in cells.items()
                       if c["class"] not in ("agree_ok", "not_measured")),
              "| unmapped:", ",".join(res["unmapped_sintez_failed"][fid]))
    print(json.dumps(res["binding"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
