"""Route synthetic facade geometry without changing the exported surface contract."""
from collections import Counter
import platform
from statistics import median

from dt_ai.core.io import digest, json_bytes
from dt_ai.geometry import facade


MODES = ("adaptive", "direct", "linked")


def select(spec, box):
    panels, cfg = spec["panels"], spec["config"]
    counts = Counter()
    costs = {}
    assemblies = 0
    for panel, key in zip(panels, facade.template_keys(panels, cfg), strict=True):
        counts[key] += 1
        name = panel["id"]
        layout = cfg.get("panel_windows", {}).get(name, cfg["windows"])
        units = 1 + len(cfg.get("projections", {}).get(name, []))
        for opening in panel["openings"]:
            units += 1
            if opening["kind"] == "assembly":
                assemblies += 1
                grid = opening["assembly"]
            elif opening["kind"] == "window":
                grid = layout
            else:
                continue
            cols, rows = grid["columns"], grid["rows"]
            if type(cols) is not int or type(rows) is not int:
                raise ValueError("expected integer subdivisions")
            units += cols*rows
        costs[key] = units
    total = sum(costs[key]*count for key, count in counts.items())
    repeated = total - sum(costs.values())
    n, types = len(panels), len(counts)
    # Match by the multiset of exact local templates, independent of IDs, order and pose.
    common = {k: v for k, v in cfg.items() if k not in ("projections", "panel_windows", "mesh_origin_m")}
    workload = digest(json_bytes([box.version, platform.machine(), platform.python_version(), common, counts]))
    times = box.build_timings(workload)
    samples = {mode: len(values) for mode, values in times.items()}
    medians = {mode: median(values) for mode, values in times.items() if values}

    # At the measured crossover, complex templates cost more to encode and expand.
    linked = 2*repeated > total or (2*repeated == total and not assemblies)
    selected = "linked" if linked else "direct"
    source = "cold"
    if box.strategy != "adaptive":
        selected, source = box.strategy, "fixed"
    elif min(samples.values()) >= 2:
        source = "history"
        fastest = min(medians, key=medians.get)
        if medians[fastest] < .9*medians[selected]:
            selected = fastest
    elif medians:
        source = "insufficient"
        # Explore near crossover on subsequent jobs. Never build twice.
        if 2*total <= 5*repeated <= 3*total:
            source = "trial"
            if samples[selected] > min(samples.values()):
                selected = min(samples, key=samples.get)
    return dict(requested=box.strategy, selected=selected, source=source, panels=n, types=types,
                assemblies=assemblies, units=total, repeat_share=repeated/total,
                workload=workload, samples=samples, median_ns=medians)
