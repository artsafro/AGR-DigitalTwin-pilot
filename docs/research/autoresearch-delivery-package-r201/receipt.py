"""Round 201 receipt: fold official --scene x3, decompose x3 and clearance_split x3 per archive.

usage: python docs/research/autoresearch-delivery-package-r201/receipt.py RUN_DIR OUT.json
RUN_DIR is the $O of series.sh (official_<tag>_r{1,2,3}.json, decompose_*, clearance_*, series.log).
Outcome rule: ../autoresearch-delivery-package-r201.md (frozen before measurement).
"""
import hashlib
import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
H = HERE.parent / "autoresearch-delivery-package"
TAGS = {"starnpm": "npm", "starvpm": "vpm", "ac08npm": "npm"}
STAGES = [f"V00{i}" for i in range(1, 8)]
SCRIPTS = [HERE / "series.sh", HERE / "series_resume.sh", HERE / "receipt.py", H / "decompose.py",
           H / "decompose_blender.py", H / "topo_breakdown.py", H / "clearance_split.py"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def walls(run_dir: Path) -> dict:
    out = {}
    for line in (run_dir / "series.log").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].startswith("wall_ms="):
            out[parts[0]] = int(parts[2].split("=")[1]) / 1000
    return out


def _runs(run_dir, kind, tag):
    """Existing fresh runs r1..r3 (a budget stop may leave fewer; then determinism is not shown)."""
    return [load(p) for r in (1, 2, 3) if (p := run_dir / f"{kind}_{tag}_r{r}.json").exists()]


def official(run_dir, tag, w):
    reps = [load(run_dir / f"official_{tag}_r{r}.json") for r in (1, 2, 3)]
    sig = [[(s["id"], s["status"], [(f["name"], f["status"], f["observed"]) for f in s["findings"]])
            for s in d["stages"]] for d in reps]
    states = {s["id"]: s["status"] for s in reps[0]["stages"] if s["id"] in STAGES}
    nonpass = {s["id"]: [(f["name"], f["status"], f["observed"][:160]) for f in s["findings"] if f["status"] != "pass"]
               for s in reps[0]["stages"] if s["id"] in STAGES}
    ws = [w.get(f"official_{tag}_r{r}") for r in (1, 2, 3)]
    return reps[0]["target_sha256"], {
        "stages_v001_v007": states, "failed_count": sum(v == "fail" for v in states.values()),
        "not_measured_stages": sorted(k for k, v in states.items() if v in ("not_run", "review")),
        "absent_stages": [s for s in STAGES if s not in states],
        "nonpass_findings": nonpass, "identical_3_runs": sig[0] == sig[1] == sig[2],
        "wall_s": ws, "wall_median_s": st.median(ws), "code_commit": reps[0].get("code_commit"),
        "report_sha256": [sha(run_dir / f"official_{tag}_r{r}.json") for r in (1, 2, 3)]}


def topology(run_dir, tag, target):
    runs = _runs(run_dir, "decompose", tag)
    if any(r["zip_sha256"] != target for r in runs):
        raise SystemExit(f"{tag}: decompose input differs from the official target")

    def sig(d):
        return [(m["member"], y["name"], y["total"], y["inter_self_intersections"], y.get("inject"))
                for m in d["members"] for y in m.get("meshes", [])]
    meshes = []
    for m in runs[0]["members"]:
        for y in m.get("meshes", []):
            t, inj = y["total"], y.get("inject") or {}
            meshes.append({"member": m["member"], "mesh": y["name"], "polygons": y["polygons"],
                           "components": y["components"], "total": t["duplicates_and_self_intersections"],
                           "official_total": y.get("official_total"), "parity": y.get("parity"),
                           "intra_si": y["intra_self_intersections"], "inter_si": y["inter_self_intersections"],
                           "inter_share": y["inter_share"], "best_component_local_total": y["best_component_local_total"],
                           "fails_limit": y["fails_v004_limit"], "component_local_can_pass": y["component_local_can_pass"],
                           "inject": {"total": (inj.get("total") or {}).get("duplicates_and_self_intersections"),
                                      "inter_si": inj.get("inter_self_intersections"),
                                      "intra_si": inj.get("intra_self_intersections")} if inj else "not_exercised"})
    return {"runs": len(runs), "deterministic_3of3": len(runs) == 3 and sig(runs[0]) == sig(runs[1]) == sig(runs[2]),
            "wall_s": [r["wall_s"] for r in runs], "meshes": meshes,
            "not_measured": [{"member": m["member"], "reason": str(m["not_measured"])[:120]}
                             for m in runs[0]["members"] if m.get("not_measured")]}


def clearance(run_dir, tag, target):
    runs = _runs(run_dir, "clearance", tag)
    if any(r["zip_sha256"] != target for r in runs):
        raise SystemExit(f"{tag}: clearance input differs from the official target")
    keys = ("official_status", "parity", "distribution", "bands", "below_lt_1mm", "below_by_object_pair",
            "left_after_best_per_piece", "left_after_best_per_mesh", "pieces", "not_measured", "skipped",
            "W1_same_mesh", "W2_own_mesh")
    per = [[{k: m.get(k) for k in keys} | {"member": m["member"]} for m in r["members"]] for r in runs]
    return {"runs": len(runs), "deterministic_3of3": len(runs) == 3 and per[0] == per[1] == per[2], "wall_s": [r["wall_s"] for r in runs],
            "members": per[0]}


def main(run_dir: Path, out: Path) -> int:
    w = walls(run_dir)
    rec = {"round": 201, "card": "t_2d78c0ba", "scripts_sha256": {p.name: sha(p) for p in SCRIPTS},
           "archives": {}, "stops": []}
    for tag in TAGS:
        target, off = official(run_dir, tag, w)
        rec["archives"][tag] = {"zip_sha256": target, "official": off,
                                "topology": topology(run_dir, tag, target),
                                "clearance": clearance(run_dir, tag, target)}
    for k, a in rec["archives"].items():
        tf = [x for x in a["topology"]["meshes"] if x["fails_limit"]]
        cf = [m for m in a["clearance"]["members"] if m["official_status"] == "fail"]
        ok = (all(x["parity"] for x in a["topology"]["meshes"])
              and all(m["parity"] is not False for m in a["clearance"]["members"]))
        det = (a["official"]["identical_3_runs"] and a["topology"]["deterministic_3of3"]
               and a["clearance"]["deterministic_3of3"])
        loc = [x for x in tf if x["component_local_can_pass"]] + [m for m in cf if not m["left_after_best_per_piece"]]
        a["outcome"] = ("not_exercised" if not (tf or cf) else "inconclusive" if not (ok and det)
                        else "refuted" if loc else "confirmed")
    arch = rec["archives"].values()
    parity = (all(x["parity"] for a in arch for x in a["topology"]["meshes"])
              and all(m["parity"] is not False for a in arch for m in a["clearance"]["members"]))
    determ = all(a["official"]["identical_3_runs"] and a["topology"]["deterministic_3of3"]
                 and a["clearance"]["deterministic_3of3"] for a in arch)
    t_fail = [(k, x) for k, a in rec["archives"].items() for x in a["topology"]["meshes"] if x["fails_limit"]]
    c_fail = [(k, m) for k, a in rec["archives"].items() for m in a["clearance"]["members"]
              if m["official_status"] == "fail"]
    local = ([f"{k}:{x['mesh']}" for k, x in t_fail if x["component_local_can_pass"]]
             + [f"{k}:{m['member']}" for k, m in c_fail if not m["left_after_best_per_piece"]])
    exercised = bool(t_fail or c_fail)
    outcome = ("inconclusive" if not (parity and determ and exercised)
               else "refuted" if local else "confirmed")
    if not parity:
        rec["stops"].append("parity")
    if not determ:
        rec["stops"].append("count drift")
    rec["summary"] = {
        "primary_failed_stage_counts": {k: a["official"]["failed_count"] for k, a in rec["archives"].items()},
        "topology_failing_meshes": [f"{k}:{x['mesh']}" for k, x in t_fail],
        "clearance_failing_members": [f"{k}:{m['member']}" for k, m in c_fail],
        "component_local_can_pass": local, "parity_all": parity, "deterministic_all": determ,
        "per_archive": {k: a["outcome"] for k, a in rec["archives"].items()}, "H201": outcome}
    out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(rec["summary"], ensure_ascii=False))
    return 1 if rec["stops"] else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
