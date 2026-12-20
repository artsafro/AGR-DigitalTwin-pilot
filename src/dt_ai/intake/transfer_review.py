"""Pattern: new-case. Compare unlit elevation transfers in registered panel space."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from dt_ai.geometry.facade import grid, number
from dt_ai.intake.facade import _digest, _read


def _index(items, field):
    result = {}
    if not isinstance(items, list) or not items:
        raise ValueError("expected a nonempty list")
    for item in items:
        key = item[field]
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f"missing or duplicate {field}: {key!r}")
        result[key] = item
    return result


def _building(path):
    digest = _digest(path)
    model = _read(path)
    if model["schema"] != "agr-building/1" or model["units"] != "m" or _digest(path) != digest:
        raise ValueError("invalid or changing building")
    panels = _index(model["measurements"], "id")
    for panel in panels.values():
        grid(panel)
        if panel["openings"]:
            _index(panel["openings"], "id")
            if any(op["kind"] not in ("door", "void", "window") for op in panel["openings"]):
                raise ValueError("unknown opening kind")
    return model, panels, digest


def _views(path, digest, reference_sha=None):
    manifest = _read(path)
    if manifest["schema"] != "agr-elevations/1" or manifest["building_sha256"] != digest:
        raise ValueError(f"{path.name}: expected elevations bound to this building")
    if reference_sha is not None and manifest["reference_sha256"] != reference_sha:
        raise ValueError("candidate bound to a different reference")
    return _index(manifest["views"], "panel")


def _png(root, asset, mode, size):
    path = (root / asset["file"]).resolve(strict=True)
    if path.parent != root.resolve() or not path.is_file():
        raise ValueError("expected PNG next to its manifest")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != asset["sha256"]:
        raise ValueError(f"changed asset: {path.name}")
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
        # Pillow decodes 16-bit RGBA as 8-bit, losing the low byte before comparison.
        if raw[24] != 8:
            raise ValueError(f"expected 8-bit PNG: {path.name}")
        if image.size != size or image.mode != mode or image.n_frames != 1 or "transparency" in image.info:
            raise ValueError(f"expected one {mode} PNG of size {size}: {path.name}")
        return np.asarray(image)[::-1]


def _images(root, view, size):
    rgba = _png(root, view["render"], "RGBA", size)
    glass = _png(root, view["glass"], "L", size)
    for channel in (rgba[:, :, 3], glass):
        if ((channel != 0) & (channel != 255)).any():
            raise ValueError("coverage and glass must be binary")
    return rgba, glass != 0


def _canvas(panel, ppm):
    width, _, height = panel["size_m"]
    if number(ppm) <= 0:
        raise ValueError("expected positive pixels per metre")
    size = (math.ceil(width * ppm), math.ceil(height * ppm))
    if min(size) < 1 or max(size) > 32768 or math.prod(size) > 16_777_216:
        raise ValueError("use 1..32768 pixels per axis, up to 16777216 pixels per panel")
    return size


# Break ties consistently at exact edge/vertex samples in both the mesh and
# analytic projection. Tiny unequal biases avoid a preference for 45° edges.
SAMPLE_X = 0.5 + 1e-7
SAMPLE_Z = 0.5 + 6.18e-8


def _bounds(rect, ppm):
    # A pixel at i+0.5 belongs to [low, high), independent of image row order.
    x, z, right, top = (
        math.ceil(v * ppm - offset) for v, offset in zip(rect, (SAMPLE_X, SAMPLE_Z) * 2, strict=True)
    )
    if x >= right or z >= top:
        raise ValueError("opening below sampling resolution")
    return np.s_[z:top, x:right]


def _centroid(mask):
    z, x = np.nonzero(mask)
    return np.array([x.mean(), z.mean()]) if len(x) else None


def _camera(panel, ppm):
    return dict(projection="orthographic", origin_m=panel["origin_m"], outward=panel["outward"], px_per_m=ppm)


def _coverage(panel, size, ppm):
    # Front skin only. Return the visible plane including filled windows.
    w, h = size
    x = (np.arange(w) + SAMPLE_X) / ppm
    z = (np.arange(h) + SAMPLE_Z) / ppm
    width, _, height = panel["size_m"]
    support = (x[None, :] < width) & (z[:, None] < height)
    if "profiles_m" in panel:
        import shapely as sh

        polygon = sh.Polygon(panel["profiles_m"][0])
        sh.prepare(polygon)
        support &= sh.intersects_xy(polygon, x[None, :], z[:, None])
    openings = np.zeros_like(support)
    for op in panel["openings"]:
        region = _bounds(op["rect_m"], ppm)
        if op["kind"] == "window":
            openings[region] = True
        else:
            support[region] = False
    if not support.any():
        raise ValueError("empty elevation at requested scale")
    return support, openings


def _compare_view(panel, ppm, ref, out, src_root, dst_root):
    key = panel["id"]
    camera = _camera(panel, ppm)
    if ref["camera"] != camera:
        raise ValueError(f"{key}: reference camera inconsistent with building or common scale")
    size = _canvas(panel, ppm)
    src, expected = _images(src_root, ref, size)
    dst, observed = _images(dst_root, out, size)
    support, openings = _coverage(panel, size, ppm)
    if not np.array_equal(src[:, :, 3] != 0, support) or (expected & ~openings).any():
        raise ValueError(f"{key}: reference coverage or glass disagrees with measured elevation")
    issues = set()
    if out["source_render_sha256"] != ref["render"]["sha256"]:
        issues.add("source_render")
    view = out["camera"]
    if number(view["px_per_m"]) != ppm:
        issues.add("scale")
    if {**view, "px_per_m": ppm} != camera:
        issues.add("camera")
    coverage = dst[:, :, 3] != 0
    missing = int((support & ~coverage).sum())
    spill = int((coverage & ~support).sum())
    if missing or spill:
        issues.add("coverage")
    changed = int((support & coverage & np.any(src[:, :, :3] != dst[:, :, :3], axis=2)).sum())
    if changed:
        issues.add("appearance")
    extra = int((observed & ~openings).sum())
    if extra:
        issues.add("extra_glass")
    if (observed & ~coverage).any():
        issues.add("glass_without_coverage")
    windows = []
    for opening in panel["openings"]:
        if opening["kind"] != "window":
            continue
        region = _bounds(opening["rect_m"], ppm)
        a, b = expected[region], observed[region]
        centre = _centroid(a)
        if centre is None:
            raise ValueError(f"{key}: reference window {opening['id']} lacks visible glass")
        measured = _centroid(b)
        if not np.array_equal(a, b):
            issues.add("window_mask")
        windows.append(
            dict(
                id=opening["id"],
                iou=int((a & b).sum()) / int((a | b).sum()),
                shift_m=None if measured is None else ((measured - centre) / ppm).tolist(),
                lost_px=int((a & ~b).sum()),
                added_px=int((b & ~a).sum()),
            )
        )
    return dict(
        panel=key,
        issues=sorted(issues),
        windows=windows,
        missing_px=missing,
        spill_px=spill,
        changed_px=changed,
        extra_glass_px=extra,
        render_sha256=out["render"]["sha256"],
    )


def compare(building: Path, reference: Path, candidate: Path):
    """Use measured openings as independent regions. Never align away a translation."""
    _, panels, digest = _building(building)
    inputs = {p: _digest(p) for p in (reference, candidate)}
    base = _views(reference, digest)
    actual = _views(candidate, digest, inputs[reference])
    if base.keys() != panels.keys():
        raise ValueError("reference views must cover exactly the measured panels")
    ppm = number(next(iter(base.values()))["camera"]["px_per_m"])
    issues = set()
    missing = sorted(panels.keys() - actual.keys())
    extra = sorted(actual.keys() - panels.keys())
    if missing or extra:
        issues.add("view_set")
    rows = []
    for key, panel in panels.items():
        if key in actual:
            row = _compare_view(panel, ppm, base[key], actual[key], reference.parent, candidate.parent)
            rows.append(row)
            issues.update(row["issues"])
    if any(_digest(p) != d for p, d in inputs.items()) or _digest(building) != digest:
        raise ValueError("measurement or manifest changed during review")
    return dict(
        status="review" if issues else "match",
        delivery_passed=False,
        panels=rows,
        building_sha256=digest,
        reference_sha256=inputs[reference],
        candidate_sha256=inputs[candidate],
        px_per_m=ppm,
        missing_panels=missing,
        extra_panels=extra,
        issues=sorted(issues),
    )


def main(argv):
    parser = argparse.ArgumentParser(prog=f"agr {argv[0]}", description=__doc__)
    parser.add_argument("building", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args(argv[1:])
    try:
        report = compare(args.building, args.reference, args.candidate)
        print(json.dumps(report, allow_nan=False))
        return 0 if report["status"] == "match" else 1
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        OverflowError,
        Image.DecompressionBombError,
    ) as exc:
        print(f"{argv[0]}: {exc}", file=sys.stderr)
        return 2
