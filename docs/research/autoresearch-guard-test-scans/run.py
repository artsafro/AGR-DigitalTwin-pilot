"""R260 runner: interleaved B/C wall pairs of the repo_guards.sh pytest step + known-bad controls.

Arms differ only in the two guard test files (taken from --base / --cand via `git show`).
The working tree copy of those files is restored to --cand at the end.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
ARM_FILES = ["tests/test_architecture_map_1359.py", "tests/test_duplicate_status_1424.py"]
GUARD_FILES = ["tests/test_decisions.py", "tests/test_model_maf_skill.py", "tests/test_blender_exit_code_guard.py",
               "tests/test_route_maps_1392.py", "tests/test_architecture_map_1359.py",
               "tests/test_duplicate_status_1424.py", "tests/test_job_state_headers.py",
               "tests/test_search_noise_1614.py", "tests/test_scratch_input_guard.py"]
K1 = ROOT / "jobs/ZZ260/scripts/new_udim.py"
CTX = ROOT / "docs/architecture/contexts.yaml"


def set_arm(rev):
    for rel in ARM_FILES:
        data = subprocess.check_output(["git", "show", f"{rev}:{rel}"], cwd=ROOT)
        (ROOT / rel).write_bytes(data)


def pytest(files):
    t = time.perf_counter()
    r = subprocess.run(["uv", "run", "--offline", "pytest", "-q", "-p", "no:cacheprovider", "-n", "4", "-rfE", *files],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    wall = time.perf_counter() - t
    out = r.stdout + r.stderr
    tail = out.strip().splitlines()[-1] if out.strip() else ""
    counts = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|error)", tail)}
    failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)))
    return {"wall_s": round(wall, 3), "rc": r.returncode, "counts": counts, "failed": failed, "tail": tail}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--cand", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs", type=int, default=3)
    ap.add_argument("--skip-controls", action="store_true")
    a = ap.parse_args()
    arms = {"B": a.base, "C": a.cand}
    res = {"base": a.base, "cand": a.cand, "pairs": [], "controls": {}}
    out = Path(a.out)
    try:
        for i in range(a.pairs):
            order = ["B", "C"] if i % 2 == 0 else ["C", "B"]
            pair = {}
            for arm in order:
                set_arm(arms[arm])
                pair[arm] = pytest(GUARD_FILES)
                print(i, arm, pair[arm]["wall_s"], pair[arm]["tail"], flush=True)
            res["pairs"].append({"order": order, **pair})
            out.write_text(json.dumps(res, indent=1), encoding="utf-8")
        if not a.skip_controls:
            ctx0 = CTX.read_bytes()
            for name in ("clean", "K1", "K2"):
                if name == "K1":
                    K1.parent.mkdir(parents=True, exist_ok=True)
                    K1.write_text("t = 1001 + u + 10 * v\n", encoding="utf-8")
                if name == "K2":
                    text = ctx0.decode("utf-8")
                    needle = '        status: live-bypass\n        step: "#1380"\n'
                    assert needle in text.replace("\r\n", "\n")
                    CTX.write_bytes(text.replace("\r\n", "\n").replace(needle, "        status: live-bypass\n", 1)
                                    .encode("utf-8"))
                try:
                    for arm in ("B", "C"):
                        set_arm(arms[arm])
                        r = pytest(ARM_FILES)
                        res["controls"].setdefault(name, {})[arm] = r
                        print(name, arm, r["wall_s"], r["tail"], r["failed"], flush=True)
                finally:
                    if K1.exists():
                        K1.unlink()
                        for d in (K1.parent, K1.parent.parent):
                            d.rmdir()
                    CTX.write_bytes(ctx0)
                out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    finally:
        set_arm(a.cand)
    med = {}
    for arm in ("B", "C"):
        w = sorted(p[arm]["wall_s"] for p in res["pairs"])
        med[arm] = w[len(w) // 2] if w else None
    res["median"] = med
    if med["B"]:
        res["ratio_c_over_b"] = round(med["C"] / med["B"], 4)
        res["c_faster_pairs"] = sum(p["C"]["wall_s"] < p["B"]["wall_s"] for p in res["pairs"])
    out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps({k: res.get(k) for k in ("median", "ratio_c_over_b", "c_faster_pairs")}))


if __name__ == "__main__":
    sys.exit(main())
