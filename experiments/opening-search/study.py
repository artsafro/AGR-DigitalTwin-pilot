"""Run from the AGR checkout with its Python environment. No writes to production code."""

import argparse
import hashlib
import inspect
import json
import statistics
import textwrap
import time
from itertools import pairwise

import numpy as np
import shapely

from dt_ai.spec import openings as o


def neighbours(pts, radius):
    counters["indexed"] += 1
    # Search only a square enclosing the radius, then apply the exact original metric.
    tree = shapely.STRtree(shapely.points(pts))

    def row(i):
        p = pts[i]
        lo = np.nextafter(p - np.nextafter(radius, np.inf), -np.inf)
        hi = np.nextafter(p + np.nextafter(radius, np.inf), np.inf)
        idx = tree.query(shapely.box(*lo, *hi))
        dist = np.linalg.norm(pts[idx] - p, axis=1)
        order = np.argsort(dist)
        for k, a in enumerate(order):
            if dist[a] > radius:
                break
            if dist[a] <= 1e-6:
                continue
            if k + 1 < len(order) and dist[a] == dist[order[k + 1]]:
                counters["ties"] += 1
                # Preserve NumPy's tie ordering on the full original array.
                d = np.linalg.norm(pts - p, axis=1)
                for j in np.argsort(d):
                    if dist[a] <= d[j] <= radius:
                        yield j, d[j]
                return
            yield idx[a], dist[a]

    return row


def use_index(pts, radius):
    if len(pts) < 900:
        return False
    # Sample the endpoint distribution to avoid dense rows and frequent tie fallbacks.
    tied = 0
    for p in pts[np.linspace(0, len(pts) - 1, 16, dtype=int)]:
        d = np.linalg.norm(pts - p, axis=1)
        local = d[(d > 1e-6) & (d <= radius)]
        if len(local) > 32:
            return False
        if len(local) and np.count_nonzero(local == local.min()) > 1:
            tied += 1
    return tied < 4


source = inspect.getsource(o.close_section)
if (
    hashlib.sha256(source.encode()).hexdigest()
    != "5dc2c40b3b26acd8d569ae61e24c63f42ec93a5b5fddf99e7828ded3760f93b2"
):
    raise RuntimeError(
        "The reference changed. Review the candidate before benchmarking."
    )
a = source.index("        for i, p in enumerate(dangles):")
b = source.index("                # a pier", a)
candidate = (
    source[:a]
    + """        nearby = neighbours(pts, OPENING_MAX_M)
        for i, p in enumerate(dangles):
            for j, distance in nearby(i):
"""
    + source[b:].replace("dangles[j], d[j]", "dangles[j], distance")
)

start = candidate.index("        nearby =")
end = candidate.index("        cos =", start)
original = source[a : source.index("        cos =", a)]
candidate = (
    candidate[:start]
    + "        if use_index(pts, OPENING_MAX_M):\n"
    + textwrap.indent(candidate[start:end], "    ")
    + "        else:\n"
    + textwrap.indent(original, "    ")
    + candidate[end:]
)
counters = {}
ns = dict(vars(o), neighbours=neighbours, use_index=use_index)
exec(candidate, ns)  # noqa: S102 - pinned local function above, no external input


def run(fn, segments):
    start = time.perf_counter()
    poly, mouths, unresolved = fn(segments)
    sec = time.perf_counter() - start
    content = [None if poly is None else poly.wkb_hex, mouths, unresolved]
    digest = hashlib.sha256(
        json.dumps(content, default=lambda a: a.tolist()).encode()
    ).hexdigest()
    return sec, digest, len(mouths), len(unresolved)


def section(n, pitch, gap):
    L = n * pitch + 1
    return [[(0, 0), (0, 12), (L, 12), (L, 0), (L - 1, 0)]] + [
        [(i * pitch, 0), ((i + 1) * pitch - gap, 0)] for i in range(n)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force-index",
        action="store_true",
        help="Exercise the indexed path even on small and tied inputs.",
    )
    if parser.parse_args().force_index:
        ns["use_index"] = lambda pts, radius: True
    rng = np.random.default_rng(421)
    cases = {
        "small": section(12, 5, 1.5),
        "medium": section(256, 5, 1.5),
        "large": section(1024, 5, 1.5),
        "ties": section(384, 4, 2),
        "limit": section(128, 18, 8),
        "outside": section(128, 18, 8.001),
        "sparse": section(512, 25, 10),
        "dense": section(256, 0.25, 0.1),
    }
    for i in range(32):
        s = section(72, 12, rng.uniform(0.05, 10))
        rng.shuffle(s)
        s = np.asarray([p for line in s for p in pairwise(line)])
        cases[f"rotated{i}"] = (
            s @ np.linalg.qr(rng.normal(size=(2, 2)))[0] + rng.uniform(-1e5, 1e5, 2)
        ).tolist()
    for i, (n, pitch, gap) in enumerate(
        [
            (700, 6, 1.7),
            (616, 4, 2),
            (537, 0.25, 0.1),
            (552, 18, 8),
            (552, 18, 8.001),
            (630, 7, 3.1),
            (735, 10, 5),
            (581, 13, 4.6),
        ]
    ):
        s = section(n, pitch, gap)
        if i >= 5:
            rng.shuffle(s)
            mat = np.linalg.qr(rng.normal(size=(2, 2)))[0]
            s = [
                (np.asarray(line) @ mat + [10232.888, -13455.23]).tolist() for line in s
            ]
        cases[f"probe{i}"] = s
    mixed = section(592, 5, 1.5)
    for k in (40, 119, 124, 572):
        mixed[k][1] = (k * 5 - 2.5, 0)
    cases["mixed"] = mixed
    cases["unresolved"] = section(512, 5, 1.5) + [
        [(i * 10, 30), (i * 10, 31), (i * 10 + 2, 31), (i * 10 + 2, 30)]
        for i in range(25)
    ]
    for name, segments in cases.items():
        counters.update(indexed=0, ties=0)
        times = [[], []]
        digests = set()
        for t in range(1 if name.startswith("rotated") else 5):
            for j in (t % 2, 1 - t % 2):
                seconds, h, m, u = run(
                    (o.close_section, ns["close_section"])[j], segments
                )
                times[j].append(seconds)
                digests.add(h)
        x, y = map(statistics.median, times)
        print(
            json.dumps(
                {
                    "case": name,
                    "indexed_runs": counters["indexed"],
                    "tie_fallbacks": counters["ties"],
                    "ratio": round(x / y, 3),
                    "equal": len(digests) == 1,
                    "mouths": m,
                    "unresolved": u,
                    "baseline_s": times[0],
                    "candidate_s": times[1],
                    "hashes": sorted(digests),
                }
            ),
            flush=True,
        )
        if len(digests) != 1:
            raise RuntimeError(name)


if __name__ == "__main__":
    main()
