"""Round 219: print the per-mesh V004 split table from run.py's result.json.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r219/summarize.py OUT/result.json
"""
import json
import sys

r = json.load(open(sys.argv[1], encoding="utf-8"))
print(r["head"], r["wall_s"], "not_measured", r["not_measured"])
for rel, rec in r["inputs"].items():
    print("##", rel, "failed", rec.get("failed"), "stable", rec.get("stable"), "split_stable", rec.get("split_stable"))
    if "split" not in rec:
        continue
    print("  exits", [s["exit"] for s in rec["split"]], rec["topo_breakdown"], "inject_exit", rec["inject"]["exit"])
    inj = {(x.get("member"), x.get("mesh")): x for x in (rec["inject"]["rows"] or [])}
    for x in rec["split"][0]["rows"] or []:
        if x.get("not_measured"):
            print("  NM", x)
            continue
        if x["total"] == 0 and not x["fails"]:
            continue
        i = inj.get((x["member"], x["mesh"]), {})
        print("  ", x["mesh"], "poly", x["polygons"], "comp", x["components"], "total", x["total"],
              "official", x["official_total"], "parity", x["parity"], "intra", x["intra"], "inter", x["inter"],
              "share", x["inter_share"], "best_local", x["best_local"], "rest", x["rest_if_inter_removed"],
              "fails", x["fails"], "per_piece_pass", x["per_piece_can_pass"],
              "inject(inter,intra)", (i.get("inject") or {}).get("inter_self_intersections"),
              (i.get("inject") or {}).get("intra_self_intersections"))
