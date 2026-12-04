"""New-case: observe Forma MAF silhouettes on a fixed raster and turns on a measured path."""

import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path

import numpy as np


def _numeric(value, low, high, label):
    if type(value) not in (float, int) or not low < value < high:
        raise ValueError(f"invalid {label}: {value!r}")
    return value


def silhouette(candidate, reference, threshold):
    """Compare two already registered, nonempty binary masks, without fitting either."""
    threshold = _numeric(threshold, 0, 1, "IoU threshold")
    a, b = np.asarray(candidate), np.asarray(reference)
    if (a.ndim != 2 or a.shape != b.shape or a.dtype != bool or b.dtype != bool
            or not a.any() or not b.any()):
        raise ValueError("silhouette requires two nonempty binary masks on the same grid")
    iou = float(np.count_nonzero(a & b) / np.count_nonzero(a | b))
    return {"status": "pass" if iou > threshold else "fail", "iou": iou, "threshold": threshold}


def rasterize(vertices, triangles, bounds, shape):
    """Pixel-centre triangle coverage, with rows increasing along projected V."""
    p, faces = np.asarray(vertices, dtype=float), np.asarray(triangles)
    box = np.asarray(bounds, dtype=float)
    if (p.ndim != 2 or p.shape[1:] != (2,) or not len(p) or not np.isfinite(p).all()
            or faces.ndim != 2 or faces.shape[1:] != (3,) or not len(faces)
            or faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(p)
            or any(len(set(face)) != 3 for face in faces)):
        raise ValueError("invalid projection geometry")
    if (box.shape != (4,) or not np.isfinite(box).all() or (box[:2] >= box[2:]).any()
            or len(shape) != 2 or any(type(n) is not int or not 1 <= n <= 2048 for n in shape)):
        raise ValueError("invalid projection grid")
    if (p < box[:2]).any() or (p > box[2:]).any():
        raise ValueError("projected geometry outside the fixed grid")
    size = np.array(shape[::-1])
    mask = np.zeros(shape, dtype=bool)
    scaled = (p - box[:2]) / (box[2:] - box[:2]) * size
    for tri in scaled[faces]:
        edges = np.roll(tri, -1, axis=0) - tri
        area = edges[0, 0] * edges[1, 1] - edges[0, 1] * edges[1, 0]
        if area == 0:
            continue  # edge-on face; it covers no pixel area
        left, bottom = np.maximum(np.floor(tri.min(axis=0)).astype(int), 0)
        right, top = np.minimum(np.ceil(tri.max(axis=0)).astype(int), size)
        x = np.arange(left, right)[None, :] + 0.5
        y = np.arange(bottom, top)[:, None] + 0.5
        inside = np.ones((top - bottom, right - left), dtype=bool)
        for (a, b), (u, v) in zip(tri, edges, strict=True):
            inside &= np.sign(area) * (u * (y - b) - v * (x - a)) >= 0
        mask[bottom:top, left:right] |= inside
    return mask


def _turns(points):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1:] != (3,) or len(p) < 3 or not np.isfinite(p).all():
        raise ValueError("bend needs at least three finite 3D points")
    edges = np.diff(p, axis=0)
    lengths = np.linalg.norm(edges, axis=1)
    if not np.isfinite(lengths).all() or (lengths <= 0).any():
        raise ValueError("invalid bend segment length")
    edges /= lengths[:, None]
    return [math.degrees(math.atan2(math.hypot(*cross), dot)) for cross, dot in zip(
        np.cross(edges[:-1], edges[1:]), np.sum(edges[:-1] * edges[1:], axis=1), strict=True,
    )]


def bend(points, threshold):
    """Measure the largest change of chord direction on an ordered bend witness."""
    threshold = _numeric(threshold, 0, 180, "bend threshold")
    angles = _turns(points)
    maximum = max(angles)
    if maximum <= 1e-9:
        raise ValueError("witness does not measure a bend")
    # Floating-point noise at the boundary must not turn equality into a pass.
    passed = maximum < threshold and not math.isclose(maximum, threshold, abs_tol=1e-9, rel_tol=0)
    return {"status": "pass" if passed else "fail", "max_turn_deg": maximum,
            "segments": len(angles) + 1, "threshold_deg": threshold}


def registered_view(vertices, faces, view, reference, threshold):
    """Measure a source-registered orthographic view with no candidate fitting."""
    axes = np.array([view['u'], view['v']], dtype=float)
    if axes.shape != (2, 3) or not np.allclose(axes @ axes.T, np.eye(2), rtol=0, atol=1e-8):
        raise ValueError('view axes must be orthonormal')
    p, mask = np.asarray(vertices, dtype=float), np.asarray(reference)
    if p.ndim != 2 or p.shape[1:] != (3,) or not np.isfinite(p).all() or mask.ndim != 2:
        raise ValueError('invalid registered view input')
    return silhouette(rasterize(p @ axes.T, faces, view['bounds'], mask.shape), mask, threshold)


def _mesh_graph(vertices, faces):
    p, f = np.asarray(vertices, dtype=float), np.asarray(faces)
    if (p.ndim != 2 or p.shape[1:] != (3,) or not np.isfinite(p).all()
            or f.ndim != 2 or f.shape[1:] != (3,) or not len(f) or f.dtype.kind not in 'iu'
            or f.min() < 0 or f.max() >= len(p) or any(len(set(face)) != 3 for face in f)):
        raise ValueError('invalid bend mesh')
    mesh = defaultdict(set)
    for a, b, c in f:
        mesh[a].update((b, c))
        mesh[b].update((a, c))
        mesh[c].update((a, b))
    return p, mesh


def _index_list(indices, count):
    return (isinstance(indices, list) and len(indices) >= 3
            and all(type(i) is int and 0 <= i < count for i in indices)
            and len(set(indices)) == len(indices))


def _complete_bend(points, threshold, min_sweep_deg):
    minimum = _numeric(min_sweep_deg, 0, 360, 'minimum bend sweep')
    total = sum(_turns(points))
    if total < minimum:
        raise ValueError(f'bend witness does not cover the complete span: {total:.6g} < {minimum:.6g}')
    return dict(bend(points, threshold), total_turn_deg=total)


def mesh_bend(vertices, faces, indices, threshold, min_sweep_deg):
    """Check a source-selected longitudinal mesh edge chain through a bend."""
    p, mesh = _mesh_graph(vertices, faces)
    if not _index_list(indices, len(p)):
        raise ValueError('invalid bend witness vertices')
    for a, b in zip(indices, indices[1:]):
        if b not in mesh[a]:
            raise ValueError(f'bend witness missing mesh edge {a}:{b}')
    return _complete_bend(p[indices], threshold, min_sweep_deg)


def mesh_ring_bend(vertices, faces, rings, threshold, min_sweep_deg):
    """Measure a sweep on consecutive sections; radial polygon count is independent."""
    p, mesh = _mesh_graph(vertices, faces)
    if (not isinstance(rings, list) or len(rings) < 3 or any(
            not _index_list(ring, len(p)) or len(ring) != len(rings[0]) for ring in rings)):
        raise ValueError('invalid bend rings')
    ring_sets = [set(r) for r in rings]
    if len(set.union(*ring_sets)) != sum(map(len, rings)):
        raise ValueError('invalid bend rings: repeated vertex')
    centers = []
    for i, ring in enumerate(ring_sets):
        start = next(iter(ring))
        visited, todo = {start}, [start]
        while todo:
            more = (mesh[todo.pop()] & ring) - visited
            visited.update(more)
            todo.extend(more)
        if visited != ring or any(len(mesh[v] & ring) < 2 for v in ring):
            raise ValueError(f'invalid bend ring {i}: incomplete section')
        if i and (any(not mesh[v] & ring for v in ring_sets[i-1])
                  or any(not mesh[v] & ring_sets[i-1] for v in ring)):
            raise ValueError(f'bend rings {i-1}:{i} are not adjacent')
        points = p[rings[i]]
        center = points.mean(axis=0)
        scale, planar, residual = np.linalg.svd(points - center, compute_uv=False)
        if planar <= 1e-8 or residual > max(1e-6, scale * 1e-4):
            raise ValueError(f'invalid bend ring {i}: nonplanar or degenerate')
        centers.append(center)
    return _complete_bend(centers, threshold, min_sweep_deg)


def _bound_bytes(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f'stale or unbound evidence: {path}')
    return data


def observe(bundle, spec_path):
    """Read only; compare actual FBX arrays to an independently prepared source witness."""
    from PIL import Image
    from tools.blender.forma_maf_handoff import strict_json

    spec = strict_json(spec_path.read_bytes())
    if set(spec) != {'schema', 'source_ref', 'fbx_sha256', 'views', 'bends', 'no_bends_reason'} or (
            spec['schema'] != 'forma-maf-observe/1' or not spec['source_ref'].strip() or not spec['views']
            or type(spec['views']) is not dict or type(spec['bends']) is not dict
            or bool(spec['bends']) == bool(spec['no_bends_reason'].strip())):
        raise ValueError('expected source reference, views, and either bend witnesses or a no-bends reason')
    receipt = strict_json((bundle / 'report.json').read_bytes())
    if receipt['status'] != 'pass' or spec['fbx_sha256'] != receipt['fbx_sha256']:
        raise ValueError('stale or non-passing handoff receipt')
    _bound_bytes(bundle / 'model.fbx', receipt['fbx_sha256'])
    archive = _bound_bytes(bundle / 'readback.npz', receipt['readback_sha256'])
    with np.load(BytesIO(archive), allow_pickle=False) as readback:
        vertices, faces = readback['vertices'], readback['faces']
    if len(faces) != receipt['readback']['triangles']:
        raise ValueError('FBX geometry receipt triangle mismatch')
    views, bends = {}, {}
    for name, row in spec['views'].items():
        if not name.strip() or set(row) != {'path', 'sha256', 'u', 'v', 'bounds', 'threshold'}:
            raise ValueError(f'invalid registered view {name!r}')
        data = _bound_bytes(spec_path.parent / row['path'], row['sha256'])
        with Image.open(BytesIO(data), formats=['PNG']) as image:
            if image.mode != '1' or max(image.size) > 2048:
                raise ValueError(f'view {name}: expected a 1-bit PNG, up to 2048 px per axis')
            mask = np.asarray(image)[::-1]  # PNG top-left vs positive V
        views[name] = registered_view(vertices, faces, row, mask, row['threshold'])
    for name, row in spec['bends'].items():
        witness = set(row) - {'threshold_deg', 'min_sweep_deg'}
        if not name.strip() or witness not in ({'vertices'}, {'rings'}) or len(row) != 3:
            raise ValueError(f'invalid bend witness: {name!r}')
        check, key = (mesh_ring_bend, 'rings') if witness == {'rings'} else (mesh_bend, 'vertices')
        bends[name] = check(vertices, faces, row[key], row['threshold_deg'], row['min_sweep_deg'])
    passed = all(result['status'] == 'pass' for result in (*views.values(), *bends.values()))
    return {'status': 'pass' if passed else 'fail', 'mode': 'observe', 'source_ref': spec['source_ref'],
            'fbx_sha256': spec['fbx_sha256'], 'views': views, 'bends': bends,
            'no_bends_reason': spec['no_bends_reason']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('handoff_bundle', type=Path)
    parser.add_argument('reference_manifest', type=Path)
    args = parser.parse_args()
    try:
        result = observe(args.handoff_bundle, args.reference_manifest)
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(2, f'forma-maf-observe: {exc}\n')
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result['status'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
