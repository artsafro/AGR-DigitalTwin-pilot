"""#209 receipt builder. Usage: receipt.py MAIN_DIR TRANSFER_DIR PREDICATE_DIR OUT.json"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def sh(f) -> str:
    return hashlib.sha256(Path(f).read_bytes()).hexdigest()


def main() -> int:
    m, tdir, pdir, out = (Path(x) for x in sys.argv[1:5])
    a = json.loads((m / "analysis.json").read_text(encoding="utf-8"))
    raw = json.loads((m / "raw.json").read_text(encoding="utf-8"))
    t = json.loads((tdir / "transfer.json").read_text(encoding="utf-8"))
    p = json.loads((pdir / "p1.json").read_text(encoding="utf-8"))
    s = json.loads((pdir / "star1.json").read_text(encoding="utf-8"))
    bad = lambda c: {k: v for k, v in c.items() if v["class"] in ("miss", "agree_fail", "ours_only")}  # noqa: E731
    rec = {
        "round": 209, "card": "t_9a63252c",
        "validator_code_commit": raw["fixtures"]["kpp-v001-npm"]["ours"][0]["code_commit"],
        "scripts_sha256": {n: sh(HERE / n) for n in ["run.py", "analyze.py", "run_transfer.py", "predicate.py"]},
        "raw_sha256": {"raw.json": sh(m / "raw.json"), "analysis.json": sh(m / "analysis.json"),
                       "transfer.json": sh(tdir / "transfer.json"),
                       "predicate_p1-3": sorted({sh(pdir / f"p{i}.json") for i in (1, 2, 3)}),
                       "predicate_star1-3": sorted({sh(pdir / f"star{i}.json") for i in (1, 2, 3)})},
        "main": {"totals": a["totals"], "series_wall_s": raw["series_wall_s"], "binding": a["binding"],
                 "fixtures": {k: {"zip_sha256": raw["fixtures"][k]["zip_sha256"], "failed_count_runs": v["failed_count_runs"],
                                  "median": v["failed_count_median"], "stable_3of3": v["stable_3of3"],
                                  "cells": bad(a["cells"][k]), "unmapped_sintez_failed": a["unmapped_sintez_failed"][k]}
                              for k, v in a["fixtures"].items()}},
        "transfer": {"totals": t["totals"],
                     "packages": {k: {"stable_3of3": v["stable_3of3"], "failed_count_archive_only": v["failed_count_archive_only"],
                                      "cells": bad(v["cells"]), "sintez_failed_all": v["sintez_failed_all"]}
                                  for k, v in t["packages"].items()}},
        "predicate": {"small": {k.replace("\\", "/").split("/")[-2] + "/" + Path(k).name: {
                                    "sha256": v["sha256"], "png": v["png"], "would_fail": [x["member"] for x in v["would_fail"]]}
                                for k, v in p.items()},
                      "star": {k.replace("\\", "/").split("/")[-2]: {"sha256": v["sha256"], "png": v["png"],
                                                                     "would_fail": len(v["would_fail"])} for k, v in s.items()}},
        "hypothesis": {"H209": "refuted: 5 misses vs predicted 0 (4 = SINTEZ 2.1.1 signature [D163] + 2.2.1 fno_code caught by our V011; 1 = V007 one-colour 2048 Diffuse, genuine)",
                       "T": "confirmed: 8/8 V001 misses are 2.1.1 only, 0 V007 misses, 3/3 stable",
                       "P": "confirmed on available oracle (fires 4/4 Diffuse on KPP1 v001/v002, 0 on v003/v004 and 13 other VPM packages); adoption inconclusive (stricter V007 check needs issue + regulation citation)"},
    }
    out.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(sh(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
