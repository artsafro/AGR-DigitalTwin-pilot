"""R256 driver: B/C alternating wall time of repo_guards.sh + known-bad control (OBSERVE).

Usage (worktree root): PYTHONUTF8=1 python docs/research/autoresearch-repo-guards-overlap-r256/run.py OUT.json
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = {"B": HERE / "baseline_repo_guards.sh", "C": HERE / "candidate_repo_guards.sh"}
ORDER = ["B", "C", "C", "B", "B", "C"]
BAD = ROOT / "jobs/ZZ256/scripts/new_udim.py"
DURATION = re.compile(r" in \d+\.\d+s( \(\d+:\d\d:\d\d\))?")
BASH = shutil.which("bash") or "bash"


def run(variant: str) -> dict:
    t0 = time.perf_counter()
    p = subprocess.run([BASH, str(SCRIPTS[variant])], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    wall = time.perf_counter() - t0
    masked = DURATION.sub(" in <t>", p.stdout)
    lines = p.stdout.strip().splitlines()
    return {"variant": variant, "wall_s": round(wall, 3), "rc": p.returncode,
            "last": lines[-1] if lines else "", "pytest_tail": lines[-2] if len(lines) > 1 else "",
            "stdout_masked_sha256": hashlib.sha256(masked.encode()).hexdigest(), "stdout_masked": masked}


def main(out: Path) -> int:
    meta = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            "scripts_sha256": {k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in SCRIPTS.items()}}
    print("warm-up B", flush=True)
    warm = run("B")
    runs = []
    for v in ORDER:
        r = run(v)
        runs.append(r)
        print(v, r["wall_s"], r["rc"], r["last"], flush=True)
    controls = []
    BAD.parent.mkdir(parents=True, exist_ok=True)
    BAD.write_text("t = 1001 + u + 10 * v\n", encoding="utf-8")
    try:
        for v in ("B", "C"):
            r = run(v)
            r["new_copy_line"] = "NEW COPY [udim-tile] jobs/ZZ256/scripts/new_udim.py:1" in r["stdout_masked"]
            controls.append(r)
            print("control", v, r["wall_s"], r["rc"], r["last"], r["new_copy_line"], flush=True)
    finally:
        shutil.rmtree(ROOT / "jobs/ZZ256")
    clean = subprocess.check_output(["git", "status", "--porcelain", "--", "jobs"], cwd=ROOT, text=True).strip()
    med = {v: statistics.median(r["wall_s"] for r in runs if r["variant"] == v) for v in "BC"}
    pairs = [(runs[i], runs[i + 1]) for i in range(0, 6, 2)]
    c_faster = [ (a if a["variant"] == "C" else b)["wall_s"] < (b if a["variant"] == "C" else a)["wall_s"]
                 for a, b in pairs]
    parity = (all(r["rc"] == 0 and r["last"] == "repo_guards: GREEN" for r in runs)
              and len({r["stdout_masked_sha256"] for r in runs}) == 1)
    control_ok = (all(c["rc"] == 1 and c["last"] == "repo_guards: RED" and c["new_copy_line"] for c in controls)
                  and controls[0]["stdout_masked_sha256"] == controls[1]["stdout_masked_sha256"])
    ratio = med["C"] / med["B"]
    verdict = "KEEP (observe)" if ratio <= 0.80 and all(c_faster) and parity and control_ok else "REJECT"
    res = {**meta, "warmup": warm, "runs": runs, "controls": controls, "median_s": med, "ratio_c_over_b": ratio,
           "pairs_c_faster": c_faster, "parity": parity, "control_ok": control_ok,
           "jobs_clean_after_control": clean == "", "verdict": verdict}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("median_s", "ratio_c_over_b", "pairs_c_faster", "parity", "control_ok",
                                          "jobs_clean_after_control", "verdict")}))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
