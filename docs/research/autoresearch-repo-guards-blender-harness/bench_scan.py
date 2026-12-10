"""Pattern: n/a | new-case: docs/research/autoresearch-repo-guards-blender-harness/bench_scan.py - standing #255 (OBSERVE)

In-process bench + exact parity for the Blender exit-code repository scan
(tests/test_blender_exit_code_guard.py::repository_violations), the single slowest
non-duplicate_guard test of repo_guards.sh.

  uv run python <this> --repo <detached worktree of the base commit> --out <json>

Variants (same process, interleaved B,C / C,B / B,C, median of 3):
  B  = the module unchanged.
  C1 = c1_constant_gate: parse once, ONE ast.walk collecting str constants; when no constant
       contains the substring "--background" the file cannot produce a violation, so the
       original per-node logic is skipped; otherwise the original _scan_py_source runs unchanged.
Parity: per-file (rel, lineno, kind) lists of B and C1 identical over every tracked file, plus
injected witnesses (violating snippets must still be flagged by C1).
Contract: docs/research/autoresearch-repo-guards-blender.md
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time

NEEDLE = "--background"


def c1_constant_gate(mod):
    orig = mod._scan_py_source

    def fast(source):
        try:
            tree = ast.parse(source)
        except (SyntaxError, ValueError):
            return []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and NEEDLE in node.value:
                return orig(source)
        return []
    return fast


# Witnesses: each must yield >= 1 violation under B and C1 (positive triggers), last one 0 (clean control).
WITNESSES = {
    "argv_literal": "cmd = [b, '--background', '--python', 's.py']\n",
    "implicit_concat": "cmd = [b, '--back' 'ground', '--python', 's.py']\n",
    "escape": "cmd = [b, '--\\x62ackground', '--python', 's.py']\n",
    "fstring_part": "cmd = [b, f'--background{x}', '--python', 's.py']\n",
    "command_string": "import subprocess\nsubprocess.run('blender --background --python s.py', shell=True)\n",
    "clean_control": "cmd = [b, '--background', '--python-exit-code', '1', '--python', 's.py']\n",
}


def per_file(mod):
    out = {}
    for rel in mod.tracked_sources():
        p = mod.ROOT / rel
        if p.is_file():
            out[rel] = mod.scan_file(p)
    return out


def digest(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.out.exists():
        raise SystemExit("--out exists")
    sys.path.insert(0, str(a.repo / "tests"))
    import test_blender_exit_code_guard as mod
    base_fn = mod._scan_py_source
    c1_fn = c1_constant_gate(mod)

    def use(v):
        mod._scan_py_source = base_fn if v == "B" else c1_fn

    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=a.repo, capture_output=True, text=True).stdout.strip()
    rec: dict[str, object] = {"repo_head": head, "python": sys.version.split()[0]}
    wit = {}
    for name, src in WITNESSES.items():
        use("B"); b = base_fn(src)
        use("C1"); c = c1_fn(src)
        wit[name] = {"B": b, "C1": c, "same": b == c}
    rec["witnesses"] = wit
    use("B"); pb = per_file(mod)
    use("C1"); pc = per_file(mod)
    rec["parity"] = {"files": len(pb), "identical": pb == pc, "sha_B": digest(pb), "sha_C1": digest(pc),
                     "violations_B": sum(len(v) for v in pb.values())}
    runs = []
    for pair, order in enumerate(("BC", "CB", "BC"), 1):
        for v in order:
            use("B" if v == "B" else "C1")
            t = time.perf_counter()
            n = len(mod.repository_violations())
            runs.append({"pair": pair, "variant": v, "seconds": round(time.perf_counter() - t, 3), "violations": n})
            print(runs[-1], flush=True)
    med = {v: statistics.median(r["seconds"] for r in runs if r["variant"] == v) for v in "BC"}
    by = {p: {r["variant"]: r["seconds"] for r in runs if r["pair"] == p} for p in (1, 2, 3)}
    rec.update(runs=runs, median=med, ratio=med["C"] / med["B"], all_pairs_faster=all(by[p]["C"] < by[p]["B"] for p in by))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    print(json.dumps({k: rec[k] for k in ("parity", "median", "ratio", "all_pairs_faster")}))
    print(json.dumps({k: (v["B"], v["C1"]) for k, v in wit.items()}))


if __name__ == "__main__":
    main()
