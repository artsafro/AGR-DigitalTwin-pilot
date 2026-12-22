"""Pattern: new-case. Reconstruct split render meshes for comparison in memory."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
from itertools import product

import numpy as np
import shapely as sh

from dt_ai.core.io import digest, json_bytes
from dt_ai.geometry import facade_system
from dt_ai.geometry.spatial_match import MAX_NEIGHBOURS

MAX_MEMBERS = 64


def _frame(part):
    if part.aperture:
        basis, depth = part.aperture
        origin = part.points[0]
        high = (part.points[2] - origin) @ basis.T
        high[1] = depth
        bounds = np.vstack([part.points, part.points + depth * basis[1]])
        return origin, basis, high, bounds.min(0), bounds.max(0)
    low, high = part.bounds
    return low, np.eye(3), high - low, low, high


def _merge(ref, members):
    points, faces, materials = [], [], []
    offset = 0
    for part in members:
        points.append(part.points)
        faces.extend([[offset + i for i in face] for face in part.faces])
        materials.extend(part.materials)
        offset += len(part.points)
    kinds = {part.kind for part in members}
    kind = next(iter(kinds)) if len(kinds) == 1 else "unclassified"
    return replace(ref, kind=kind, points=np.vstack(points), faces=faces, materials=materials, aperture=None)


def _face_keys(part, indices):
    keys = Counter()
    for face, material in zip(part.faces, part.materials, strict=True):
        ring = tuple(indices[i] for i in face)
        if len(set(ring)) != len(face):
            return None
        keys[material, min(ring[j:] + ring[:j] for j in range(len(ring)))] += 1
    return keys


def _patch(faces, points, plane_tol=1e-9):
    """Oriented perimeter of two triangles meeting along one planar diagonal."""
    if len(faces) != 2:
        return None
    (material, a), (other, b) = faces
    if material != other or len(a) != 3 or len(b) != 3 or len(set(a+b)) != 4:
        return None
    edges = {(i, j) for ring in (a, b) for i, j in zip(ring, ring[1:] + ring[:1])}
    perimeter = {(i, j) for i, j in edges if (j, i) not in edges}
    if len(edges) != 6 or len(perimeter) != 4:
        return None
    xyz = points[list(a)]
    normal = np.cross(xyz[1]-xyz[0], xyz[2]-xyz[0])
    axis = abs(normal).argmax()
    fourth, = set(b) - set(a)
    if abs((points[fourth]-xyz[0]) @ normal) > plane_tol * np.linalg.norm(normal):
        return None
    # All four vertices must be distinct convex corners. Both triangulations
    # must cover the convex patch once and have identical directed perimeters.
    xy = np.delete(points, axis, axis=1)
    hull = sh.MultiPoint(xy[list(set(a+b))]).convex_hull
    if hull.geom_type != "Polygon" or len(hull.exterior.coords) != 5:
        return None
    if not (sh.Polygon(xy[list(a)]) | sh.Polygon(xy[list(b)])).equals(hull):
        return None
    return material, perimeter


def _area_vector(ring):
    relative = ring[1:] - ring[0]
    return np.cross(relative[:-1], relative[1:]).sum(axis=0)


def _proof(ref, part, epsilon):
    """Map candidate vertices to unique world points for proof only, without moving the geometry."""
    if len(ref.faces) != len(part.faces):
        return None
    points, indices = np.unique(ref.points, axis=0, return_inverse=True)
    def cell(xyz):
        return tuple(np.floor(xyz / epsilon))

    bins = defaultdict(list)
    for i, point in enumerate(points):
        bins[cell(point)].append(i)
    matched = []
    for point in part.points:
        x, y, z = cell(point)
        match = None
        for dx, dy, dz in product((-1, 0, 1), repeat=3):
            nearby = bins.get((x+dx, y+dy, z+dz), ())
            if len(nearby) > MAX_MEMBERS:
                return None
            for i in nearby:
                if np.max(abs(points[i] - point)) <= epsilon:
                    if match is not None:
                        return None
                    match = i
        if match is None:
            return None
        matched.append(match)
    # A vertex match alone can hide a seam or invert a very narrow triangle.
    if len(set(matched)) != len(points):
        return None
    actual = np.empty_like(points)
    actual[matched] = part.points
    if not np.array_equal(actual[matched], part.points):
        return None
    for face in part.faces:
        ring = [matched[i] for i in face]
        original, moved = points[ring], actual[ring]
        if _area_vector(original) @ _area_vector(moved) <= 0:
            return None
    before = _face_keys(ref, indices.reshape(-1))
    after = _face_keys(part, matched)
    if not before or not after:
        return None
    if before == after:
        return "same-faces"
    old = _patch(list((before-after).elements()), points)
    changed = list((after-before).elements())
    if old is not None and old == _patch(changed, points) == _patch(changed, actual, epsilon):
        return "planar-diagonal"
    return None


def collect(reference, candidate, tolerance, facade_depth_mm=0, *, contacts=None):
    """Only propose groups with unique ownership and a complete outer extent."""
    names = sorted(candidate)
    tree = sh.STRtree([sh.Point(candidate[k].bounds.mean(0)[:2]) for k in names])
    systems = {k: h for k, p in reference.items() if (h := facade_system.frame(p, facade_depth_mm / 1000))}
    headers = {k: systems.get(k) or _frame(p) for k, p in reference.items()}
    owners = defaultdict(list)
    pad = min(.01, tolerance / 1000) + 1e-9
    budget = 32 * (len(names) + len(reference))
    for key, (origin, basis, high, low_xyz, high_xyz) in headers.items():
        region = sh.box(*(low_xyz[:2]-pad), *(high_xyz[:2]+pad))
        nearby = tree.query(region)
        budget -= len(nearby)
        if len(nearby) > MAX_NEIGHBOURS or budget < 0:
            return candidate, {}, "crowded"
        for index in nearby:
            name = names[index]
            part = candidate[name]
            if part.aperture:
                continue
            local = (part.points - origin) @ basis.T
            if key in systems and (local[:, 1].min() < -1e-9 or local[:, 1].max() > high[1]+1e-9):
                continue
            if (local >= -pad).all() and (local <= high + pad).all():
                owners[name].append(key)
                # Revision safety must include ambiguous and over-limit sets even
                # if no group can be proven or one complete mesh is present.
                if contacts is not None and name != key:
                    contacts.update((name, key))

    buckets = defaultdict(list)
    disputed = set()
    for name, keys in owners.items():
        # A measured opening is more specific than the wall that contains it.
        openings = [k for k in keys if reference[k].aperture]
        choices = openings or keys
        if len(choices) == 1:
            buckets[choices[0]].append(name)
        else:
            disputed.update(choices)

    result = candidate.copy()
    groups = {}
    for key, ids in sorted(buckets.items()):
        if key in disputed or not 2 <= len(ids) <= MAX_MEMBERS:
            continue
        ref = reference[key]
        ids.sort()
        members = [candidate[name] for name in ids]
        merged = _merge(ref, members)
        origin, basis, high, _, _ = headers[key]
        local = (merged.points - origin) @ basis.T
        axes = [0, 2] if ref.aperture or key in systems else [0, 1, 2]
        if (np.max(abs(local.min(0)[axes])) > pad or np.max(abs((local.max(0)-high)[axes])) > pad):
            continue
        group_id = "assembly-" + digest(json_bytes(ids))
        if group_id in candidate:
            raise ValueError("assembly key collides with a candidate ID")
        if ref.aperture:
            method = "opening-envelope"
        else:
            epsilon = min(1e-5, pad)
            if any(_proof(ref, candidate[name], epsilon) for name in ids):
                # Retain an existing whole part and show the additional meshes independently.
                continue
            method = _proof(ref, merged, epsilon) or "unverified-faces"
        evidence = {}
        if key in systems and method == "unverified-faces":
            metrics = facade_system.elevation(ref, members, systems[key])
            if not metrics:
                continue
            evidence["elevation"] = metrics
            # Pair the host for review only. Keep the original member types.
            method = "facade-elevation"
            merged = replace(merged, kind=ref.kind)
        for name in ids:
            del result[name]
        result[group_id] = merged
        groups[group_id] = dict(reference_id=key, member_ids=ids, method=method,
                                member_kinds=[candidate[name].kind for name in ids], **evidence)
    return result, groups, "examined"
