"""new-case: V006 site NPM padding using per-image regions bound to delivered FBX bytes (#2295).

Regions are whole-pixel [left, top, right, bottom] rectangles of unique source
images in each embedded atlas; they must come from the packing layout, not UV
inference. UV islands are connected by polygon edges continuous in both the
mesh and UV space. Measure between different region owners (including wrapped
U/V/corner neighbours), not between repeated uses of the same region.
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

from shapely import Polygon, union_all
from shapely.affinity import translate
from shapely.errors import GEOSException

from twinqa.npm_uv import GLASS_SUFFIXES, NAME
from twinqa.report import Finding

# D450 / #2295: Moskovsky slots 1–9 plus markings (slot 10). Exact names,
# not a slot-number rule or an exemption supplied by the layout being graded.
D450_TILED = frozenset(f'M_MoskovskySosh1200_Ground_{slot}' for slot in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10))
PADDING = 8
# FBX float32 corner roundoff at historical rectangle edges. Only used to
# identify the region; no rounding or tolerance on the measured 8 px gap.
OWNER_EPS_PX = 0.001
EXPECTED = 'every non-tiled site image: FBX-bound UV regions with at least 8 px between unique images, including across seams (reg p.9 §5.4; D450)'


def sidecar_name(fbx_name: str) -> str:
    return f'{fbx_name}.uv-layout.json'


def _keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate key {key!r}')
        result[key] = value
    return result


def _layout(raw: bytes, *, bound: bool) -> dict:
    doc = json.loads(raw, object_pairs_hook=_keys)
    fields = {'schema', 'images'} | ({'fbx_sha256'} if bound else set())
    if not isinstance(doc, dict) or doc.keys() != fields or type(doc['schema']) is not int or doc['schema'] != 1:
        raise ValueError(f'expected site layout schema 1 with keys {sorted(fields)}')
    if bound and not (isinstance(doc['fbx_sha256'], str) and re.fullmatch('[0-9a-f]{64}', doc['fbx_sha256'])):
        raise ValueError('invalid fbx_sha256')
    images = doc['images']
    if not isinstance(images, dict) or not images:
        raise ValueError('site layout images must be a nonempty object')
    for name, image in images.items():
        if not name.strip() or not isinstance(image, dict) or image.keys() != {'size_px', 'regions'}:
            raise ValueError(f'{name!r}: expected size_px and regions')
        size, regions = image['size_px'], image['regions']
        if type(size) is not int or size not in (128, 256, 512, 1024, 2048):
            raise ValueError(f'{name}: unsupported size_px {size!r}')
        if not isinstance(regions, dict) or not regions:
            raise ValueError(f'{name}: regions must be a nonempty object')
        for region, rect in regions.items():
            if not (region.strip() and isinstance(rect, list) and len(rect) == 4
                    and all(type(x) is int for x in rect)
                    and 0 <= rect[0] < rect[2] <= size and 0 <= rect[1] < rect[3] <= size):
                raise ValueError(f'{name}: invalid pixel rectangle for region {region!r}')
        for (a, (l, t, r, b)), (c, (x, y, u, v)) in combinations(regions.items(), 2):
            if max(l, x) < min(r, u) and max(t, y) < min(b, v):
                raise ValueError(f'{name}: regions {a!r} and {c!r} overlap')
    return doc


def bind_layout(raw: bytes, fbx_sha256: str) -> dict:
    """Normalize declared regions and bind them to the hash checked by the ZIP writer."""
    return dict(_layout(raw, bound=False), fbx_sha256=fbx_sha256)


def _indexed(rb, field):
    rows = rb.get(field)
    if not isinstance(rows, list):
        raise ValueError(f'missing {field} readback')
    result = {}
    for row in rows:
        name = row.get('name') if isinstance(row, dict) else None
        if not isinstance(name, str) or not name or name in result:
            raise ValueError(f'{field}: invalid or duplicate name {name!r}')
        result[name] = row
    return result


def _bound_faces(rb):
    """Return image inventory and every render face using each image (or named exclusion)."""
    if not isinstance(rb, dict) or rb.get('readback_ok') is not True:
        raise ValueError('no usable FBX scene readback')
    images, materials, meshes = (_indexed(rb, field) for field in ('images', 'materials', 'meshes'))
    by_image, limits, tiled, excluded = defaultdict(list), defaultdict(set), set(), {}
    mat_images = {}
    for name, mat in materials.items():
        maps = mat.get('maps')
        if not isinstance(maps, list):
            raise ValueError(f'{name}: incomplete map binding')
        keys = set()
        for link in maps:
            image = link.get('image') if isinstance(link, dict) else None
            if not isinstance(image, str) or image not in images:
                raise ValueError(f'{name}: unmapped image {image!r}')
            keys.add(image)
        mat_images[name] = keys
    for mesh_name, mesh in meshes.items():
        if mesh_name.upper().startswith('UCX_'):
            excluded[mesh_name] = 'UCX collision mesh'
            continue
        geom = mesh.get('face_geometry')
        if not isinstance(geom, dict):
            raise ValueError(f'{mesh_name}: missing face geometry')
        polys, names, uv = (geom.get(k) for k in ('polygons', 'polygon_material', 'polygon_uv'))
        if not (isinstance(polys, list) and polys and isinstance(names, list) and len(names) == len(polys)):
            raise ValueError(f'{mesh_name}: incomplete polygon/material inventory')
        if mesh_name.endswith(GLASS_SUFFIXES) and all(isinstance(m, str) and m in mat_images and not mat_images[m]
                                                       for m in names):
            excluded[mesh_name] = 'untextured glass'
            continue
        if (type(mesh.get('uv_channels')) is not int or mesh['uv_channels'] != 1
                or not isinstance(uv, list) or len(uv) != len(polys)):
            raise ValueError(f'{mesh_name}: missing/partial polygon_uv or unsupported UV channel count')
        limit = 512 if mesh_name.endswith('_GroundEl') else 2048
        for i, (verts, corners, mat) in enumerate(zip(polys, uv, names, strict=True)):
            label = f'{mesh_name} face {i}'
            if not isinstance(mat, str) or not mat_images.get(mat):
                raise ValueError(f'{label}: unmapped or untextured material {mat!r}')
            if not (isinstance(verts, list) and len(verts) >= 3 and all(type(v) is int and v >= 0 for v in verts)
                    and len(set(verts)) == len(verts) and isinstance(corners, list) and len(corners) == len(verts)
                    and all(isinstance(uv, list) and len(uv) == 2 and all(
                        type(x) in (int, float) and math.isfinite(x) for x in uv) for uv in corners)):
                raise ValueError(f'{label}: incomplete or non-finite UV polygon')
            if mat in D450_TILED:
                tiled.add(mat)
            for image in mat_images[mat]:
                by_image[image].append((mesh_name, i, verts, corners, mat))
                limits[image].add(limit)
    if not by_image:
        raise ValueError('no textured site UV faces')
    unused = images.keys() - by_image.keys()
    if unused:
        raise ValueError(f'unmapped readback images: {sorted(unused)}')
    return images, by_image, limits, sorted(tiled), excluded


def _owned_islands(image, size, faces, regions):
    """Connect FBX edges in mesh+UV space, then assign each whole island to one region."""
    polygons, edges = [], {}
    parent = list(range(len(faces)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (mesh, face, verts, uv, _) in enumerate(faces):
        if any(not 0 <= x <= 1 for corner in uv for x in corner):
            raise ValueError(f'{image}: {mesh} face {face} leaves the atlas tile')
        poly = Polygon([(u * size, (1 - v) * size) for u, v in uv])
        if not poly.is_valid or poly.area <= 0:
            raise ValueError(f'{image}: {mesh} face {face} is a degenerate or invalid UV polygon')
        polygons.append(poly)
        corners = list(zip(verts, map(tuple, uv), strict=True))
        for a, b in zip(corners, corners[1:] + corners[:1], strict=True):
            key = (mesh, *sorted((a, b)))
            owner = edges.setdefault(key, i)
            parent[root(i)] = root(owner)
    islands = defaultdict(list)
    for i, poly in enumerate(polygons):
        islands[root(i)].append(poly)
    owned = defaultdict(list)
    for seed, polys in islands.items():
        bounds = [p.bounds for p in polys]
        l, t, r, b = (f(row[i] for row in bounds) for i, f in enumerate((min, min, max, max)))
        hits = [region for region, (x, y, u, v) in regions.items()
                if x - OWNER_EPS_PX <= l and y - OWNER_EPS_PX <= t and r <= u + OWNER_EPS_PX and b <= v + OWNER_EPS_PX]
        if len(hits) != 1:
            mesh, face, *_ = faces[seed]
            raise ValueError(f'{image}: island at {mesh} face {face} needs exactly one containing region; found {hits}')
        owned[hits[0]].extend(polys)
    # d(union(A_i), union(B_j)) == min(d(A_i, B_j)): no distance is taken
    # within a region, even when separate islands overlap or cross a UV seam.
    return len(islands), {region: union_all(polys) for region, polys in owned.items()}


def _closest_gap(owned, size):
    candidates = []
    for (a, left), (b, right) in combinations(sorted(owned.items()), 2):
        l, t, r, bottom = left.bounds
        x, y, u, v = right.bounds
        for du, dv in product((0, -size, size), repeat=2):
            lower = math.hypot(max(l - u - du, x + du - r, 0), max(t - v - dv, y + dv - bottom, 0))
            candidates.append((lower, a, b, du, dv))
    best = None
    for lower, a, b, du, dv in sorted(candidates):
        if best is not None and lower >= best[0]:
            break
        right = translate(owned[b], du, dv) if du or dv else owned[b]
        gap = owned[a].distance(right)
        if not math.isfinite(gap):
            raise ValueError(f'unmeasurable distance between regions {a!r} and {b!r}')
        if best is None or gap < best[0]:
            best = (gap, a, b, du, dv)
    return best


def _measure(rb, layout):
    images, faces, limits, tiled, excluded = _bound_faces(rb)
    recipes = layout['images']
    result, bad = {}, []
    for image, rows in sorted(faces.items()):
        mats = {row[-1] for row in rows}
        tex = images[image]
        size = tex.get('size')
        if not (tex.get('packed') is True and isinstance(size, list) and len(size) == 2
                and all(type(x) is int for x in size) and size[0] == size[1] and 0 < size[0] <= min(limits[image])):
            raise ValueError(f'{image}: require embedded square image no larger than {min(limits[image])} px; got {size}')
        if mats <= D450_TILED:
            result[image] = {'faces': len(rows), 'status': 'exempt_D450'}
            continue
        if mats & D450_TILED:
            raise ValueError(f'{image}: shared by tiled and non-tiled materials {sorted(mats)}')
        if image not in recipes:
            raise ValueError(f'{image}: missing site layout regions')
        recipe = recipes[image]
        if size[0] != recipe['size_px']:
            raise ValueError(f'{image}: embedded {size[0]} px does not match layout {recipe["size_px"]} px')
        count, owned = _owned_islands(image, size[0], rows, recipe['regions'])
        best = _closest_gap(owned, size[0])
        result[image] = {'faces': len(rows), 'islands': count, 'status': 'checked', 'used_regions': sorted(owned),
                         'unused_regions': sorted(recipe['regions'].keys() - owned.keys()),
                         'min_gap_px': best[0] if best else None}
        if best is not None and best[0] < PADDING:
            gap, a, b, du, dv = best
            seam = f' across seam ({du:+d}, {dv:+d}) px' if du or dv else ''
            bad.append(f'{image}: regions {a!r} and {b!r} only {gap:.6g} px apart{seam}')
    extra = set(recipes) - {name for name, row in result.items() if row['status'] == 'checked'}
    if extra:
        raise ValueError(f'unmapped or tiled site layout images: {sorted(extra)}')
    return {'images': result, 'tiled_materials': tiled, 'excluded_meshes': excluded}, bad


def site_padding(rb: dict | None, name: str, data: bytes, path: Path) -> Finding:
    """One explicit pass/fail for a Ground FBX and the sidecar next to its copy."""
    def failure(code, reason):
        return Finding(NAME, 'fail', f'{name}: {reason}', EXPECTED, [9], name, data={'code': code})

    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return failure('site_layout_missing', f'missing site layout {path.name}')
    except OSError as exc:
        return failure('site_layout_invalid', f'unreadable site layout {path.name}: {exc}')
    try:
        layout = _layout(raw, bound=True)
        digest = sha256(data).hexdigest()
        if layout['fbx_sha256'] != digest:
            return failure('site_layout_hash_mismatch', f'{path.name}: FBX SHA-256 mismatch; layout binds '
                           f'{layout["fbx_sha256"]}, member is {digest}')
        facts, bad = _measure(rb, layout)
    except (ValueError, OverflowError, GEOSException) as exc:
        return failure('site_layout_invalid', str(exc))
    facts.update(fbx_sha256=digest, layout_sha256=sha256(raw).hexdigest())
    if bad:
        facts['code'] = 'site_atlas_gap'
    return Finding(NAME, 'fail' if bad else 'pass', f'{name}: ' + ('; '.join(bad) if bad else 'site atlas padding checked'),
                   EXPECTED, [9], name, threshold=PADDING, data=facts)
