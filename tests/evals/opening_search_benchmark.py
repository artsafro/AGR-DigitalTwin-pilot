"""Run from the AGR checkout with its Python environment. No writes to production code."""

import argparse
import hashlib
import json
import statistics
import time
from itertools import pairwise

import numpy as np

from dt_ai.spec import openings as o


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
    strategy = "indexed" if parser.parse_args().force_index else "adaptive"

    def candidate(segments):
        return o.close_section(segments, search=strategy)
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
        times = [[], []]
        digests = set()
        for t in range(1 if name.startswith("rotated") else 5):
            for j in (t % 2, 1 - t % 2):
                seconds, h, m, u = run(
                    (o.close_section, candidate)[j], segments
                )
                times[j].append(seconds)
                digests.add(h)
        x, y = map(statistics.median, times)
        print(
            json.dumps(
                {
                    "case": name,
                    "strategy": strategy,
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
