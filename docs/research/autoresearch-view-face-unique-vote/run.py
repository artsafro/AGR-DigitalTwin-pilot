"""Replay #183 MV versus distinct drawing support; no assignment is applied."""

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
import types
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from vote import unique_vote

MEASURED = "1ecdcd6b"
PUBLISHED = "a01dfe2c"
PREFIX = "docs/research/autoresearch-view-face-meshvis/"
MV_ROWS = "ff01f9f3903e131d52225728ba35bc282f917b7a01b5a27d734db1013868315e"
EVIDENCE = Path("G:/Мой диск/AGR-evidence")
BLENDER = "C:/Program Files/Blender Foundation/Blender 4.4/blender.exe"
BUDGET = 600


def blob(rev, file):
    return subprocess.check_output(["git", "show", f"{rev}:{PREFIX}{file}"])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canon(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")


def write(path, data):
    path.write_bytes(canon(data) + b"\n")


def observe(mv, mod, root, vis, treatment):
    decide, legacy = mod.decide, mod.vote
    trace = []

    def traced_decide(*args, **kwargs):
        votes = []

        def traced_vote(drawn, model, tol_pos, size_ok):
            result = (unique_vote(drawn, model, tol_pos, size_ok, legacy=legacy,
                                  bin_mm=mod.BIN, size_tol=mod.SIZE_TOL)
                      if treatment else legacy(drawn, model, tol_pos, size_ok))
            votes.append([result[0], sorted(result[1])])
            return result

        with patch.object(mod, "vote", traced_vote):
            result = decide(*args, **kwargs)
        trace.append(votes)
        return result

    with patch.object(mod, "decide", traced_decide):
        arm = mv.arm(mod, root, vis)
    if len(trace) != len(arm["rows"]):
        raise ValueError("vote trace length differs from fixture scope")
    return arm, trace


def pair(args):
    start = time.perf_counter()
    root = args.evidence_root
    out = args.output
    receipt_raw = blob(PUBLISHED, "receipt.json")
    old = json.loads(receipt_raw)
    runner, sidecar = (blob(MEASURED, p) for p in ("run.py", "vis_blender.py"))
    if (sha(runner), sha(sidecar), sha(Path("uv.lock").read_bytes())) != (
        old["runner_sha256"], old["sidecar_sha256"], old["lock_sha256"],
    ):
        raise ValueError("predecessor executable or dependency lock changed")
    sidecar_path = out / "vis_blender.py"
    sidecar_path.write_bytes(sidecar)
    mv = types.ModuleType("meshvis183")
    mv.__file__ = str(out / "run.py")
    exec(compile(runner, mv.__file__, "exec"), mv.__dict__)
    mod = mv.load_baseline()
    paths = {k: (str(root / mv.FILES[k]), digest) for k, (_, digest) in mod.INPUTS.items()}
    with patch.object(mod, "INPUTS", paths):
        inputs = mod.preflight(str(root / mv.CENSUS_REL))
    fbx = mv.fbx_preflight(root)
    if inputs != old["inputs"] or fbx != old["fbx"]:
        raise ValueError("historical manifest parity failed")
    vis = mv.run_sidecar(args.blender, root, out / "vis.json")
    vis_hash = sha(canon(vis["hits"]))
    if vis_hash != old["vis_sha256"]:
        raise ValueError(f"historical visibility parity failed: {vis_hash}")
    baseline, old_trace = observe(mv, mod, root, vis, False)
    candidate, new_trace = observe(mv, mod, root, vis, True)
    if baseline["sha256"] != MV_ROWS:
        raise ValueError(f"historical MV row parity failed: {baseline['sha256']}")
    if baseline["inputs"] != candidate["inputs"] or baseline["perturbations"] != candidate["perturbations"]:
        raise ValueError("A/B input parity failed")
    keys = ("sheet", "view", "kind", "case", "truth", "purity", "drawn")
    changes = []
    for a, b, av, bv, n in zip(baseline["rows"], candidate["rows"], old_trace, new_trace,
                                baseline["perturbations"], strict=True):
        if any(a[k] != b[k] for k in keys) or len(av) != len(bv):
            raise ValueError("changed case identities or face count")
        changes.append({**{k: a[k] for k in keys}, "from": a["verdict"], "to": b["verdict"],
                        "from_pick": a["pick"], "to_pick": b["pick"],
                        "active_faces": sum(x != y for x, y in zip(av, bv, strict=True)),
                        "transformed_points": n})
    result = {"MV": baseline, "UV": candidate, "changes": changes, "vis": vis_hash, "fbx": fbx,
              "traces": [sha(canon(t)) for t in (old_trace, new_trace)],
              "blender_s": vis["wall_s"], "predecessor_receipt_sha256": sha(receipt_raw),
              "seconds": round(time.perf_counter() - start, 3)}
    write(out / "votes.json", {"MV": old_trace, "UV": new_trace})
    write(out / "pair.json", result)


def summarize(data):
    rows = data["changes"]
    states = {k: [r for r in rows if r["kind"] == k] for k in ("full", "crop", "mirror", "flip")}
    counts = {k: {arm: dict(Counter(r[key] for r in v)) for arm, key in (("MV", "from"), ("UV", "to"))}
              for k, v in states.items()}
    active = {k: sum(r["active_faces"] > 0 for r in v) for k, v in states.items()}
    witness, = [r for r in states["full"] if r["sheet"] == "L02" and r["view"] == "4-1"]
    clean = states["full"] + states["crop"]
    injected = states["mirror"] + states["flip"]
    gain = sum(r["to"] == "correct" for r in clean)
    lost = sum(r["from"] == "correct" and r["to"] != "correct" for r in clean)
    exercised = witness["active_faces"] > 0 and all(active.values()) and all(r["transformed_points"] for r in injected)
    hit = gain >= 56 and not lost and all(r["to"] != "wrong" for r in clean) and all(r["to"] == "abstain" for r in injected)
    return counts, active, witness, lost, exercised, hit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=lambda x: Path(x).resolve())
    parser.add_argument("--evidence-root", type=Path, default=EVIDENCE)
    parser.add_argument("--blender", default=BLENDER)
    parser.add_argument("--pair", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if args.pair:
        pair(args)
        return
    start = time.perf_counter()
    runs, files = [], {}
    status = "complete"
    for i in range(1, 4):
        if runs and time.perf_counter() - start + (4 - i) * 1.15 * runs[0]["seconds"] > BUDGET:
            status = "budget_stop"
            break
        sub = args.output / f"pair-{i}"
        try:
            subprocess.run([sys.executable, __file__, str(sub), "--pair", "--evidence-root",
                            str(args.evidence_root), "--blender", args.blender], check=True,
                           timeout=max(0.001, BUDGET - (time.perf_counter() - start)))
        except subprocess.TimeoutExpired:
            status = "budget_timeout"
            break
        except subprocess.CalledProcessError as error:
            status = f"pair_failed:{error.returncode}"
            break
        files.update({p.relative_to(args.output).as_posix(): sha(p.read_bytes()) for p in sorted(sub.iterdir())})
        runs.append(json.loads((sub / "pair.json").read_bytes()))
        print(f"pair {i}: {runs[-1]['seconds']} s", flush=True)
    elapsed = round(time.perf_counter() - start, 3)
    same = len({(r["MV"]["sha256"], r["UV"]["sha256"], r["vis"], *r["traces"]) for r in runs}) == 1
    if status == "complete" and (not same or elapsed > BUDGET):
        status = "parity_failed" if not same else "budget_stop"
    receipt = {"status": status, "hypothesis": "inconclusive", "elapsed_s": elapsed,
               "stable": same and len(runs) == 3, "pair_files": files,
               "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
               "runner_sha256": sha(Path(__file__).read_bytes()),
               "vote_sha256": sha(Path(__file__).with_name("vote.py").read_bytes()),
               "python": sys.version.split()[0], "blender": args.blender}
    if runs:
        first = runs[0]
        counts, active, witness, lost, exercised, hit = summarize(first)
        samples = {k: [r[k]["seconds"] for r in runs] for k in ("MV", "UV")}
        samples.update(pair=[r["seconds"] for r in runs], blender=[r["blender_s"] for r in runs])
        receipt.update(summary=counts, active=active, witness=witness, lost=lost,
                       inputs=first["MV"]["inputs"], fbx=first["fbx"], vis_sha256=first["vis"],
                       mv_rows=first["MV"]["sha256"], uv_rows=first["UV"]["sha256"], traces=first["traces"],
                       predecessor_receipt_sha256=first["predecessor_receipt_sha256"],
                       wall={k: {"samples": v, "median": statistics.median(v),
                                 "spread": round(max(v) - min(v), 3)} for k, v in samples.items()})
        if status == "complete" and exercised:
            receipt["hypothesis"] = "confirmed" if hit else "refuted"
    write(args.output / "receipt.json", receipt)
    print(json.dumps({k: receipt.get(k) for k in ("status", "hypothesis", "active", "lost", "summary", "wall")}))
    if status.startswith("pair_failed") or status == "parity_failed":
        sys.exit(1)


if __name__ == "__main__":
    main()
