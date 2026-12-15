"""Pattern: new-case. Compare trusted PR/base builds on the same runner, without DCC.

The baseline is a local Git commit, never downloaded benchmark data. Use a
separate Python process for each measurement so imports and RSS cannot leak
across revisions. Each pair alternates order to reduce runner drift.
"""

import argparse
import inspect
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PAIRS = 5


def _medians(samples):
    keys = set(samples[0])
    if len(samples) != PAIRS or "full_ms" not in keys:
        raise ValueError("incomplete sample set")
    for row in samples:
        if set(row) != keys or any(not math.isfinite(v) or v <= 0 for v in row.values()):
            raise ValueError("inconsistent performance data")
    return {key: median(r[key] for r in samples) for key in sorted(keys)}


def compare(base, current):
    before, after = _medians(base), _medians(current)
    if before.keys() - after.keys():
        raise ValueError("candidate lost a baseline metric")
    regressions = []
    for key, old in before.items():
        floor = 64 * 1024**2 if key == "rss_bytes" else 15
        if after[key] > old * 1.30 and after[key] - old > floor:
            regressions.append(key)
    return dict(
        base=before, current=after, new_metrics=sorted(after.keys() - before.keys()), regressions=regressions
    )


def _sample(root):
    sys.path[:0] = [str(root / "src"), str(root)]
    from dt_ai.core import build as builder

    if not Path(builder.__file__).resolve().is_relative_to(root):
        raise RuntimeError("incorrect build module loaded")
    job = root / "jobs/SYNTH-001/project.json"
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        start = time.perf_counter()
        archive = builder.build(root, job, out / "full")
        results["full_ms"] = (time.perf_counter() - start) * 1000
        if "cache_dir" in inspect.signature(builder.build).parameters:
            builder.build(root, job, out / "cold", cache_dir=out / "cache")
            start = time.perf_counter()
            warm = builder.build(root, job, out / "warm", cache_dir=out / "cache")
            results["warm_ms"] = (time.perf_counter() - start) * 1000
            if archive.read_bytes() != warm.read_bytes():
                raise ValueError("cached bundle differs from clean build")
            profile = json.loads((warm.parent / "build-profile.json").read_bytes())
            counts = profile["counts"]
            if not counts.get("hit") or counts.get("miss") or counts.get("invalid"):
                raise ValueError("unchanged build did not reuse every cacheable result")
            peak = profile["process_peak_rss_bytes"]
            if peak is not None:
                results["rss_bytes"] = peak
        if (root / "src/dt_ai/core/model_graph.py").is_file():
            from dt_ai.core.model_graph import Model

            ids = [f"floor{i}" for i in range(5000)]
            nodes = {key: dict(kind="floor", children=["shared"]) for key in ids}
            nodes.update(
                shared=dict(kind="facade", source="shared.json"), block=dict(kind="building", children=ids)
            )
            graph = Model.model_validate(dict(schema="agr-model/1", root="block", nodes=nodes))
            start = time.perf_counter()
            for _ in range(10):
                if len(graph.order()) != len(nodes):
                    raise ValueError("incomplete dependency schedule")
            results["graph_ms"] = (time.perf_counter() - start) * 1000
    return results


def benchmark(base):
    rev = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", base + "^{commit}"], cwd=ROOT, text=True
    ).strip()
    with tempfile.TemporaryDirectory() as tmp:
        baseline = Path(tmp) / "baseline"
        archive = Path(tmp) / "baseline.tar"
        subprocess.run(
            [
                "git",
                "archive",
                "--format=tar",
                "-o",
                str(archive),
                rev,
                "src/dt_ai",
                "src/twinqa",
                "jobs/SYNTH-001",
                "adapters/max/agr_tools",
                "standards",
            ],
            cwd=ROOT,
            check=True,
        )
        with tarfile.open(archive) as source:
            source.extractall(baseline, filter="data")
        rows = {"base": [], "current": []}
        paths = {"base": baseline, "current": ROOT}
        for i in range(PAIRS):
            for label in reversed(paths) if i % 2 else paths:
                data = subprocess.check_output(
                    [sys.executable, "-I", str(Path(__file__).resolve()), "--sample", str(paths[label])],
                    cwd=paths[label],
                    timeout=120,
                )
                rows[label].append(json.loads(data))
        return dict(commit=rev, samples=rows, **compare(**rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="HEAD^1")
    parser.add_argument("--sample", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.sample:
        print(json.dumps(_sample(args.sample.resolve())))
    else:
        result = benchmark(args.base)
        print(json.dumps(result, indent=2))
        if result["regressions"]:
            raise SystemExit("AGR performance regression in " + ", ".join(result["regressions"]))
