"""Pattern: new-case. Reversible diagonal flips on a copy of NPM Ground relief (#2431).

Input is mesh_to_dict JSON in world metres with one square atlas, before FBX
export. Supply only relief triangles (GND-08). This opt-in proposal never
moves a vertex, collapses a boundary or repacks a UV chart. An unrepairable
triangle anywhere withholds the entire candidate. No delivery verdict.
"""
from __future__ import annotations

from copy import deepcopy
import math

import numpy as np

from dt_ai.geometry.ground_cake import texel_density
from dt_ai.geometry.ground_texel import check_mesh, ground_arrays, require_relief_levels
from dt_ai.geometry.uv_phase import edge_uses
from dt_ai.ops.texel_density_readout import density_bands


def _arrays(mesh, tex_px):
    v, f, uv = ground_arrays(mesh, tex_px)
    required = {"verts", "faces", "mat", "slots", "uv"}
    if not required.issubset(mesh) or mesh.keys() - required - {"level", "report"}:
        raise ValueError("expected Ground mesh arrays without unsupported attributes")
    slots = mesh["slots"]
    if (not isinstance(slots, list) or not slots or not all(isinstance(s, str) and s.strip() for s in slots)
            or len(set(slots)) != len(slots)):
        raise ValueError("provide nonempty distinct Ground slots")
    for key in ("mat", "level"):
        if key in mesh:
            values = mesh[key]
            if not isinstance(values, list) or len(values) != len(f) or not all(type(i) is int for i in values):
                raise ValueError(f"expected one integer {key} per triangle")
    if not all(0 <= m < len(slots) for m in mesh["mat"]):
        raise ValueError("invalid Ground material index")
    return v, f, uv


def _measure(v, faces, uv, tex_px):
    p = v[faces]
    edges = np.roll(p, -1, axis=1) - p
    lengths = np.linalg.norm(edges, axis=2)
    shortest, longest = lengths.min(axis=1), lengths.max(axis=1)
    twice_area = np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1)
    td = texel_density(v, faces, uv, tex_px)
    band = density_bands()["NPM"]
    findings = {
        "slivers": np.flatnonzero((twice_area <= 0) | (twice_area < .003 * longest)).tolist(),
        "needles": np.flatnonzero((shortest < .03) & (longest > 200 * shortest)).tolist(),
        "texel": np.flatnonzero(~np.isfinite(td) | (td < band["min"]) | (td >= band["max"])).tolist(),
        "outside_atlas": np.flatnonzero(((uv < 0) | (uv > 1)).any(axis=(1, 2))).tolist(),
    }
    return {"ok": not any(findings.values()), **findings}


def _adjacency(faces):
    uses = edge_uses(faces)
    invalid = []
    for edge, rows in uses.items():
        if len(rows) == 2:
            (i, a, b), (j, c, d) = rows
            if (a - b) % 3 != (c - d) % 3 and faces[i, 3 - a - b] != faces[j, 3 - c - d]:
                continue
        if len(rows) != 1:
            invalid.append(list(edge))
    return uses, invalid


def _flip(v, f, uv, i, j, a, b, tex_px):
    """Return two triangles iff a planar convex pair has the same affine UV on both sides."""
    c, = set(f[i]) - {a, b}
    d, = set(f[j]) - {a, b}
    if c == d:
        return None
    mapping = dict(zip(f[i], uv[i]))
    for vertex, corner in zip(f[j], uv[j]):
        if vertex in mapping and not np.array_equal(mapping[vertex], corner):
            return None  # shared edge is a UV cut
        mapping[vertex] = corner

    # Evaluate the fourth point using the better conditioned original triangle.
    # This also works when one old triangle has an exactly collinear vertex.
    axis, left, right = v[[b, c, d]] - v[a]
    n1, n2 = np.cross(axis, left), np.cross(right, axis)
    if np.dot(n1, n2) < 0:
        return None
    ref, other = (c, d) if np.linalg.norm(n1) > np.linalg.norm(n2) else (d, c)
    basis = v[[b, ref]] - v[a]
    coeff, _, rank, _ = np.linalg.lstsq(basis.T, v[other] - v[a], rcond=None)
    if rank != 2 or np.linalg.norm(coeff @ basis - (v[other] - v[a])) > 1e-8:
        return None  # a real relief crease
    projected = mapping[a] + coeff @ (np.array([mapping[b], mapping[ref]]) - mapping[a])
    if np.linalg.norm(projected - mapping[other]) * tex_px > .001:
        return None  # a diagonal change would distort the mapping
    triangles = np.array([[a, d, c], [d, b, c]])
    p = v[triangles]
    normals = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    if not np.all(normals @ (n1 + n2) > 0):
        return None  # concave or folded
    corners = np.array([[mapping[idx] for idx in face] for face in triangles])
    if not _measure(v, triangles, corners, tex_px)["ok"]:
        return None
    return triangles, corners


def _outline(mesh, indices):
    """Directed boundary traces with exact UVs, material and layer for a two-face patch."""
    traces = {}
    for i in indices:
        face, corners = mesh["faces"][i], mesh["uv"][i]
        level = mesh["level"][i] if "level" in mesh else None
        for k, b in enumerate(face):
            a = face[k - 1]
            if (b, a) in traces:
                del traces[b, a]
            else:
                traces[a, b] = (corners[k - 1], corners[k], mesh["mat"][i], level)
    return traces


def repair_ground(mesh: dict, *, tex_px: int) -> dict:
    """Diagnose a mesh and return an independent copy only after a full recheck.

    Report face indices are zero based. Operations describe attempts, even
    when rolled back. Disjoint two-face patches only, with identical slot and
    level. A later invocation on a clean proposal is a no-op.
    """
    v, f, uv = _arrays(mesh, tex_px)
    require_relief_levels(mesh)
    mat, level = mesh["mat"], mesh.get("level", [0] * len(f))
    uses, invalid = _adjacency(f)
    before = _measure(v, f, uv, tex_px)
    before["invalid_edges"] = invalid
    before["ok"] &= not invalid
    operations, changed, added = [], set(), set()
    if not invalid:
        for i in sorted(set(before["slivers"] + before["needles"])):
            if i in changed:
                continue
            face = f[i].tolist()
            edges = zip(face, face[1:] + face[:1])
            for a, b in sorted(edges, key=lambda e: -math.dist(v[e[0]], v[e[1]])):
                pair = tuple(sorted((a, b)))
                rows = uses[pair]
                if len(rows) != 2:
                    continue
                j = next(row[0] for row in rows if row[0] != i)
                if j in changed or mat[i] != mat[j] or level[i] != level[j]:
                    continue
                target = tuple(sorted(set(face + f[j].tolist()) - set(pair)))
                if target in uses or target in added:
                    continue
                choice = _flip(v, f, uv, i, j, a, b, tex_px)
                if choice is None:
                    continue
                f[[i, j]], uv[[i, j]] = choice
                operations.append(dict(faces=[i, j], removed=list(pair), added=list(target)))
                changed.update((i, j))
                added.add(target)
                break
    del uses
    candidate = deepcopy(mesh)
    if operations:
        candidate.update(faces=f.tolist(), uv=uv.tolist())
        candidate.pop("report", None)  # old analysis is tied to the old triangulation
    # Re-read the JSON arrays and recompute, including untouched triangles.
    v2, f2, uv2 = _arrays(candidate, tex_px)
    after = _measure(v2, f2, uv2, tex_px)
    after["invalid_edges"] = _adjacency(f2)[1]
    after["texel_recheck"] = check_mesh(candidate, tex_px)["ok"]
    after["boundary_recheck"] = all(_outline(mesh, op["faces"]) == _outline(candidate, op["faces"])
                                    for op in operations)
    ok = after["ok"] = (after["ok"] and not after["invalid_edges"]
                        and after["texel_recheck"] and after["boundary_recheck"])
    return dict(status=("repaired" if operations else "clean") if ok else "review",
                before=before, after=after, operations=operations,
                rolled_back=bool(operations) and not ok, mesh=candidate if ok else None)
