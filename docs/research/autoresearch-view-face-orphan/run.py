"""#185: replay #183 MV versus MV + size-orphan filter (OF); no assignment is applied."""

import argparse
import hashlib
import json
import re
import statistics
import subprocess
import sys
import time
import types
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from orphan import SizeOrphanFilter  # noqa: E402

MEASURED = "1ecdcd6b"
PUBLISHED = "a01dfe2c"
PREFIX = "docs/research/autoresearch-view-face-meshvis/"
MV_ROWS = "ff01f9f3903e131d52225728ba35bc282f917b7a01b5a27d734db1013868315e"
EVIDENCE = Path("G:/Мой диск/AGR-evidence")
BLENDER = "C:/Program Files/Blender Foundation/Blender 4.4/blender.exe"
BUDGET = 600
ANNOTATION = re.compile(r"Высотн|Ось сетки|Марка|Отметк")  # diagnostic labels only, never a matcher input


def blob(rev, file):
    return subprocess.check_output(["git", "show", f"{rev}:{PREFIX}{file}"])


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canon(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")


def write(path, data):
    path.write_bytes(canon(data) + b"\n")


def key(r):
    return (round(r["x"], 3), round(r["y"], 3), round(r["w"], 3), round(r["h"], 3))


def families(mod, paths):
    """Block family per insert geometry key (diagnostic only)."""
    import ezdxf
    from ezdxf import bbox

    out = {}
    for sheet in ("L01", "L02"):
        doc = ezdxf.readfile(paths[sheet][0])
        cache = bbox.Cache()
        for e in doc.modelspace().query("INSERT"):
            m = mod.ID_RE.search(e.dxf.name)
            if not m:
                continue
            ext = bbox.extents([e], cache=cache)
            if not ext.has_data:
                continue
            c, s = ext.center, ext.size
            out[key({"x": c.x, "y": c.y, "w": s.x, "h": s.y})] = e.dxf.name[:m.start()]
    return out


def observe(mv, mod, root, vis, treatment):
    decide = mod.decide
    log = []
    state = {"faces": None, "filter": None}

    def filtered_decide(rows, faces, **kw):
        if not treatment:
            log.append({"dropped": 0, "keys": []})
            return decide(rows, faces, **kw)
        if state["faces"] is not faces:
            state["faces"] = faces
            state["filter"] = SizeOrphanFilter(faces, min_extent=mod.MIN_EXTENT, size_tol=mod.SIZE_TOL)
        kept, dropped = state["filter"].split(rows)
        log.append({"dropped": len(dropped), "keys": sorted(key(r) for r in dropped)})
        return decide(kept, faces, **kw)

    with patch.object(mod, "decide", filtered_decide):
        arm = mv.arm(mod, root, vis)
    if len(log) != len(arm["rows"]):
        raise ValueError("filter log length differs from fixture scope")
    return arm, log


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
    (out / "vis_blender.py").write_bytes(sidecar)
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
    baseline, _ = observe(mv, mod, root, vis, False)
    candidate, log = observe(mv, mod, root, vis, True)
    if baseline["sha256"] != MV_ROWS:
        raise ValueError(f"historical MV row parity failed: {baseline['sha256']}")
    if baseline["inputs"] != candidate["inputs"] or baseline["perturbations"] != candidate["perturbations"]:
        raise ValueError("A/B input parity failed")
    fam = families(mod, paths)
    ids = ("sheet", "view", "kind", "case", "truth", "purity")
    changes = []
    for a, b, lg, n in zip(baseline["rows"], candidate["rows"], log, baseline["perturbations"], strict=True):
        if any(a.get(k) != b.get(k) for k in ids):
            raise ValueError("changed case identities")
        changes.append({**{k: a.get(k) for k in ids}, "from": a.get("verdict"), "to": b.get("verdict"),
                        "from_pick": a.get("pick"), "to_pick": b.get("pick"), "drawn_mv": a.get("drawn"),
                        "drawn_of": b.get("drawn"), "dropped": lg["dropped"],
                        "true_share_mv": (a.get("shares") or {}).get(str(a.get("truth"))),
                        "true_share_of": (b.get("shares") or {}).get(str(b.get("truth"))),
                        "transformed_points": n})
    # Diagnostic: filter precision / recall vs annotation family labels on the clean full clusters.
    full_rows = [lg for c, lg in zip(changes, log, strict=True) if c["kind"] == "full"]
    dropped_keys = {k for lg in full_rows for k in map(tuple, lg["keys"])}
    measurable = {k for k, f in fam.items() if k[2] >= mod.MIN_EXTENT and k[3] >= mod.MIN_EXTENT}
    ann = {k for k in measurable if ANNOTATION.search(fam[k])}
    diag = {"dropped_unique": len(dropped_keys),
            "dropped_annotation": len(dropped_keys & ann),
            "annotation_measurable": len(ann),
            "annotation_dropped_share": round(len(dropped_keys & ann) / len(ann), 4) if ann else None,
            "dropped_family_top": dict(Counter(fam.get(k, "?")[:32] for k in dropped_keys).most_common(12)),
            "note": "family labels read for this diagnostic only; full clusters cover all L01/L02 inserts"}
    result = {"MV": baseline, "OF": candidate, "changes": changes, "vis": vis_hash, "fbx": fbx,
              "log_sha256": sha(canon(log)), "diagnostic": diag, "blender_s": vis["wall_s"],
              "predecessor_receipt_sha256": sha(receipt_raw), "seconds": round(time.perf_counter() - start, 3)}
    write(out / "filter_log.json", log)
    write(out / "pair.json", result)


def summarize(data):
    rows = data["changes"]
    states = {k: [r for r in rows if r["kind"] == k] for k in ("full", "crop", "mirror", "flip")}
    counts = {k: {arm: dict(Counter(r[f] for r in v)) for arm, f in (("MV", "from"), ("OF", "to"))}
              for k, v in states.items()}
    active = {k: sum(r["dropped"] > 0 for r in v) for k, v in states.items()}
    witness, = [r for r in states["full"] if r["sheet"] == "L02" and r["view"] == "4-1"]
    trigger = [r for r in states["full"] if r["view"] == "А-В"]
    clean = states["full"] + states["crop"]
    injected = states["mirror"] + states["flip"]
    gain = sum(r["to"] == "correct" for r in clean)
    lost = sum(r["from"] == "correct" and r["to"] != "correct" for r in clean)
    wrong = sum(r["to"] == "wrong" for r in clean)
    exercised = (witness["dropped"] > 0 and all(r["dropped"] > 0 for r in trigger)
                 and all(r["transformed_points"] for r in injected))
    hit = gain >= 56 and not lost and not wrong and all(r["to"] == "abstain" for r in injected)
    return {"counts": counts, "active": active, "witness": witness, "trigger": trigger, "clean_correct": gain,
            "lost": lost, "clean_wrong": wrong, "exercised": exercised, "hit": hit}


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
    same = len({(r["MV"]["sha256"], r["OF"]["sha256"], r["vis"], r["log_sha256"]) for r in runs}) == 1
    if status == "complete" and (not same or elapsed > BUDGET):
        status = "parity_failed" if not same else "budget_stop"
    receipt = {"status": status, "hypothesis": "inconclusive", "elapsed_s": elapsed,
               "stable": same and len(runs) == 3, "pair_files": files,
               "head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
               "runner_sha256": sha(Path(__file__).read_bytes()),
               "orphan_sha256": sha(Path(__file__).with_name("orphan.py").read_bytes()),
               "python": sys.version.split()[0], "blender": args.blender}
    if runs:
        first = runs[0]
        s = summarize(first)
        samples = {k: [r[k]["seconds"] for r in runs] for k in ("MV", "OF")}
        samples.update(pair=[r["seconds"] for r in runs], blender=[r["blender_s"] for r in runs])
        receipt.update(summary=s, diagnostic=first["diagnostic"], inputs=first["MV"]["inputs"], fbx=first["fbx"],
                       vis_sha256=first["vis"], mv_rows=first["MV"]["sha256"], of_rows=first["OF"]["sha256"],
                       log_sha256=first["log_sha256"],
                       predecessor_receipt_sha256=first["predecessor_receipt_sha256"],
                       wall={k: {"samples": v, "median": statistics.median(v),
                                 "spread": round(max(v) - min(v), 3)} for k, v in samples.items()})
        if status == "complete" and s["exercised"]:
            receipt["hypothesis"] = "confirmed" if s["hit"] else "refuted"
    write(args.output / "receipt.json", receipt)
    print(json.dumps({k: receipt.get(k) for k in ("status", "hypothesis", "elapsed_s")}))
    if runs:
        s = receipt["summary"]
        print(json.dumps({k: s[k] for k in ("counts", "active", "clean_correct", "lost", "clean_wrong",
                                            "exercised", "hit")}, ensure_ascii=False))
    if status.startswith("pair_failed") or status == "parity_failed":
        sys.exit(1)


if __name__ == "__main__":
    main()
