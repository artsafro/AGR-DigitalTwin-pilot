"""OBSERVE-only comparison of a DWG suffix with plan evidence."""

import argparse
import hashlib
import json
import random
import statistics
import subprocess
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path

DIRECTION = {
    "О_АР_Ф_Южный": 270,
    "О_АР_Ф_Северный": 90,
    "О_АР_Ф_Западный": 180,
    "О_АР_Ф_Восточный": 0,
}


def choose(suffixes, plan_pick):
    picks = {DIRECTION.get(suffix) for suffix in suffixes}
    base = next(iter(picks)) if len(picks) == 1 else None
    return base, base if base == plan_pick else None


NAME = {az: name for name, az in DIRECTION.items()}
PREVIOUS = "f03f0746d31667843dfe0a2803066e5b7f10c7fa:docs/research/autoresearch-view-face-elementid/"
PINS = {
    "L01": "f2b6dda8e93ad7d692efbeed78520bdb2bfd981d078c06a413f64bd687006111",
    "L03": "72f9397e6d924c0595379464ff70505208730952f94fbcbe13e9751af8910406",
    "run.py": "9e120831c76c5dd9652b11e84a9558f65d23482482b68c70914cd1a265a58a72",
    "rows_D1.json": "581689763b7621734d4770d44b7ca850ee979fef175935732d4f3a108d5d4760",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(name, data):
    if digest(data) != PINS[name]:
        raise ValueError(f"SHA-256 mismatch: {name}")
    return data


def previous(name):
    return verify(name, subprocess.check_output(["git", "show", PREVIOUS + name], timeout=20))


def verdict(pick, truth, injected):
    if pick is None:
        return "abstain"
    return "correct" if not injected and pick == truth else "wrong"


def cases(h, view):
    rows = view["rows"]
    yield "full", "full", rows
    width = view["x1"] - view["x0"]
    for fraction in h["FRACTIONS"]:
        for pos in h["POSITIONS"]:
            length = fraction * width
            lo = view["x0"] + pos * (width - length)
            hi = lo + length
            yield f"crop{int(fraction * 100)}@{pos}", "crop", [r for r in rows if lo <= r["x"] <= hi]
    for kind in ("swap", "mirror", "erase"):
        yield kind, kind, rows


def pair(h, paths, expected):
    draws = h["read_inserts"](str(paths["L01"]))
    plan, centre = h["plan_points"](h["read_inserts"](str(paths["L03"])))
    clean_d1, results = [], []
    rng = random.Random(h["SEED"])
    for view in h["views"]("L01", draws):
        truth = view["truth"]
        if truth is None:
            raise ValueError("L01 cluster has no frozen X-range truth")
        for case, kind, rows in cases(h, view):
            injected = kind not in ("full", "crop")
            original = [r["hidden_view"] for r in rows]
            suffixes = original
            if kind == "swap":
                suffixes = [NAME[(DIRECTION[s] + 180) % 360] if s in DIRECTION else s for s in original]
            elif kind == "erase":
                suffixes = [""] * len(rows)
            midpoint_twice = view["x0"] + view["x1"]
            d1_rows = [{"id": r["id"], "x": midpoint_twice - r["x"] if kind == "mirror" else r["x"]} for r in rows]
            d1, info = h["decide"](d1_rows, plan, centre, rng)
            base, candidate = choose(suffixes, d1)
            identity = {"sheet": "L01", "view": view["label"], "truth": truth, "purity": view["purity"],
                        "case": case, "kind": kind}
            if not injected:
                clean_d1.append({**identity, "pick": d1, "verdict": verdict(d1, truth, False), **info})
            changed_suffixes = sum(a != b for a, b in zip(original, suffixes, strict=True))
            changed_x = sum(a["x"] != b["x"] for a, b in zip(rows, d1_rows, strict=True))
            exercised = not injected or bool(changed_suffixes or changed_x)
            results.append({
                **identity, "cluster_x0_mm": view["x0"], "rows": len(rows), "d1": d1,
                "suffix_changes": changed_suffixes, "x_changes": changed_x,
                "S": base, "C": candidate,
                "S_verdict": verdict(base, truth, injected) if exercised else "not_exercised",
                "C_verdict": verdict(candidate, truth, injected) if exercised else "not_exercised",
            })
    if clean_d1 != expected:
        raise ValueError("clean D1 baseline drift from pinned #179 rows")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("l01", "l03", "out"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    args = parser.parse_args()
    paths = {"L01": args.l01, "L03": args.l03}
    if args.out.exists():
        parser.error("receipt already exists")
    if version("ezdxf") != "1.4.3":
        parser.error("expected ezdxf 1.4.3")
    for name, path in paths.items():
        verify(name, path.read_bytes())
    helper = {"__name__": "frozen_d1"}
    exec(compile(previous("run.py"), PREVIOUS + "run.py", "exec"), helper)
    helper["VARIANT"] = "D1"
    expected = [r for r in json.loads(previous("rows_D1.json"))["rows"]
                if r["sheet"] == "L01" and r["kind"] in ("full", "crop")]
    durations, hashes, results = [], [], []
    start = time.perf_counter()
    for i in range(3):
        t0 = time.perf_counter()
        results = pair(helper, paths, expected)
        durations.append(time.perf_counter() - t0)
        hashes.append(digest(json.dumps(results, sort_keys=True).encode()))
        if hashes[-1] != hashes[0]:
            raise ValueError("paired payload drift")
        if time.perf_counter() - start + 1.25 * durations[0] * (2 - i) > 180:
            raise TimeoutError("frozen series budget exhausted")
    for name, path in paths.items():
        verify(name, path.read_bytes())
    summary = {
        kind: {variant: dict(Counter(r[f"{variant}_verdict"] for r in results if r["kind"] == kind))
               for variant in ("S", "C")}
        for kind in ("full", "crop", "swap", "mirror", "erase")
    }
    receipt = {
        "pins": PINS, "paths": {k: v.as_posix() for k, v in paths.items()}, "ezdxf": version("ezdxf"),
        "runner_sha256": digest(Path(__file__).read_bytes()), "exact_D1_clean_rows_per_pair": len(expected),
        "payload_sha256": hashes, "wall_s": [round(t, 3) for t in durations],
        "median_s": round(statistics.median(durations), 3), "spread_s": round(max(durations) - min(durations), 3),
        "summary": summary, "rows": results,
    }
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: receipt[k] for k in ("wall_s", "median_s", "spread_s", "summary")}))


if __name__ == "__main__":
    main()
