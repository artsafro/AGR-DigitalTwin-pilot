"""Pattern: new-case. Orthographic material-ID evidence from agr facade VPM meshes.

Render the front wall and hosted window modules in isolation. No lighting,
perspective, attached projections or neighbouring panels. Use each face's depth so
a frame can conceal part of the glass.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from dt_ai.core.incremental import BuildRun, add_options
from dt_ai.core.publication import rename_new
from dt_ai.geometry.facade import axes, build, number
from dt_ai.intake.facade import ROOT, _digest, _read
from dt_ai.intake.transfer_review import (
    SAMPLE_X,
    SAMPLE_Z,
    _bounds,
    _building,
    _camera,
    _canvas,
    _coverage,
    _index,
)
from dt_ai.parts.gate1 import require_bound_write

# Labels are independent of brightness. Material 10 is glazing in windowgen_core.
_PALETTE = np.array([[0, 0, 0, 0], [237, 218, 186, 255], [42, 63, 74, 255], [96, 180, 201, 255]], np.uint8)


def _paint(ids, depth, triangle, label, *, texture=None, chart=None):
    """Sample pixel centres with barycentric depth. Bound work memory per triangle."""
    h, w = ids.shape[:2]
    a, b, c = triangle
    x0, y0 = max(0, int(min(a[0], b[0], c[0]))), max(0, int(min(a[1], b[1], c[1])))
    x1, y1 = min(w, int(max(a[0], b[0], c[0])) + 1), min(h, int(max(a[1], b[1], c[1])) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    u, v = b - a, c - a
    det = u[0] * v[1] - u[1] * v[0]
    if abs(det) < 1e-10:
        return

    x = np.arange(x0, x1) + SAMPLE_X - a[0]
    for lo in range(y0, y1, 64):
        hi = min(y1, lo + 64)
        y = np.arange(lo, hi)[:, None] + SAMPLE_Z - a[1]
        s = (x * v[1] - y * v[0]) / det
        t = (u[0] * y - u[1] * x) / det
        z = a[2] + s * u[2] + t * v[2]
        region = np.s_[lo:hi, x0:x1]
        visible = (s >= -1e-13) & (t >= -1e-13) & (s + t <= 1 + 1e-13) & (z < depth[region])
        depth[region][visible] = z[visible]
        if texture is None:
            ids[region][visible] = label
        elif visible.any():
            uv = chart[0] + s[visible, None] * (chart[1] - chart[0]) + t[visible, None] * (chart[2] - chart[0])
            # Stabilize texel-boundary ties after Blender float32 round trips.
            px = (uv * [1, -1] + [0, 1]) * texture.shape[0]
            idx = np.floor(px + 0.0005).clip(0, texture.shape[0] - 1).astype(int)
            ids[region][visible] = texture[idx[:, 1], idx[:, 0]]


def _parts(panel, index):
    return [f"wall_{index}"] + [
        f"window_{index}_{j}" for j, o in enumerate(panel["openings"]) if o["kind"] == "window"
    ]


def _projection(run, panel, meshes, index, offset, ppm):
    from dt_ai.geometry import facade
    from dt_ai.intake import transfer_review

    def render():
        return _render(panel, meshes, index, offset, ppm).tobytes()

    if run.cache is None:
        with run.stage("projection", panel["id"]):
            return _render(panel, meshes, index, offset, ppm)
    w, h = _canvas(panel, ppm)
    # The first mesh is the wall. Names reflect export order, not the projection.
    parts = [[meshes[n][k] for k in ("vertices", "triangles", "material_ids")] for n in _parts(panel, index)]
    inputs = [panel, ppm, offset.tolist(), parts]
    owners = (__file__, facade.__file__, transfer_review.__file__)
    raw = run.cached("projection", panel["id"], inputs, owners, render, binary=True)
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w)


def _render(panel, meshes, index, offset, ppm):
    width, height = _canvas(panel, ppm)
    ids = np.zeros((height, width), np.uint8)
    depth = np.full(ids.shape, np.inf)
    origin = np.asarray(panel["origin_m"]) - offset
    basis = axes(panel["outward"])
    names = _parts(panel, index)
    for name in names:
        m = meshes[name]
        points = np.asarray(m["vertices"])
        tris = np.asarray(m["triangles"])
        if (
            points.ndim != 2
            or points.shape[1] != 3
            or points.dtype.kind not in "iuf"
            or not np.isfinite(points).all()
        ):
            raise ValueError("invalid mesh vertices")
        if (
            tris.ndim != 2
            or tris.shape[1] != 3
            or tris.dtype.kind not in "iu"
            or np.any(tris < 0)
            or np.any(tris >= len(points))
        ):
            raise ValueError("invalid triangle indices")
        local = (points - origin) @ basis.T
        projected = local[:, [0, 2, 1]] * [ppm, ppm, 1]
        if not np.isfinite(projected).all():
            raise ValueError("invalid projection")
        for face, material in zip(tris, m["material_ids"], strict=True):
            tri = projected[face]
            if name == names[0]:
                # A rear skin can extend above the visible front profile.
                if np.max(abs(tri[:, 2])) > 1e-6:
                    continue
                label = 1
            else:
                label = 3 if material == 10 else 2
            _paint(ids, depth, tri, label)
    support, holes = _coverage(panel, (width, height), ppm)
    if not np.array_equal(ids != 0, support) or not np.array_equal(ids >= 2, holes):
        raise ValueError(f"{panel['id']}: mesh coverage disagrees with measured wall or openings")
    for op in panel["openings"]:
        if op["kind"] == "window" and not (ids[_bounds(op["rect_m"], ppm)] == 3).any():
            raise ValueError(f"{panel['id']}: no glass samples for {op['id']}")
    return ids[::-1]


def _save(path, values):
    Image.fromarray(values).save(path)
    return dict(file=path.name, sha256=_digest(path))


def capture(building, mesh, target, ppm, *, cache_dir=None, profile_run=False):
    run = BuildRun("facade-capture", target, cache_dir, profile_run)
    require_bound_write(building, mesh, outputs=run.outputs)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    model, panels, digest = _building(building)
    params = model["parameters"]
    mesh_hash = _digest(mesh)
    data = _read(mesh)
    if params.get("variant", "vpm") != "vpm" or data["source"] != "facade-review" or data["units"] != "m":
        raise ValueError("expected measured VPM facade and facade-review mesh")
    # The same wall outline can carry a different frame subdivision. Check
    # the complete deterministic build before pairing two input files.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    standard = ROOT / "library/windows/standard.json"
    standard_hash = _digest(standard)
    expected, _ = build(list(panels.values()), params, _read(standard), run=run)
    if data != expected:
        raise ValueError("mesh and building differ; regenerate the VPM pair")
    offset = np.array([number(x) for x in params.get("mesh_origin_m", [0, 0, 0])])
    if offset.shape != (3,):
        raise ValueError("expected mesh origin XYZ")
    meshes = _index(data["meshes"], "name")
    views = []
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        root = Path(folder) / "result"
        root.mkdir()
        for i, (key, panel) in enumerate(panels.items()):
            ids = _projection(run, panel, meshes, i, offset, ppm)
            views.append(
                dict(
                    panel=key,
                    camera=_camera(panel, ppm),
                    render=_save(root / f"{i}.png", _PALETTE[ids]),
                    glass=_save(root / f"{i}-glass.png", (ids == 3).astype(np.uint8) * 255),
                )
            )
        manifest = dict(
            schema="agr-elevations/1",
            building_sha256=digest,
            mesh_sha256=mesh_hash,
            standard_sha256=standard_hash,
            views=views,
        )
        (root / "views.json").write_text(json.dumps(manifest, allow_nan=False, indent=2), encoding="utf-8")
        if _digest(building) != digest or _digest(mesh) != mesh_hash or _digest(standard) != standard_hash:
            raise ValueError("inputs changed during capture")
        require_bound_write(building, mesh, outputs=run.outputs)
        run.finish(root)
        rename_new(root, target)
    return dict(status="captured", panels=len(views), delivery_passed=False)


def main(argv):
    parser = argparse.ArgumentParser(prog="agr facade-capture", description=__doc__)
    parser.add_argument("building", type=Path)
    parser.add_argument("mesh", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--px-per-m", type=int, required=True, dest="ppm")
    add_options(parser)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(capture(**vars(args))))
        return 0
    except (ImportError, OSError, ValueError, KeyError, IndexError, TypeError, OverflowError) as exc:
        print(f"facade-capture: {exc}", file=sys.stderr)
        return 2
