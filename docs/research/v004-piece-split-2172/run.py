"""new-case: #2172 before/after V004 [D443] piece split on the 14 delivered TEC26 FINAL ZIPs (OBSERVE, copies only).

For every pinned ZIP (SHA-256 frozen in #219 run.py; refuse on mismatch) a copy is validated with the official
`agr validate <copy> --scene --profile {npm|vpm} --json` from two checkouts: BEFORE (origin/main at card start)
and AFTER (this branch), RUNS times each. Recorded per run: failed V001-V007 stages, failing findings, the V004
`topology defects` status/observed and its data (per-mesh gated count = duplicates + intra-piece pairs, and the
inter-piece pair count reported under [D443]). Inputs are re-hashed after the run; nothing is edited.

usage: uv run python docs/research/v004-piece-split-2172/run.py BEFORE_ROOT AFTER_ROOT NEW_EMPTY_OUT_DIR [--runs N]
       uv run python docs/research/v004-piece-split-2172/run.py --table OUT/result.json   (markdown table)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

FINAL = Path("G:/Мой диск/AGR-evidence/tec26-oks/FINAL-2026-10-22")
SCOPE = {f"V00{i}" for i in range(1, 8)}
INPUTS = {  # pinned in docs/research/autoresearch-delivery-package-r219/run.py (#219)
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


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarise(report: dict) -> dict:
    stages = [s for s in report["stages"] if s["id"] in SCOPE]
    states = {s["id"]: s["status"] for s in stages}
    failing = sorted(f"{s['id']} {f['name']}" for s in stages for f in s["findings"] if f["status"] == "fail")
    topo = [f for s in stages if s["id"] == "V004" for f in s["findings"] if f["name"] == "topology defects"]
    t = topo[0] if topo else {}
    return {"failed": list(states.values()).count("fail"), "states": states, "failing_findings": failing,
            "v004_topology": t.get("status", "absent"), "v004_observed": t.get("observed"),
            "v004_data": t.get("data") or {}}


def validate(root: Path, copy: Path, profile: str, stem: Path) -> dict:
    argv = ["uv", "run", "--offline", "--locked", "agr", "validate", str(copy), "--scene", "--profile", profile, "--json"]
    t0 = time.monotonic()
    proc = subprocess.run(argv, cwd=root, capture_output=True, timeout=1800)
    stem.with_suffix(".out").write_bytes(proc.stdout)
    stem.with_suffix(".err").write_bytes(proc.stderr)
    try:
        rep = json.loads(proc.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"not_measured": f"{type(exc).__name__}: exit {proc.returncode}"}
    return summarise(rep) | {"exit": proc.returncode, "seconds": round(time.monotonic() - t0, 1)}


def table(result: Path) -> int:
    """Print the markdown before/after table from result.json."""
    res = json.loads(result.read_text(encoding="utf-8"))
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
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == "--table":
        return table(Path(argv[1]))
    ap = argparse.ArgumentParser()
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--runs", type=int, default=2)
    a = ap.parse_args(argv)
    if a.runs < 1:
        print("refuse: --runs must be >= 1")
        return 2
    if a.out.exists() or a.out.resolve().is_relative_to(FINAL.resolve()):
        print(f"refuse: {a.out} exists or lies inside the delivered inputs")
        return 2
    roots = {"before": a.before.resolve(), "after": a.after.resolve()}
    if roots["before"] == roots["after"]:
        print("refuse: before and after are the same checkout")
        return 2
    heads = {k: subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=r).decode().strip() for k, r in roots.items()}
    for rel, want in INPUTS.items():
        got = sha(FINAL / rel)
        if got != want:
            print(f"refuse: {rel} sha256 {got} != pinned {want}")
            return 2
    a.out.mkdir(parents=True)
    res = {"issue": 2172, "heads": heads, "runs": a.runs, "inputs": {}}
    t0 = time.monotonic()
    for rel, want in INPUTS.items():
        d = a.out / rel.replace("/", "__").removesuffix(".zip")
        d.mkdir()
        profile = "vpm" if "/VPM/" in rel else "npm"
        rec: dict = {"sha256": want, "profile": profile}
        for side, root in roots.items():
            runs = []
            for i in range(1, a.runs + 1):
                copy = d / f"{side}-{i}" / Path(rel).name  # fresh copy per run: no shared state between runs
                copy.parent.mkdir()
                shutil.copyfile(FINAL / rel, copy)
                runs.append(validate(root, copy, profile, d / f"{side}-{i}" / "validate"))
                copy.unlink()
            rec[side] = runs
            rec[f"{side}_stable"] = all(r == runs[0] or (
                {k: v for k, v in r.items() if k not in ("seconds", "exit")}
                == {k: v for k, v in runs[0].items() if k not in ("seconds", "exit")}) for r in runs)
        print(rel, [r.get("failed") for r in rec["before"]], "->", [r.get("failed") for r in rec["after"]],
              rec["before"][0].get("v004_topology"), "->", rec["after"][0].get("v004_topology"), flush=True)
        res["inputs"][rel] = rec
    res["wall_s"] = round(time.monotonic() - t0, 1)
    res["inputs_unchanged"] = all(sha(FINAL / rel) == want for rel, want in INPUTS.items())
    (a.out / "result.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wall_s", res["wall_s"], "inputs_unchanged", res["inputs_unchanged"])
    return 0 if res["inputs_unchanged"] else 2


if __name__ == "__main__":
    sys.exit(main())
