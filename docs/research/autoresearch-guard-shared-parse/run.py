"""#259 harness: fresh-process duplicate_guard wall, base (B) vs shared-parse candidate (C), same root.

PYTHONUTF8=1 .venv/Scripts/python.exe docs/research/autoresearch-guard-shared-parse/run.py --out OUT.json [--pairs 5]
Contract: docs/research/autoresearch-guard-shared-parse.md (frozen before the run).
"""
import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WT = HERE.parents[2]
BASE = "f28626aec57dfc9247c67cbaff6c1c15af796883"
FROZEN = {"tools/architecture/call_chains.py": "c866316a4b6104e789bfa9603408ba5d7e9338f96f81263b9a5c4d1ee40ee857",
          "tools/architecture/duplicate_guard.py": "194e0e640afa70e44c4c2f94633b7447445fb317b0be593608ce0444f23c5696"}
PATCH = HERE / "c_shared_parse.patch"
BAD_REL = "jobs/ZZ259/copy.py"
BAD_CODE = "def tile(u, v):\n    return 1001 + int(u) + 10 * int(v)\n"

RUNNER = r'''
import ast, contextlib, ctypes, io, json, sys, time
from ctypes import wintypes
arm, root, mode = sys.argv[1:4]
sys.path.insert(0, arm + "/tools/architecture")
import duplicate_guard as g
import call_chains as cc
out = {}
if mode == "witness":
    ok = hasattr(cc, "shared_parse")
    if ok:
        with cc.shared_parse():
            t1 = cc.parse_source(b"x = 1\n", "a.py")
            t2 = cc.parse_source(b"x = 2\n", "a.py")
            t3 = cc.parse_source(b"x = 1\n", "a.py")
            inside = len(cc._TREES)
        out = {"fresh_on_change": ast.dump(t1) != ast.dump(t2), "reuse_same": t3 is t1,
               "empty_after": cc._TREES is None, "entries_inside": inside}
    out["has_shared_parse"] = ok
    print(json.dumps(out)); sys.exit(0)
if mode == "count":
    n = [0]; orig = ast.parse
    def p(*a, **k):
        n[0] += 1; return orig(*a, **k)
    ast.parse = p
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = g.main(["--root", root])
class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]
pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
k32 = ctypes.WinDLL("kernel32"); psapi = ctypes.WinDLL("psapi")
k32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
text = buf.getvalue()
out = {"rc": rc, "stdout_sha": __import__("hashlib").sha256(text.encode("utf-8")).hexdigest(),
       "peak_ws_mb": round(pmc.PeakWorkingSetSize / 2**20, 1), "bad_named": "ZZ259" in text}
if mode == "count":
    out["parse_calls"] = n[0]
print("@@" + json.dumps(out))
'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_arms(scratch):
    for rel, want in FROZEN.items():
        got = sha(WT / rel)
        if got != want:
            sys.exit(f"preflight: {rel} sha {got} != frozen {want}")
    arms = {}
    for name in ("B", "C", "K"):
        dst = scratch / name / "tools" / "architecture"
        shutil.copytree(WT / "tools" / "architecture", dst, ignore=shutil.ignore_patterns("__pycache__"))
        if name in ("C", "K"):
            subprocess.run(["git", "apply", str(PATCH)], cwd=scratch / name, check=True)
        if name == "K":   # mutant: memo keyed by rel only (stale on a changed file)
            p = dst / "call_chains.py"
            s = p.read_text(encoding="utf-8")
            assert s.count("key = (rel, bytes(source))") == 1
            p.write_text(s.replace("key = (rel, bytes(source))", "key = rel"), encoding="utf-8", newline="")
        arms[name] = scratch / name
    return arms


def child(runner, arm, mode):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    t = time.perf_counter()
    proc = subprocess.run([sys.executable, str(runner), str(arm), str(WT), mode], capture_output=True, text=True,
                          env=env, encoding="utf-8")
    wall = time.perf_counter() - t
    lines = [l for l in proc.stdout.splitlines() if l.startswith("@@") or l.startswith("{")]
    if proc.returncode != 0 or not lines:
        raise RuntimeError(f"{arm} {mode}: exit {proc.returncode}\n{proc.stderr[-2000:]}")
    res = json.loads(lines[-1].lstrip("@"))
    res["wall_s"] = round(wall, 3)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs", type=int, default=5)
    args = ap.parse_args()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
    scratch = Path(tempfile.mkdtemp(prefix="r259_", dir=os.environ.get("TMPDIR")))
    arms = make_arms(scratch)
    runner = scratch / "runner.py"
    runner.write_text(RUNNER, encoding="utf-8")
    rec = {"base": BASE, "head": head, "patch_sha256": sha(PATCH), "frozen": FROZEN, "scratch": str(scratch),
           "python": sys.version.split()[0]}
    rec["witness"] = {n: child(runner, arms[n], "witness") for n in ("B", "C", "K")}
    rec["count"] = {n: child(runner, arms[n], "count") for n in ("B", "C")}
    pairs = []
    for i in range(args.pairs):
        order = ("B", "C") if i % 2 == 0 else ("C", "B")
        pair = {}
        for n in order:
            pair[n] = child(runner, arms[n], "time")
            print(f"pair {i + 1} {n} {pair[n]['wall_s']} s rc {pair[n]['rc']}", flush=True)
        pair["order"] = "".join(order)
        pairs.append(pair)
    rec["pairs"] = pairs
    bad = WT / BAD_REL
    bad.parent.mkdir(parents=True, exist_ok=False)
    try:
        bad.write_text(BAD_CODE, encoding="utf-8")
        rec["known_bad"] = {n: child(runner, arms[n], "time") for n in ("B", "C")}
    finally:
        shutil.rmtree(bad.parent)
    b = [p["B"]["wall_s"] for p in pairs]
    c = [p["C"]["wall_s"] for p in pairs]
    mb, mc = statistics.median(b), statistics.median(c)
    faster = sum(p["C"]["wall_s"] < p["B"]["wall_s"] for p in pairs)
    parity_runs = all(p["B"]["rc"] == p["C"]["rc"] and p["B"]["stdout_sha"] == p["C"]["stdout_sha"] for p in pairs)
    parity_count = rec["count"]["B"]["stdout_sha"] == rec["count"]["C"]["stdout_sha"]
    kb = rec["known_bad"]
    parity_bad = (kb["B"]["rc"] == kb["C"]["rc"] == 1 and kb["B"]["stdout_sha"] == kb["C"]["stdout_sha"]
                  and kb["B"]["bad_named"] and kb["C"]["bad_named"])
    w = rec["witness"]
    wit_c = w["C"].get("fresh_on_change") and w["C"].get("reuse_same") and w["C"].get("empty_after")
    wit_k_caught = not (w["K"].get("fresh_on_change") and w["K"].get("reuse_same") and w["K"].get("empty_after"))
    peak_b = statistics.median(p["B"]["peak_ws_mb"] for p in pairs)
    peak_c = statistics.median(p["C"]["peak_ws_mb"] for p in pairs)
    ratio = mc / mb
    gates = {"ratio_le_0.85": ratio <= 0.85, "faster_ge_4of5": faster >= 4 if args.pairs == 5 else None,
             "parity_runs": parity_runs, "parity_count_run": parity_count, "known_bad": parity_bad,
             "witness_C": bool(wit_c), "mutant_K_caught": wit_k_caught, "peak_ws_le_1.5x": peak_c <= 1.5 * peak_b}
    rec["summary"] = {"B_walls": b, "C_walls": c, "median_B": mb, "median_C": mc, "ratio": round(ratio, 4),
                      "C_faster_pairs": faster, "peak_ws_mb_median": {"B": peak_b, "C": peak_c},
                      "parse_calls": {n: rec["count"][n]["parse_calls"] for n in ("B", "C")}, "gates": gates,
                      "verdict": "KEEP" if all(v for v in gates.values() if v is not None) else "REJECT"}
    Path(args.out).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(json.dumps(rec["summary"], indent=1))


if __name__ == "__main__":
    main()
