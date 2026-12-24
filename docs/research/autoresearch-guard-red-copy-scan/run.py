"""R262 harness: wall of the real-tree red-copy guard test, base (B) vs one-scan candidate (C1).

Usage (repo root, clean tree at the contract base):
    PYTHONUTF8=1 uv run --offline python docs/research/autoresearch-guard-red-copy-scan/run.py --out OUT.json
Swaps tests/test_architecture_map_1359.py between the base blob and base + c1.patch, restores it with
`git checkout`, and reverts the K1/K2 controls it applies to the real tree (the test copies that tree).
"""
import argparse
import hashlib
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
TEST = "tests/test_architecture_map_1359.py"
NODE = TEST + "::test_guard_red_on_synthetic_copy_inside_the_real_repo_tree"
BASE_BLOB = "0a0481cca2390607f346cc5de0d437db0dfd59a6"
PATCH = HERE / "c1.patch"
K1 = ROOT / "jobs/ZZ262/scripts/k1_udim.py"
CONTEXTS = ROOT / "docs/architecture/contexts.yaml"
K2_ROW = ('    - at: "jobs/KPP1/scripts/zz262_missing.py::f"\n      rule: udim-tile\n'
          '      issue: "#262"\n      status: historical\n')


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check).stdout.strip()


def arm(name):
    git("checkout", "-q", "--", TEST)
    if name == "C":
        git("apply", str(PATCH))


def run_node():
    t0 = time.perf_counter()
    p = subprocess.run(["uv", "run", "--offline", "pytest", "-q", "-p", "no:cacheprovider", NODE],
                       cwd=ROOT, capture_output=True, text=True)
    wall = time.perf_counter() - t0
    tail = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-200:]
    return {"wall_s": round(wall, 3), "rc": p.returncode, "passed": p.returncode == 0, "tail": tail}


def control(kind):
    """Apply a known-bad control to the real tree; return its revert function."""
    if kind == "K1":
        K1.parent.mkdir(parents=True, exist_ok=True)
        K1.write_text("t = 1001 + u + 10 * v\n", encoding="utf-8")
        return lambda: (K1.unlink(), K1.parent.rmdir(), K1.parent.parent.rmdir())
    text = CONTEXTS.read_text(encoding="utf-8")
    anchor = "\n  duplicates:\n"
    assert text.count(anchor) >= 1
    CONTEXTS.write_text(text.replace(anchor, anchor + K2_ROW, 1), encoding="utf-8", newline="\n")
    return lambda: git("checkout", "-q", "--", "docs/architecture/contexts.yaml")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--pairs", type=int, default=3)
    a = ap.parse_args()
    if git("hash-object", TEST) != BASE_BLOB or git("status", "--porcelain", "--", TEST, "jobs", "docs/architecture"):
        sys.exit(f"refused: {TEST} is not the base blob {BASE_BLOB} or the tree is dirty")
    res = {"base_head": git("rev-parse", "HEAD"), "test_blob": BASE_BLOB, "node": NODE,
           "patch_sha256": hashlib.sha256(PATCH.read_bytes()).hexdigest(), "host": platform.node(),
           "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "pairs": [], "controls": {}}
    try:
        orders = [("B", "C"), ("C", "B"), ("B", "C"), ("C", "B"), ("B", "C")][:a.pairs]
        for i, order in enumerate(orders, 1):
            pair = {}
            for name in order:
                arm(name)
                pair[name] = run_node()
                print(i, name, pair[name], flush=True)
            res["pairs"].append(pair)
        for kind in ("K1", "K2"):
            res["controls"][kind] = {}
            for name in ("B", "C"):
                arm(name)
                revert = control(kind)
                try:
                    res["controls"][kind][name] = run_node()
                finally:
                    revert()
                print(kind, name, res["controls"][kind][name], flush=True)
    finally:
        git("checkout", "-q", "--", TEST)
    med = {n: statistics.median(p[n]["wall_s"] for p in res["pairs"]) for n in ("B", "C")}
    faster = sum(p["C"]["wall_s"] < p["B"]["wall_s"] for p in res["pairs"])
    parity = all(p[n]["passed"] for p in res["pairs"] for n in ("B", "C"))
    controls_ok = all(not res["controls"][k][n]["passed"] for k in res["controls"] for n in ("B", "C"))
    ratio = med["C"] / med["B"]
    res["summary"] = {"median_B": med["B"], "median_C": med["C"], "ratio": round(ratio, 4),
                      "C_faster_pairs": faster, "parity_all_pass": parity, "controls_all_fail": controls_ok,
                      "keep": ratio <= 0.70 and faster >= 2 and parity and controls_ok}
    a.out.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res["summary"]))


if __name__ == "__main__":
    main()
