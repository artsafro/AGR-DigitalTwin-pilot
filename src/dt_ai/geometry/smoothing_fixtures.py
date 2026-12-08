"""new-case: synthetic smoothing fixtures (arch, cylinder, chamfered box) shared by tests and the Blender tool (#2252).

Each builder returns (verts, faces) in metres; faces are CCW quads/n-gons unless triangulate=True.
"""
from __future__ import annotations

import math

from dt_ai.geometry.smoothing_rule import edge_key

CHAMFER_BOX = [(0.0, 0.0), (1.0, 0.0), (1.0, 0.8), (0.8, 1.0), (0.0, 1.0)]


def triangulate(faces):
    out = []
    for f in faces:
        out.extend((f[0], f[k], f[k + 1]) for k in range(1, len(f) - 1))
    return out


def extrude_profile(profile, depth=1.0, tri=False):
    """Closed CCW 2D profile (x, z) extruded along +y, with n-gon caps."""
    verts = [(x, 0.0, z) for x, z in profile] + [(x, depth, z) for x, z in profile]
    n = len(profile)
    faces: list[tuple[int, ...]] = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    faces.append(tuple(reversed(range(n))))
    faces.append(tuple(range(n, 2 * n)))
    return verts, (triangulate(faces) if tri else faces)


def cylinder(segments=8, radius=0.05, height=1.0, tri=False):
    prof = [(radius * math.cos(2 * math.pi * k / segments), radius * math.sin(2 * math.pi * k / segments))
            for k in range(segments)]
    return extrude_profile(prof, height, tri)


def chamfer_box(tri=False):
    return extrude_profile(CHAMFER_BOX, 1.0, tri)


def arch(segments=5, radius=1.0, thick=0.1, depth=0.1, tri=False):
    """Rectangular-section arch over 180 deg with straight tangent legs.

    Returns (verts, faces, inside): `inside` holds the edge keys across the curved outer/inner strips
    (the edges that must be smooth)."""
    centre = [((1.0, 0.0), (1.0, 0.0)), ((1.0, 1.0), (1.0, 0.0))]
    for k in range(1, segments):
        t = math.pi * k / segments
        centre.append(((radius * math.cos(t), 1.0 + radius * math.sin(t)), (math.cos(t), math.sin(t))))
    centre += [((-1.0, 1.0), (-1.0, 0.0)), ((-1.0, 0.0), (-1.0, 0.0))]
    verts, rings = [], {}
    for name, off, y in (("o0", thick / 2, 0.0), ("i0", -thick / 2, 0.0), ("o1", thick / 2, depth),
                         ("i1", -thick / 2, depth)):
        rings[name] = []
        for (x, z), (nx, nz) in centre:
            rings[name].append(len(verts))
            verts.append((x + nx * off, y, z + nz * off))
    faces = []
    for ra, rb in (("o1", "o0"), ("i0", "i1"), ("o0", "i0"), ("i1", "o1")):
        a, b = rings[ra], rings[rb]
        faces.extend((a[i], a[i + 1], b[i + 1], b[i]) for i in range(len(a) - 1))
    for end in (0, -1):
        q = (rings["o0"][end], rings["i0"][end], rings["i1"][end], rings["o1"][end])
        faces.append(q if end == 0 else tuple(reversed(q)))
    inside = set()
    for a, b in (("o0", "o1"), ("i0", "i1")):
        inside |= {edge_key(rings[a][i], rings[b][i]) for i in range(1, len(rings[a]) - 1)}
    return verts, (triangulate(faces) if tri else faces), inside


FIXTURES = {
    "fx_arch5": lambda: arch(5)[:2],
    "fx_cyl8": lambda: cylinder(8),
    "fx_chamfer_box": lambda: chamfer_box(),
}
