"""Render the #2172 before/after table (markdown) from run.py's result.json. usage: table.py RESULT.json"""
import json
import sys
from pathlib import Path

res = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(f"before `{res['heads']['before'][:8]}` -> after `{res['heads']['after'][:8]}`, {res['runs']} runs per side, "
      f"wall {res['wall_s']} s, inputs unchanged: {res['inputs_unchanged']}\n")
print("| Package | failed V001-V007 before -> after | V004 stage | V004 topology | max gated (dup + intra) after "
      "| inter-piece pairs after (report) | stable |")
print("|---|---|---|---|---|---|---|")
remaining = []
for rel, rec in res["inputs"].items():
    b, a = rec["before"][0], rec["after"][0]
    gated = a["v004_data"].get("gated_count", {})
    inter = a["v004_data"].get("inter_piece_self_intersections", {})
    remaining += [f"{rel}: {m} = {c}" for m, c in gated.items() if c > 0]
    worst = max(gated.items(), key=lambda kv: kv[1]) if gated else ("-", 0)
    inter_txt = ", ".join(f"{m} {c}" for m, c in inter.items()) or "0"
    print(f"| {rel} | {[r['failed'] for r in rec['before']]} -> {[r['failed'] for r in rec['after']]} "
          f"| {b['states'].get('V004')} -> {a['states'].get('V004')} | {b['v004_topology']} -> {a['v004_topology']} "
          f"| {worst[1]} ({worst[0]}) | {inter_txt} | {rec['before_stable'] and rec['after_stable']} |")
print("\nMeshes with a non-zero gated count after (duplicates + intra-piece pairs; limit 100):")
for row in remaining:
    print(f"- {row}")
print("\nFailing findings after (all packages):")
seen = {}
for rel, rec in res["inputs"].items():
    for f in rec["after"][0]["failing_findings"]:
        seen.setdefault(f, []).append(rel.split("/")[0] + "/" + rel.split("/")[1])
for f, rels in sorted(seen.items()):
    print(f"- {f}: {len(rels)} finding(s) ({', '.join(sorted(set(rels)))})")
