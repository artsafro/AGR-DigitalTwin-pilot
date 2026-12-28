"""Triangle soup of a mesh dump (tools/source/measure_spec_blender.py) in the object system.

One array set for every mesh of the dump: welded vertices, triangles, material id per triangle
(slot index + 1 = 3ds Max material id), the source polygon sizes when the dump has them, and the
LEVEL_<name> helpers. Pure numpy; never run in Blender.
"""
from dataclasses import dataclass

import numpy as np

LEVEL_PREFIX = "LEVEL_"
COLLISION_PREFIX = "UCX_"  # collision hulls (reg p.36, docs/domain/geometry.md) are no render geometry


@dataclass
class Soup:
    vertices: np.ndarray        # (n, 3) float, object system
    triangles: np.ndarray       # (m, 3) int into vertices
    material_ids: np.ndarray    # (m,) int
    polygon_sizes: np.ndarray | None  # vertex count of every source polygon; None = absent or inconsistent
    levels: dict[str, float]    # LEVEL_<name> helper elevations, object system
    collisions: int = 0         # UCX_ meshes left out
    mesh_names: tuple = ()      # the dump's render mesh names, in order
    mesh_index: np.ndarray | None = None   # (m,) the mesh each triangle comes from (into mesh_names)

    def corners(self) -> np.ndarray:
        """(m, 3, 3) corner points of every triangle."""
        return self.vertices[self.triangles]


def _apply(m: np.ndarray, points) -> np.ndarray:
    p = np.asarray(points, dtype=float).reshape(-1, 3)
    return p @ m[:3, :3].T + m[:3, 3]


def from_dump(dump: dict, to_object=None) -> Soup:
    """Render meshes of a dump (UCX_ collisions left out); to_object: 4x4 matrix from the dump's frame.
    Polygon sizes count only when every mesh has them and they add up to its triangles."""
    m = np.eye(4) if to_object is None else np.asarray(to_object, dtype=float)
    verts, tris, mids, sizes, owner = [], [], [], [], []
    render = [x for x in dump["meshes"] if not x["name"].startswith(COLLISION_PREFIX)]
    has_sizes = all("polygon_sizes" in mesh and len(mesh["triangles"]) ==
                    sum(max(int(k) - 2, 0) for k in mesh["polygon_sizes"]) for mesh in render)
    base = 0
    for mesh in render:
        v = _apply(m, mesh["vertices"])
        t = np.asarray(mesh["triangles"], dtype=int).reshape(-1, 3)
        verts.append(v)
        tris.append(t + base)
        mids.append(np.asarray(mesh.get("material_ids", [0] * len(t)), dtype=int))
        owner.append(np.full(len(t), len(owner), dtype=int))
        if has_sizes:
            sizes.append(np.asarray(mesh["polygon_sizes"], dtype=int))
        base += len(v)
    levels = {h["name"][len(LEVEL_PREFIX):]: float(_apply(m, h["location"])[0, 2])
              for h in dump.get("helpers", []) if h["name"].startswith(LEVEL_PREFIX)}
    cat = lambda parts, shape, dtype: np.concatenate(parts) if parts else np.zeros(shape, dtype)  # noqa: E731
    return Soup(cat(verts, (0, 3), float), cat(tris, (0, 3), int), cat(mids, (0,), int),
                cat(sizes, (0,), int) if has_sizes else None, levels, len(dump["meshes"]) - len(render),
                tuple(m["name"] for m in render), cat(owner, (0,), int))


WELD_EPS_M = 1e-9  # exactly weld_m apart is welded despite floating-point arithmetic (inclusive, as the engine)


def weld(vertices: np.ndarray, weld_m: float) -> np.ndarray:
    """Vertex -> welded id (0..k-1), across meshes: a distance weld, as the engine welds (spec weld_m, issue #101).
    Positions are taken in lexicographic order; a position no group has taken starts a group and takes every free
    position within weld_m (Euclidean, inclusive) of it. So vertices within weld_m of a group's first are one and
    no vertex is welded further than weld_m from its group's first, wherever the mesh lies (no grid)."""
    v = np.asarray(vertices, dtype=float).reshape(-1, 3)
    if len(v) == 0:
        return np.zeros(0, dtype=int)
    pts, back = np.unique(v, axis=0, return_inverse=True)   # sorted lexicographically
    back = back.reshape(-1)
    reach = weld_m + WELD_EPS_M
    first, second = _pairs_within(pts, reach)
    rep = np.arange(len(pts))
    if len(first):
        taken = np.zeros(len(pts), dtype=bool)
        order = np.argsort(first, kind="stable")
        first, second = first[order], second[order]
        starts = np.searchsorted(first, np.arange(len(pts)))
        ends = np.searchsorted(first, np.arange(len(pts)), side="right")
        for i in np.unique(first):
            if taken[i]:
                continue
            near = second[starts[i]:ends[i]]
            near = near[~taken[near]]
            rep[near] = i
            taken[near] = True
    _, ids = np.unique(rep, return_inverse=True)
    return ids.reshape(-1)[back]


def _pairs_within(pts: np.ndarray, reach: float) -> tuple[np.ndarray, np.ndarray]:
    """Index pairs (i < j) of distinct points at most reach apart, through a grid of reach-sized cells (a pair
    lies in one cell or two neighbouring ones)."""
    keys = np.floor(pts / reach).astype(np.int64)
    keys -= keys.min(axis=0) - 1                         # >= 1, so a neighbour offset never goes negative
    span = keys.max(axis=0) + 2
    code = (keys[:, 0] * span[1] + keys[:, 1]) * span[2] + keys[:, 2]
    order = np.argsort(code, kind="stable")
    sorted_code = code[order]
    cells, start, count = np.unique(sorted_code, return_index=True, return_counts=True)
    firsts, seconds = [], []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                target = code + (dx * span[1] + dy) * span[2] + dz
                c = np.searchsorted(cells, target)
                hit = (c < len(cells)) & (cells[np.minimum(c, len(cells) - 1)] == target)
                i_hit, c_hit = np.nonzero(hit)[0], c[hit]
                for k in range(int(count.max())):
                    ok = count[c_hit] > k
                    i, j = i_hit[ok], order[start[c_hit[ok]] + k]
                    keep = (i < j) & (np.linalg.norm(pts[i] - pts[j], axis=1) <= reach)
                    firsts.append(i[keep])
                    seconds.append(j[keep])
    return np.concatenate(firsts), np.concatenate(seconds)


def edge_uses(triangles: np.ndarray, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Undirected welded edges, how many triangles use each, and the edge index of every triangle side."""
    t = ids[triangles]
    e = np.sort(np.stack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]], axis=1).reshape(-1, 2), axis=1)
    edges, inverse, counts = np.unique(e, axis=0, return_inverse=True, return_counts=True)
    return edges, counts, inverse.reshape(-1, 3)


def parts(triangles: np.ndarray, ids: np.ndarray) -> np.ndarray:
    """Connected part of every triangle through shared welded vertices (union-find)."""
    parent = np.arange(int(ids.max()) + 1 if len(ids) else 0)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b, c in ids[triangles]:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    return np.array([find(a) for a in ids[triangles[:, 0]]], dtype=int)


def assign_material_ids(dump: dict, table: dict) -> dict:
    """A copy of a dump whose material ids come from an object's materials table (jobs/<object>/materials.json,
    K01, user 2026-10-11 [D053]): a mesh named in table["meshes"] takes that id; otherwise every triangle takes the id
    of its UDIM tile (`udim_tiles` of the dump; finishes as tiles, not slots); a tile the table does not name is
    0, unassigned. A source whose finishes are material slots (3ds Max sub-material ids) uses table["slots"]
    {slot: id} instead (an unlisted slot is 0), and table["glass_slots"] [slot, ...] moves the triangles of those
    slots into a mesh "<name>_glass" of id table["glass_id"] (0 when absent), so the extractor finds glass by
    mesh name. A mesh with neither tiles nor a slot table keeps its slot ids."""
    tiles = {int(f["udim"]): int(f["id"]) for f in table.get("finishes", {}).values()}
    by_mesh = {k: int(v) for k, v in table.get("meshes", {}).items()}
    slots = {int(k): int(v) for k, v in table["slots"].items()} if "slots" in table else None
    glass = {int(s) for s in table.get("glass_slots", [])}
    glass_id = int(table.get("glass_id", 0))
    meshes = []
    for mesh in dump["meshes"]:
        mesh = dict(mesh)
        src = mesh.get("material_ids") or [0] * len(mesh["triangles"])
        if glass and mesh["name"] not in by_mesh and any(s in glass for s in src):
            keep = [k for k, s in enumerate(src) if s not in glass]
            moved = [k for k, s in enumerate(src) if s in glass]
            meshes.append(_subset(mesh, moved, f"{mesh['name']}_glass", glass_id))
            mesh = _subset(mesh, keep, mesh["name"], None)
            src = [src[k] for k in keep]
            if not keep:
                continue
        if mesh["name"] in by_mesh:
            mesh["material_ids"] = [by_mesh[mesh["name"]]] * len(mesh["triangles"])
        elif slots is not None:
            mesh["material_ids"] = [slots.get(int(s), 0) for s in src]
        elif "udim_tiles" in mesh:
            mesh["material_ids"] = [tiles.get(int(t), 0) for t in mesh["udim_tiles"]]
        meshes.append(mesh)
    return {**dump, "meshes": meshes}


def _subset(mesh: dict, rows: list, name: str, mid) -> dict:
    """The triangles `rows` of a dumped mesh as a mesh of its own (vertices renumbered); mid: one id for all,
    or None to keep the per-triangle lists."""
    tris = [mesh["triangles"][k] for k in rows]
    used = sorted({i for tr in tris for i in tr})
    new = {old: k for k, old in enumerate(used)}
    out = {"name": name, "vertices": [mesh["vertices"][i] for i in used],
           "triangles": [[new[i] for i in tr] for tr in tris]}
    for key in ("material_ids", "udim_tiles"):
        if key in mesh:
            out[key] = [mesh[key][k] for k in rows]
    sizes = [int(k) for k in mesh.get("polygon_sizes", [])]
    if sizes and sum(max(k - 2, 0) for k in sizes) == len(mesh["triangles"]):
        # source polygons stay with their triangles, so n-gons are still checked (review 1 of #77); a polygon
        # split between the subsets cannot be kept, and then neither part claims polygon sizes
        poly = [p for p, k in enumerate(sizes) for _ in range(max(k - 2, 0))]
        taken = {}
        for k in rows:
            taken[poly[k]] = taken.get(poly[k], 0) + 1
        if all(n == sizes[p] - 2 for p, n in taken.items()):
            out["polygon_sizes"] = [sizes[p] for p in sorted(taken)]
    if mid is not None:
        out["material_ids"] = [mid] * len(tris)
    return out


_LINK_EPS = 1e-9


def vertex_cluster_ids(vertices: np.ndarray, tol: float) -> np.ndarray:
    """Dense IDs for connected components of points linked within tol metres. No vertex moves."""
    n = len(vertices)
    parent = np.arange(n, dtype=np.int64)
    if n == 0 or tol <= 0:
        return parent
    eps2 = (tol + _LINK_EPS) ** 2
    cell = np.floor(vertices / tol).astype(np.int64)
    buckets: dict[tuple[int, int, int], list[int]] = {}
    for i in range(n):
        key = (int(cell[i, 0]), int(cell[i, 1]), int(cell[i, 2]))
        buckets.setdefault(key, []).append(i)

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = int(parent[i])
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if ra < rb:
            parent[rb] = ra
        else:
            parent[ra] = rb

    offsets = [
        (dx, dy, dz)
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        for dz in (-1, 0, 1)
        if (dx, dy, dz) > (0, 0, 0)
    ]
    for key, idxs in buckets.items():
        _link_close(idxs, vertices, idxs, vertices, eps2, union, intra=True)
        for dx, dy, dz in offsets:
            nb = buckets.get((key[0] + dx, key[1] + dy, key[2] + dz))
            if nb:
                _link_close(idxs, vertices, nb, vertices, eps2, union, intra=False)
    for i in range(n):
        find(i)
    _, inverse = np.unique(parent, return_inverse=True)
    return inverse.astype(np.int64, copy=False)


def _link_close(ia, pa, ib, pb, eps2, union, intra: bool) -> None:
    ia = np.asarray(ia, dtype=np.int64)
    ib = np.asarray(ib, dtype=np.int64)
    block = 96
    n_a, n_b = len(ia), len(ib)
    for i0 in range(0, n_a, block):
        aa = pa[ia[i0:i0 + block]]
        i_slice = ia[i0:i0 + block]
        j_from = i0 if intra else 0
        for j0 in range(j_from, n_b, block):
            bb = pb[ib[j0:j0 + block]]
            j_slice = ib[j0:j0 + block]
            dist2 = np.sum((aa[:, None, :] - bb[None, :, :]) ** 2, axis=-1)
            if intra and i0 == j0:
                close = dist2 <= eps2
                close = np.triu(close, 1) if close.shape[0] == close.shape[1] else close
                ii, jj = np.nonzero(close)
            else:
                ii, jj = np.nonzero(dist2 <= eps2)
            if len(ii) == 0:
                continue
            for a, b in zip(i_slice[ii].tolist(), j_slice[jj].tolist()):
                union(a, b)
