"""Round 199 receipt: fold the three split runs per archive, check count identity, print the table.

usage: python docs/research/autoresearch-delivery-package/receipt_r199.py C:/x/ar199 OUT.json
"""
import hashlib
import json
import statistics
import sys
from pathlib import Path

TAGS = ("kpp1npm", "kpp1vpm", "elv", "ac08npm", "ac08vpm")
SCRIPTS = ("clearance_split.py", "series_r199.sh", "receipt_r199.py", "test_clearance_split.py")
OFFICIAL_BELOW = {"0000_Kpp_1_Ground.fbx": 406, "SM_Elevatornaya_1.fbx": 46}  # round-197 --scene JSON


def counts(member):
    keep = {k: member.get(k) for k in ("official_status", "parity", "distribution", "bands", "below_lt_1mm",
                                       "below_by_object_pair", "left_after_best_per_piece",
                                       "left_after_best_per_mesh", "pieces", "not_measured", "skipped")}
    for w in ("W1_same_mesh", "W2_own_mesh"):
        if w in member:
            keep[w] = {k: v for k, v in member[w].items()}
    return keep


def main(src: Path, out: Path) -> int:
    here = Path(__file__).parent
    receipt = {"scripts_sha256": {s: hashlib.sha256((here / s).read_bytes()).hexdigest() for s in SCRIPTS},
               "archives": {}, "stops": []}
    for tag in TAGS:
        runs = [json.loads((src / f"split_{tag}_r{r}.json").read_text(encoding="utf-8")) for r in (1, 2, 3)]
        shas = {r["zip_sha256"] for r in runs}
        per = [[counts(m) for m in r["members"]] for r in runs]
        identical = per[0] == per[1] == per[2]
        if len(shas) != 1 or not identical:
            receipt["stops"].append(f"{tag}: sha or count drift")
        walls = [r["wall_s"] for r in runs]
        members = {}
        for m, c in zip(runs[0]["members"], per[0]):
            want = OFFICIAL_BELOW.get(m["member"].split("/")[-1], 0)
            got = (c.get("distribution") or {}).get("below_band")
            if c.get("parity") is False or (got is not None and got != want):
                receipt["stops"].append(f"{tag} {m['member']}: parity {c.get('parity')} below {got} vs r197 {want}")
            c["r197_official_below"] = want
            members[m["member"]] = c
        receipt["archives"][tag] = {"zip_sha256": shas.pop(), "identical_3_runs": identical,
                                    "wall_s": walls, "wall_median_s": statistics.median(walls),
                                    "wall_spread_s": round(max(walls) - min(walls), 3), "members": members}
    out.write_text(json.dumps(receipt, indent=1, ensure_ascii=False), encoding="utf-8")
    for tag, a in receipt["archives"].items():
        for name, m in a["members"].items():
            print(tag, name, m.get("official_status"), m.get("parity"), (m.get("bands") or {}).get("below"),
                  "W1", (m.get("W1_same_mesh") or {}).get("delta_below"),
                  "W2", (m.get("W2_own_mesh") or {}).get("delta_below"), m.get("not_measured") or m.get("skipped") or "")
        print(tag, "identical", a["identical_3_runs"], "wall median", a["wall_median_s"], "spread", a["wall_spread_s"])
    print("stops:", receipt["stops"])
    return 1 if receipt["stops"] else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
