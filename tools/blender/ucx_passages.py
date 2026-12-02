"""new-case: OBSERVE covered through-space sampled in horizontal sections (#2047, #2052).

Reuse #2047's mid-cell grid and opposite-ray test. This is a geometry proxy, not a
walkability proof: apertures/open surfaces can let rays through; small or curved
passages can be missed. Volumes are estimates of sampled cells, not Boolean solids.
"""
import math

from mathutils import Vector
from mathutils.bvhtree import BVHTree

STEP_M = 0.5
HEIGHT_M = 5.0
MAX_SAMPLES = 1_000_000
UP = Vector((0, 0, 1))
DIRECTIONS = [Vector((math.cos(k * math.pi / 4), math.sin(k * math.pi / 4), 0)) for k in range(8)]


def _geometry(objects):
    verts, tris = [], []
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        offset = len(verts)
        verts.extend(obj.matrix_world @ v.co for v in mesh.vertices)
        tris.extend(tuple(i + offset for i in tri.vertices) for tri in mesh.loop_triangles)
    return verts, tris


def _bounds(verts):
    return tuple(tuple(fn(p[i] for p in verts) for i in range(3)) for fn in (min, max))


def _shell_reason(verts, tris, audit):
    """Check edge closure on the same coordinates as the ray tree, without a convexity test."""
    if not tris:
        return "empty"
    if not all(math.isfinite(c) for v in verts for c in v):
        return "non-finite coordinates"
    if audit.degenerate_triangles(verts, tris, area_tol=0.0):
        return "degenerate triangles"

    # FBX can split vertices per face. Identify exact coincidences without snapping
    # a real gap shut for validation when the ray tree still sees the gap.
    ids = {}
    remap = [ids.setdefault(tuple(v), i) for i, v in enumerate(verts)]
    faces = [tuple(sorted(remap[i] for i in tri)) for tri in tris]
    if len(set(faces)) != len(faces):
        return "duplicate triangles"
    if not audit.is_closed(faces):
        return "open"
    return None


def _inside(point, tree, hi_z):
    """Odd upward surface crossings; independent of imported triangle winding."""
    origin = point.copy()
    crossings = 0
    while origin.z <= hi_z:
        hit, _, _, _ = tree.ray_cast(origin, UP)
        if hit is None:
            break
        crossings += 1
        # Advance past the hit, including at float32 storage precision in the local frame.
        origin.z = hit.z + max(1e-5, 2e-7 * abs(hit.z))
    return crossings % 2 == 1


def _summarize(cells, origin):
    """Join face-neighbours in each section and across consecutive sections (6-connectivity)."""
    passages = []
    remaining = set(cells)
    for seed in cells:
        if seed not in remaining:
            continue
        remaining.remove(seed)
        stack = [seed]
        count = blocked = 0
        lo, hi = list(seed), list(seed)
        while stack:
            cell = stack.pop()
            count += 1
            blocked += cells[cell]
            x, y, z = cell
            for neighbour in ((x-1, y, z), (x+1, y, z), (x, y-1, z), (x, y+1, z), (x, y, z-1), (x, y, z+1)):
                if neighbour in remaining:
                    remaining.remove(neighbour)
                    stack.append(neighbour)
            for i, value in enumerate(cell):
                lo[i], hi[i] = min(lo[i], value), max(hi[i], value)
        passages.append({"id": len(passages) + 1, "volume_m3": count * STEP_M**3,
                         "blocked_m3": blocked * STEP_M**3, "blocked_share": blocked / count,
                         "bounds_m": [[origin[i] + STEP_M * bound[i] for i in range(3)]
                                      for bound in (lo, [n + 1 for n in hi])]})
    return passages


def _shell_faces(verts, tris):
    """Group a closed object's triangles into shells by exact shared edges.

    `_shell_reason` has already proved every edge has exactly two triangles (split FBX
    vertices matched by exact coordinates), so each shell is closed on its own and parity
    is counted per shell: overlapping shells of one object block their union (#2213).
    """
    vertex_ids = {}
    remap = [vertex_ids.setdefault(tuple(v), i) for i, v in enumerate(verts)]
    parents = list(range(len(tris)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    edges = {}
    for i, tri in enumerate(tris):
        a, b, c = (remap[v] for v in tri)
        for edge in ((min(a, b), max(a, b)), (min(b, c), max(b, c)), (min(c, a), max(c, a))):
            other = edges.setdefault(edge, i)
            if other != i:
                parents[root(i)] = root(other)

    shells = {}
    for i, tri in enumerate(tris):
        shells.setdefault(root(i), []).append(tri)
    return shells.values()


def _shell_tree(verts, faces):
    indices = {}
    local = [tuple(indices.setdefault(v, len(indices)) for v in tri) for tri in faces]
    points = [verts[v] for v in indices]
    return (*_bounds(points), BVHTree.FromPolygons(points, local, all_triangles=True))


def observe(objects, *, audit):
    """Estimate the blocked union over sampled passage cells, regardless of the UCX verdict."""
    render, collisions = [], []
    for obj in objects:
        (collisions if obj.name.upper().startswith("UCX_") else render).append(obj)
    verts, tris = _geometry(render)
    if not tris:
        return {"status": "not_measured", "reason": "no render triangles"}
    lo, hi = _bounds(verts)
    nx, ny = (int((hi[i] - lo[i]) / STEP_M) + 1 for i in (0, 1))
    nz = int(HEIGHT_M / STEP_M)
    if nx * ny * nz > MAX_SAMPLES:
        return {"status": "not_measured", "reason": "horizontal section sample budget exceeded",
                "grid": [nx, ny, nz], "max_samples": MAX_SAMPLES}

    anchor = Vector(lo)
    shells, rejected = [], []
    for obj in collisions:
        vertices, faces = _geometry([obj])
        local = [v - anchor for v in vertices]
        reason = _shell_reason(local, faces, audit)
        if reason is not None:
            rejected.append({"name": obj.name, "reason": reason})
        else:
            shells.extend((local, shell) for shell in _shell_faces(local, faces))
    if rejected:
        return {"status": "not_measured", "reason": "invalid UCX shells",
                "rejected_ucx": sorted(rejected, key=lambda item: item["name"])}

    model = BVHTree.FromPolygons([v - anchor for v in verts], tris, all_triangles=True)
    pieces = [_shell_tree(local, faces) for local, faces in shells]

    cells = {}
    for k in range(nz):
        z = (k + 0.5) * STEP_M
        active = [(lo, hi, bvh) for lo, hi, bvh in pieces if lo[2] <= z <= hi[2]]
        for i in range(nx):
            x = (i + 0.5) * STEP_M
            column = [(lo, hi, bvh) for lo, hi, bvh in active if lo[0] <= x <= hi[0]]
            for j in range(ny):
                y = (j + 0.5) * STEP_M
                point = Vector((x, y, z))
                if model.ray_cast(point, UP)[0] is None:
                    continue
                if not any(model.ray_cast(point, DIRECTIONS[d])[0] is None
                           and model.ray_cast(point, DIRECTIONS[d+4])[0] is None for d in range(4)):
                    continue
                cells[i, j, k] = any(lo[1] <= y <= hi[1] and _inside(point, bvh, hi[2])
                                     for lo, hi, bvh in column)
    return {"status": "observed", "step_m": STEP_M, "band_m": [lo[2], lo[2] + HEIGHT_M],
            "grid": [nx, ny, nz], "passages": _summarize(cells, lo)}
