"""Wall time attribution for verified Studio exports, including overlapping preparation."""
from statistics import median


ADVICE = {
    "prepare": "Inspect the slower of geometry and texture generation and its cache misses.",
    "uv": "Inspect face count, repeated layouts and density validation.",
    "export": "Check profile-specific FBX misses and cold Blender starts.",
    "audit": "Inspect FBX import and readback costs. Retain independent C004 verification.",
    "other": "Inspect input hashing, journal I/O and publication overhead.",
}


def profile(total, preparation, stages, tasks):
    times = dict(prepare=preparation, **stages)
    times["other"] = max(0, total-sum(times.values()))
    work = {name: row["seconds"] for name, row in tasks.items() if not row["cached"]}
    return dict(total=total, seconds=times, slowest_task=max(work, key=work.get) if work else None,
                **rank(times))


def rank(times):
    name = max(times, key=times.get)
    return dict(bottleneck=name, share=times[name]/sum(times.values()), advice=ADVICE[name])


def summarize(results):
    profiles = [r["performance"] for r in results if "performance" in r]
    if not profiles:
        return dict(samples=0)
    times = {k: median(p["seconds"][k] for p in profiles) for k in ADVICE}
    return dict(samples=len(profiles), median_wall=median(p["total"] for p in profiles),
                median_seconds=times, **rank(times))
