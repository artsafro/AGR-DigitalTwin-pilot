"""Pattern: new-case. Synthetic spatial review benchmark with a known assignment.

Run each workload in a fresh process. Report peak process RSS where available.
The timer excludes input construction, result verification, file I/O and HTML.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import numpy as np

from dt_ai.geometry.spatial_match import MAX_NEIGHBOURS, pair
from dt_ai.geometry.twin_review import Part, compare

WORKLOADS = ("pair", "crowded", "repeated", "unique", "noise")


def _plate(index, workload):
    x, z = (index % 250) * 2, (index // 250) * 2
    if workload == "crowded":
        x = z = 0
    w = 1. + index * .00001 if workload == "unique" else 1.
    points = np.array([[x, 0, z], [x+w, 0, z], [x+w, 0, z+1], [x, 0, z+1]], float)
    return Part("plate", points, [[0, 1, 2, 3]], ["A"])


def _peak_mib():
    if sys.platform not in ("linux", "darwin"):
        return None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 if sys.platform == "linux" else 1024**2)


def measure(workload, count):
    if workload not in WORKLOADS or type(count) is not int or count <= 0:
        raise ValueError("choose a supported workload and positive count")
    if workload == "crowded" and count <= MAX_NEIGHBOURS:
        raise ValueError("crowded must exceed the neighbourhood cap")
    reference = {str(i): _plate(i, workload) for i in range(count)}
    candidate = {"r" + str(i): _plate(i, workload) for i in reversed(range(count))}
    if workload == "noise":
        for i, part in enumerate(candidate.values()):
            part.points[:, 0] += .00001 if i % 2 else .002

    only_pairs = workload in ("pair", "crowded")
    wall, cpu = time.perf_counter(), time.process_time()
    if only_pairs:
        pairs, counts = pair(reference, candidate)
    else:
        data, _ = compare(reference, candidate, reference, 10, matching="spatial")
        counts = data["matching"]
    elapsed, used = time.perf_counter() - wall, time.process_time() - cpu
    if workload == "crowded":
        valid = len(pairs) == 2 * count and all(e["status"] == "crowded" for _, _, e in pairs)
    else:
        if not only_pairs:
            if data["status"] != "within_limits":
                raise ValueError("unexpected review flag")
            pairs = ((r["id"], r["correspondence"]["candidate_id"], None) for r in data["components"])
        valid = counts["paired"] == count and all(k is not None and v == "r" + k for k, v, _ in pairs)
    if not valid:
        raise ValueError("incorrect spatial assignment")
    return dict(workload=workload, n=count, cpu_s=used, wall_s=elapsed, rss_mib=_peak_mib(), **counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", choices=WORKLOADS)
    parser.add_argument("count", type=int)
    args = parser.parse_args()
    print(json.dumps(measure(args.workload, args.count), allow_nan=False))
