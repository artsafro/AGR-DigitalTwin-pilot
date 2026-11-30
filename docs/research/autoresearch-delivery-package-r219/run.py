"""Round 219 (OBSERVE): official V001-V007 + V004 topology intra/inter split on TEC26 FINAL-2026-10-22.

Reads the 14 delivered TEC26 ZIPs (pinned SHA-256 below), copies each to OUT, and per copy:
  A. 3 fresh official `agr validate <zip> --scene --profile {npm|vpm} --json` runs (failed V001-V007);
  B. for every ZIP whose V004 'topology defects' fails: topo_breakdown.py once (official readback
     counters), decompose.py --official x3 (stability + parity) and decompose.py --inject x1 (control).
No package, validator or tolerance is changed. Inputs are re-hashed at the end.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r219/run.py NEW_EMPTY_DIR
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FINAL = Path("G:/Мой диск/AGR-evidence/tec26-oks/FINAL-2026-10-22")
SCOPE = {f"V00{i}" for i in range(1, 8)}
BUDGET_S = 45 * 60
INPUTS = {  # relative to FINAL: SHA-256 frozen in the contract before any run
    "AC04_LOS/NPM/0000_Los_1.zip": "9163dcdd3d23f255d0eff423d509585f4a35f1e185f66566fad166c10d879df1",
    "AC04_LOS/VPM/SM_Los_1.zip": "805b51a6a5986f500307b90aea27133db72ef3ff73f0ae48ce1c68b38635af6e",
    "AC05_BMPP/NPM/0000_Bmpp_1.zip": "0e912c6c2a20ff8e2c6fa110023cc9713c3ad22ee877a3d4bddc2a82a05b578c",
    "AC05_BMPP/VPM/SM_Bmpp_1.zip": "e3b623086ee7aacf1dc0068a06ae2332b0535c08eee0b6940471edf61fede8c5",
    "AC06_PRG1/NPM/0000_Prg_1-NPM.zip": "612378a8ac5be671c04caa282b8344437d7a1645f60983c5491b62aec354680d",
    "AC06_PRG1/VPM/SM_Prg_1-VPM.zip": "d562abe0d9f59e35f04913fc806af82e1332b3e1cffd84a1cd2833a6db3b7871",
    "AC07_PRG2/NPM/0000_Prg_2.zip": "1a0897339007b8a0413086b48a06f71268f1a4ff78cbe3f289fba04222360868",
    "AC07_PRG2/VPM/SM_Prg_2.zip": "f580890261004a0a3955d3b8ceea146ed2bfd7e823ff6a74e1dcae047393f986",
    "AC08_NKU/NPM/0000_Nku_1.zip": "8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3",
    "AC08_NKU/VPM/SM_Nku_1.zip": "2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb",
    "AC09_SAKV/NPM/0000_Sakv_1.zip": "280418cacf2f62ef5cdb57874736d6c6eed8ee543e3a4ed35373545375e07f14",
    "AC09_SAKV/VPM/SM_Sakv_1.zip": "e41c89a150434145ff8576216b09f71af95564882afea81f0b4ed9d9569ae832",
    "TRUBA/NPM/0000_Truba_1.zip": "1f339e83e6a89e64f9bd044220aae00962980b0e618480f2f4215696b348373e",
    "TRUBA/VPM/SM_Truba_1.zip": "63920a3258e28f1fb7ed051497497645d3df2d48cc49d58682acaaeedd07ec75",
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def call(argv, stem: Path, deadline: float):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("budget")
    t = time.monotonic()
    with open(f"{stem}.out", "wb") as so, open(f"{stem}.err", "wb") as se:
        code = subprocess.run(argv, cwd=ROOT, stdout=so, stderr=se, timeout=left).returncode
    return code, round(time.monotonic() - t, 3)


def summarise(report: dict) -> dict:
    states = {s["id"]: s["status"] for s in report["stages"] if s["id"] in SCOPE}
    failing = sorted((s["id"], f["name"]) for s in report["stages"] if s["id"] in SCOPE
                     for f in s["findings"] if f["status"] == "fail")
    topo = [f for s in report["stages"] if s["id"] == "V004" for f in s["findings"] if f["name"] == "topology defects"]
    return {"states": states, "failed": list(states.values()).count("fail"), "failing_findings": failing,
            "v004_topology": topo[0]["status"] if topo else "absent",
            "v004_topology_observed": topo[0]["observed"] if topo else None}


def mesh_rows(split: dict) -> list:
    rows = []
    for m in split["members"]:
        if m.get("not_measured"):
            rows.append({"member": m["member"], "not_measured": m["not_measured"]})
        for r in m["meshes"]:
            if "total" not in r:
                continue
            rows.append({"member": m["member"], "mesh": r["name"], "polygons": r["polygons"],
                         "components": r["components"],
                         "total": r["total"]["duplicates_and_self_intersections"],
                         "official_total": r.get("official_total"), "parity": r.get("parity"),
                         "intra": r["intra_self_intersections"], "inter": r["inter_self_intersections"],
                         "inter_share": r["inter_share"], "best_local": r["best_component_local_total"],
                         "rest_if_inter_removed": r["remaining_if_only_inter_removed"],
                         "fails": r["fails_v004_limit"], "per_piece_can_pass": r["component_local_can_pass"],
                         "inject": {k: (r.get("inject") or {}).get(k) for k in
                                    ("inter_self_intersections", "intra_self_intersections")}})
    return rows


def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=False)
    t0 = time.monotonic()
    deadline = t0 + BUDGET_S
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    res = {"round": 219, "head": head, "budget_s": BUDGET_S, "inputs": {}, "not_measured": []}
    for rel, want in INPUTS.items():
        src = FINAL / rel
        got = sha(src)
        if got != want:
            raise SystemExit(f"refuse: {rel} sha256 {got} != frozen {want}")
        key = rel.replace("/", "__")
        d = out / key
        d.mkdir()
        cp = d / src.name
        shutil.copyfile(src, cp)
        profile = "vpm" if "/VPM/" in rel else "npm"
        rec = {"sha256": got, "profile": profile, "official": []}
        try:
            for i in range(1, 4):
                code, secs = call(["uv", "run", "--offline", "--locked", "agr", "validate", str(cp), "--scene",
                                   "--profile", profile, "--json"], d / f"official-{i}", deadline)
                rep = json.loads((d / f"official-{i}.out").read_text(encoding="utf-8"))
                rec["official"].append(summarise(rep) | {"exit": code, "seconds": secs})
            fails = [r["failed"] for r in rec["official"]]
            rec["failed"] = fails
            rec["median_failed"] = statistics.median(fails)
            rec["stable"] = all(r["failing_findings"] == rec["official"][0]["failing_findings"] for r in rec["official"])
            if any(r["v004_topology"] == "fail" for r in rec["official"]):
                py = ["uv", "run", "--offline", "--locked", "python"]
                code, secs = call(py + [str(HERE / "topo_breakdown.py"), str(cp), str(d / "topo.json")],
                                  d / "topo", deadline)
                rec["topo_breakdown"] = {"exit": code, "seconds": secs}
                splits = []
                for i in range(1, 4):
                    o = d / f"split-{i}.json"
                    code, secs = call(py + [str(HERE / "decompose.py"), str(cp), str(o), "--official",
                                            str(d / "topo.json")], d / f"split-{i}", deadline)
                    splits.append({"exit": code, "seconds": secs,
                                   "rows": mesh_rows(json.loads(o.read_text(encoding="utf-8"))) if o.exists() else None})
                o = d / "split-inject.json"
                code, secs = call(py + [str(HERE / "decompose.py"), str(cp), str(o), "--inject"], d / "split-inject",
                                  deadline)
                rec["split"] = splits
                rec["split_stable"] = all(s["rows"] == splits[0]["rows"] for s in splits)
                rec["inject"] = {"exit": code, "seconds": secs,
                                 "rows": mesh_rows(json.loads(o.read_text(encoding="utf-8"))) if o.exists() else None}
        except TimeoutError:
            res["not_measured"].append(rel)
            rec["not_measured"] = "budget"
        if sha(src) != want or sha(cp) != want:
            raise SystemExit(f"refuse: {rel} changed during the run")
        res["inputs"][rel] = rec
        print(rel, rec.get("failed"), rec.get("official", [{}])[0].get("failing_findings") if rec.get("official") else None,
              flush=True)
    res["wall_s"] = round(time.monotonic() - t0, 3)
    (out / "result.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wall_s", res["wall_s"], "result", sha(out / "result.json"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
