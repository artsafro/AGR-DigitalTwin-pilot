"""Measured choice of equivalent rectangular preview checks."""
from __future__ import annotations

import platform
from statistics import median
from time import perf_counter_ns

import numpy as np


def scalar(vertices):
    a, b, c, d = np.asarray(vertices)
    return (np.linalg.norm(np.cross(b-a, d-a)) < 1e-10
            or not np.allclose(c-b, d-a, rtol=0, atol=1e-8)
            or abs(np.dot(b-a, d-a)) > 1e-8)


def reference(faces):
    return np.array([scalar(face.vertices) for face in faces], dtype=bool)


def batched(faces):
    a, b, c, d = np.asarray([face.vertices for face in faces]).transpose(1, 0, 2)
    u, v = b-a, d-a
    area = np.linalg.norm(np.cross(u, v), axis=1)
    dot = np.abs(np.sum(u*v, axis=1))
    invalid = (area < 1e-10) | ~np.isclose(c-b, v, rtol=0, atol=1e-8).all(axis=1) | (dot > 1e-8)
    # Near a cutoff, cancellation or a different reduction order could flip the decision.
    error = 16*np.finfo(float).eps*np.sum(np.abs(u*v), axis=1)
    uncertain = ((np.abs(dot-1e-8) <= error) | np.isclose(area, 1e-10, rtol=1e-12, atol=0)
                 | ~np.isfinite(area) | ~np.isfinite(dot))
    for i in np.flatnonzero(uncertain):
        invalid[i] = scalar(faces[i].vertices)
    return invalid


def choose(samples):
    if not samples or not all(s["equal"] is True for s in samples):
        return "scalar"
    times = {k: median(t for s in samples for t in s[k]) for k in ("scalar", "batch")}
    return "batch" if times["batch"] < .9*times["scalar"] else "scalar"


def validate(faces, box=None):
    if box is None:
        for face in faces:
            if scalar(face.vertices):
                raise ValueError(f"nonrectangular preview surface {face.id}")
        return
    bucket = [platform.machine(), platform.python_version(), np.__version__, len(faces).bit_length()]
    history = box.history(bucket)
    methods = {"scalar": reference, "batch": batched}
    if history:
        selected = choose(history)
        invalid = methods[selected](faces)
    else:
        times = {"scalar": [], "batch": []}
        masks = {}
        equal = True
        for trial in range(3):
            for name in (list(methods) if trial % 2 == 0 else reversed(methods)):
                start = perf_counter_ns()
                masks[name] = methods[name](faces)
                times[name].append(perf_counter_ns()-start)
            equal &= np.array_equal(masks["scalar"], masks["batch"])
        box.sample = dict(bucket=bucket, equal=equal, **times)
        selected = choose([box.sample])
        invalid = masks[selected]
    box.selection = dict(algorithm=selected, source="history" if history else "calibration",
                         samples_ns=history or [box.sample])
    bad = np.flatnonzero(invalid)
    if bad.size:
        raise ValueError(f"nonrectangular preview surface {faces[bad[0]].id}")
