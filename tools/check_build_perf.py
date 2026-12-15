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


def check_material_hits(paths, stages):
    materials = [row for row in stages if row["stage"] == "material"]
    if (
        not paths
        or len(materials) != len(paths)
        or {r["item"] for r in materials if r["state"] == "hit"} != paths
    ):
        raise ValueError("expected exactly one cache hit per material map")


def _scene_sample(out):
    """Exercise in-memory compilation only, on a fixed synthetic fixture."""
    from dt_ai.core.model_graph import Model, _assemble
    from dt_ai.core.incremental import BuildRun
    from dt_ai.core.io import digest, write_json

    path = out / "floor.json"
    triangle = dict(
        name="slab", vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], triangles=[[0, 1, 2]], material_ids=[1]
    )
    write_json(path, dict(units="m", meshes=[triangle]))
    ids = [f"story{i}" for i in range(64)]
    nodes = {
        name: dict(kind="floor", children=["shared"], offset_m=[0, 0, 3 * i]) for i, name in enumerate(ids)
    }
    nodes.update(shared=dict(kind="floor", source=path.name), block=dict(kind="building", children=ids))
    inputs = {path: digest(path.read_bytes())}

    def compile_fixture(name, use_cache=True):
        graph = Model.model_validate(dict(schema="agr-model/1", root="block", nodes=nodes))
        run = BuildRun("synthetic", out / name, out / "graph-cache" if use_cache else None)
        start = time.perf_counter()
        scene = _assemble(graph, graph.order(), {"shared": path}, inputs, run, None, set())[0]
        elapsed = (time.perf_counter() - start) * 1000
        # Older compilers returned an in-memory scene. Check the actual result in both cases.
        data = json.loads(scene) if isinstance(scene, bytes) else scene
        if len(data["meshes"]) != len(ids):
            raise ValueError("lost floor instances")
        return elapsed, scene, run.stages

    _, original, _ = compile_fixture("initial")
    warm, repeated, rows = compile_fixture("repeat")
    if repeated != original or not rows or any(r["state"] != "hit" for r in rows):
        raise ValueError("unchanged graph did not fully reuse its components")
    nodes["story2"]["offset_m"][2] += 0.1
    partial, edited, rows = compile_fixture("edit")
    _, clean, _ = compile_fixture("verify", False)
    changed = {(s["stage"], s["item"]) for s in rows if s["state"] != "hit"}
    if (
        edited == original
        or edited != clean
        or changed != {("component", "story2"), ("component", "block"), ("instance", "block/story2/shared")}
    ):
        raise ValueError("incorrect incremental assembly")
    return dict(scene_warm_ms=warm, scene_edit_ms=partial)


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
            from dt_ai.publish.bundle import read_bundle

            check_material_hits(
                {name for name in read_bundle(archive) if name.endswith(".png")}, profile["stages"]
            )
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
            results.update(_scene_sample(out))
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
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        return dict(base_commit=rev, head_commit=head, samples=rows, **compare(**rows))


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
            print("::warning::AGR performance regression in " + ", ".join(result["regressions"]))
