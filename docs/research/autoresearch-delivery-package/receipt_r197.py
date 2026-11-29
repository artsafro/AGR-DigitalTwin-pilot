"""Round 197: build receipt_r197.json from the official --scene reports and the split runs.

usage: python docs/research/autoresearch-delivery-package/receipt_r197.py RUN_DIR
RUN_DIR holds official_<key>.json/official.log (validate_package.py --scene) and
v2_<key>_r{1,2,3}.json/series2.log (decompose.py --official --inject), as written by the
replay commands in autoresearch-delivery-package.md (round 197).
"""
import hashlib
import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGES = [f"V00{i}" for i in range(1, 8)]
LIMIT = 100
ARCHIVES = {
    "kpp1npm": ("1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip", "npm", "D382 accepted; Ground/Flora V004 accepted per package by D313"),
    "kpp1vpm": ("1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip", "vpm", "D382 accepted"),
    "elv": ("1104-elv-delivered/SM_Elevatornaya_1.zip", "vpm", "delivered ELV"),
    "ac08npm": ("559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip", "npm", "AC08 accepted pilot"),
    "ac08vpm": ("559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip", "vpm", "AC08 accepted pilot"),
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(run_dir: Path) -> dict:
    walls = {}
    for line in (run_dir / "official.log").read_text().splitlines():
        parts = line.split()
        if len(parts) == 3:
            walls[parts[0]] = int(parts[2].split("=")[1]) / 1000
    rec = {"round": 197, "card": "t_d3b6c6b6",
           "scripts": {n: sha(HERE / n) for n in ("decompose.py", "decompose_blender.py", "topo_breakdown.py")},
           "archives": {}}
    for key, (rel, prof, role) in ARCHIVES.items():
        off = json.loads((run_dir / f"official_{key}.json").read_text(encoding="utf-8"))
        states = {s["id"]: s["status"] for s in off["stages"] if s["id"] in STAGES}
        runs = [json.loads((run_dir / f"v2_{key}_r{r}.json").read_text(encoding="utf-8")) for r in (1, 2, 3)]
        if any(r["zip_sha256"] != off["target_sha256"] for r in runs):
            raise SystemExit(f"{key}: split input differs from the official target")

        def sig(d):
            return [(m["member"], y["name"], y["total"], y["inter_self_intersections"], y.get("inject"))
                    for m in d["members"] for y in m["meshes"]]
        meshes = []
        for m in runs[0]["members"]:
            for y in m["meshes"]:
                t, inj = y["total"], y.get("inject") or {}
                meshes.append({"member": m["member"], "mesh": y["name"], "polygons": y["polygons"],
                               "components": y["components"], "total": t["duplicates_and_self_intersections"],
                               "official_total": y.get("official_total"), "parity": y.get("parity"),
                               "duplicate_vertices": t["duplicate_vertices"], "intra_si": y["intra_self_intersections"],
                               "inter_si": y["inter_self_intersections"], "inter_share": y["inter_share"],
                               "best_component_local_total": y["best_component_local_total"],
                               "remaining_if_only_inter_removed": y["remaining_if_only_inter_removed"],
                               "fails_limit": y["fails_v004_limit"],
                               "component_local_can_pass": y["component_local_can_pass"],
                               "inter_only_fix_can_pass": y["inter_only_fix_can_pass"],
                               "inject": {"total": (inj.get("total") or {}).get("duplicates_and_self_intersections"),
                                          "inter_si": inj.get("inter_self_intersections"),
                                          "intra_si": inj.get("intra_self_intersections")} if inj else "not_exercised"})
        rec["archives"][key] = {
            "drive_path": rel, "role": role, "zip_sha256": off["target_sha256"], "profile": prof,
            "official": {"stages_v001_v007": states, "failed_count": sum(v == "fail" for v in states.values()),
                         "passed": off["passed"], "exit_code": off["exit_code"], "code_commit": off.get("code_commit"),
                         "wall_s": walls.get(key), "report_sha256": sha(run_dir / f"official_{key}.json")},
            "split": {"deterministic_3of3": sig(runs[0]) == sig(runs[1]) == sig(runs[2]),
                      "wall_s": [r["wall_s"] for r in runs], "median_wall_s": st.median(r["wall_s"] for r in runs),
                      "report_sha256": [sha(run_dir / f"v2_{key}_r{r}.json") for r in (1, 2, 3)]},
            "meshes": meshes,
            "not_measured": [{"member": m["member"], "reason": m["not_measured"][:120]}
                             for m in runs[0]["members"] if m.get("not_measured")]}
    failing = [(k, x) for k, a in rec["archives"].items() for x in a["meshes"] if x["fails_limit"]]
    parity = all(x["parity"] for a in rec["archives"].values() for x in a["meshes"])
    determ = all(a["split"]["deterministic_3of3"] for a in rec["archives"].values())
    local_pass = [f"{k}:{x['mesh']}" for k, x in failing if x["component_local_can_pass"]]
    outcome = ("confirmed" if parity and determ and failing and not local_pass
               else "refuted" if parity and determ and local_pass else "inconclusive")
    rec["summary"] = {
        "primary_failed_stage_counts": {k: a["official"]["failed_count"] for k, a in rec["archives"].items()},
        "primary_median": st.median(a["official"]["failed_count"] for a in rec["archives"].values()),
        "failing_meshes": [f"{k}:{x['mesh']}" for k, x in failing],
        "parity_all": parity, "deterministic_all": determ,
        "failing_meshes_component_local_can_pass": local_pass,
        "failing_meshes_inter_only_fix_can_pass": [f"{k}:{x['mesh']}" for k, x in failing if x["inter_only_fix_can_pass"]],
        "H197": outcome}
    return rec


if __name__ == "__main__":
    receipt = main(Path(sys.argv[1]))
    out = HERE / "receipt_r197.json"
    out.write_text(json.dumps(receipt, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(receipt["summary"], ensure_ascii=False))
    print("receipt sha256", sha(out))
