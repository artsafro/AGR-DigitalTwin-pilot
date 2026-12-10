"""Standing #258 harness: baseline vs candidate `call_chains` (one shared AST pass per file), same root.

Contract: docs/research/autoresearch-call-chains-walk.md. Run from the worktree root:
    PYTHONUTF8=1 .venv/Scripts/python.exe docs/research/autoresearch-call-chains-walk/run.py --base <sha> --out OUT.json
Arms are module copies under <OUT dir>/arms/{B,C,K}; every timed run is a fresh process on the SAME root.
K = known-bad mutant of C (its node list drops ast.Constant) - must FAIL parity.
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
ARCH = ROOT / "tools" / "architecture"
ORDER = "BCCBBCCBBC"   # 5 interleaved pairs

TIME_LOAD = r"""
import sys, time, json
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import call_chains
assert call_chains.__file__.startswith(sys.argv[1]), call_chains.__file__
t = time.perf_counter(); roots, chains = call_chains.load_live(sys.argv[3]); dt = time.perf_counter() - t
print(json.dumps({"s": dt, "roots": len(roots), "chains": len(chains)}))
"""

DUMP = r"""
import sys, json, hashlib
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import call_chains
assert call_chains.__file__.startswith(sys.argv[1]), call_chains.__file__
root = Path(sys.argv[3])
roots, chains = call_chains.load_live(root)
out = {"roots": sorted(roots.items()), "chains": sorted(chains.items()), "edges": {}}
for top in ("src", "tools", "jobs", "adapters", "tests", "scripts"):
    if not (root / top).is_dir():
        continue
    for p in sorted((root / top).rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        try:
            out["edges"][rel] = call_chains.edges(root, rel)
        except SyntaxError as exc:
            out["edges"][rel] = "SyntaxError: " + str(exc)
        except (ValueError, UnicodeDecodeError) as exc:   # null bytes etc.: must fail the same way in both arms
            out["edges"][rel] = type(exc).__name__ + ": " + str(exc)
blob = json.dumps(out, sort_keys=True, default=str).encode("utf-8")
Path(sys.argv[4]).write_bytes(blob)
print(json.dumps({"sha256": hashlib.sha256(blob).hexdigest(), "files": len(out["edges"])}))
"""

CLI = r"""
import sys, runpy
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import call_chains
assert call_chains.__file__.startswith(sys.argv[1]), call_chains.__file__
sys.argv = [sys.argv[2] + "/duplicate_guard.py"]
runpy.run_path(sys.argv[0], run_name="__main__")
"""

SYNTH = r"""
import sys, json
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[2]]
import call_chains
root = Path(sys.argv[3])
(root / "tools").mkdir(parents=True, exist_ok=True)
(root / "jobs/J").mkdir(parents=True, exist_ok=True)
(root / "jobs/J/run.py").write_text("x = 1\n", encoding="utf-8")
(root / "jobs/J/lib.py").write_text("y = 2\n", encoding="utf-8")
(root / "tools/live.py").write_text(
    "import subprocess\nfrom pathlib import Path\nROOT = Path(__file__).resolve().parents[1]\n"
    "subprocess.run(['python', 'jobs/J/run.py'])\nsubprocess.run(['python', str(ROOT / 'jobs' / 'J' / 'lib.py')])\n",
    encoding="utf-8")
e = call_chains.edges(root, "tools/live.py")
print(json.dumps({"edges": e, "chain_detected": "jobs/J/run.py" in e and "jobs/J/lib.py" in e}))
"""


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def py(code, *args, timeout=600):
    t = time.perf_counter()
    r = subprocess.run([sys.executable, "-c", code, *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", timeout=timeout, cwd=ROOT)
    return r, time.perf_counter() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--skip-cli", action="store_true")
    a = ap.parse_args()
    work = a.out.resolve().parent / "arms"
    arms = {k: work / k for k in "BCK"}
    for d in arms.values():
        d.mkdir(parents=True, exist_ok=True)
    base_src = subprocess.run(["git", "show", f"{a.base}:tools/architecture/call_chains.py"], capture_output=True,
                              cwd=ROOT, check=True).stdout
    (arms["B"] / "call_chains.py").write_bytes(base_src)
    cand = (ARCH / "call_chains.py").read_bytes()
    (arms["C"] / "call_chains.py").write_bytes(cand)
    mutant = cand.replace(b"order.extend(v for v in value if isinstance(v, _AST))",
                          b"order.extend(v for v in value if isinstance(v, _AST) and not isinstance(v, ast.Constant))")
    mutant = mutant.replace(b"            if isinstance(value, _AST):\n                order.append(value)",
                            b"            if isinstance(value, _AST) and not isinstance(value, ast.Constant):\n"
                            b"                order.append(value)", 1)
    assert mutant != cand, "mutant not applied"
    (arms["K"] / "call_chains.py").write_bytes(mutant)
    res = {"base": a.base, "root": str(ROOT), "python": sys.version,
           "arm_sha256": {k: sha(d / "call_chains.py") for k, d in arms.items()}}

    # parity
    par = {}
    for k in "BCK":
        r, _ = py(DUMP, arms[k], ARCH, ROOT, work / f"dump_{k}.json")
        par[k] = json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr[-800:]}
    res["parity"] = {"dumps": par, "C_equals_B": par["C"].get("sha256") == par["B"].get("sha256"),
                     "K_differs_from_B": par["K"].get("sha256") != par["B"].get("sha256")}
    synth = {}
    for k in "BCK":
        d = work / f"synth_{k}"
        r, _ = py(SYNTH, arms[k], ARCH, d)
        synth[k] = json.loads(r.stdout) if r.returncode == 0 else {"error": r.stderr[-800:]}
    res["synthetic"] = synth
    print(json.dumps(res["parity"], indent=1), flush=True)

    # M: in-process load_live, fresh process per run
    m = {"B": [], "C": []}
    for k in ORDER:
        r, _ = py(TIME_LOAD, arms[k], ARCH, ROOT)
        m[k].append(json.loads(r.stdout)["s"] if r.returncode == 0 else None)
        print("M", k, m[k][-1], flush=True)
    res["M"] = m
    # M2: CLI wall + stdout parity
    if not a.skip_cli:
        m2, outs = {"B": [], "C": []}, {"B": set(), "C": set()}
        for k in ORDER:
            r, dt = py(CLI, arms[k], ARCH)
            m2[k].append(dt)
            outs[k].add((r.returncode, hashlib.sha256(r.stdout.encode("utf-8")).hexdigest()))
            print("M2", k, round(dt, 2), r.returncode, flush=True)
        res["M2"] = m2
        res["cli_outputs"] = {k: sorted(v) for k, v in outs.items()}
        res["cli_parity"] = outs["B"] == outs["C"] and len(outs["B"]) == 1
    for key in ("M", "M2"):
        if key not in res or None in res[key]["B"] + res[key]["C"]:
            continue
        b, c = res[key]["B"], res[key]["C"]
        pairs = list(zip(b, c))
        res[key + "_summary"] = {"median_B": statistics.median(b), "median_C": statistics.median(c),
                                 "ratio": statistics.median(c) / statistics.median(b),
                                 "pairs_C_faster": sum(cc < bb for bb, cc in pairs), "pairs": len(pairs)}
    s = res.get("M_summary", {})
    res["keep"] = bool(s and s["ratio"] <= 0.75 and s["pairs_C_faster"] >= 4 and res["parity"]["C_equals_B"]
                       and res["parity"]["K_differs_from_B"] and res.get("cli_parity", True)
                       and synth["B"].get("chain_detected") and synth["C"].get("chain_detected"))
    a.out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: res.get(k) for k in ("M_summary", "M2_summary", "cli_parity", "keep")}, indent=1))


if __name__ == "__main__":
    main()
