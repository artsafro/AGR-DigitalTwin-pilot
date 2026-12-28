"""Explicit diagnostic facade assemblies in the measured opening's local frame."""
from __future__ import annotations

import math

KINDS = ("balcony", "loggia", "curtain_wall", "decor")


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"expected finite number, got {value!r}")
    return float(value)


def projection_box(rect, depth, mid, y=0):
    """Closed cuboid extending out from a facade, in panel coordinates."""
    a, b, c, d = rect
    ring = [(a, b), (c, b), (c, d), (a, d)]
    vertices = [(x, offset, z) for offset in (y - depth, y) for x, z in ring]
    faces = [[0, 1, 2, 3], [7, 6, 5, 4]]
    for k in range(4):
        nxt = (k + 1) % 4
        faces.append([k, k + 4, nxt + 4, nxt])
    return dict(verts=vertices, faces=faces, mat_ids=[mid] * len(faces))


def generate(recipe, width, height, reveal):
    """One multi-material mesh per exact recipe. Positive Y points into the building."""
    fields = {"kind", "depth_m", "section_m", "frame", "glass", "columns", "rows"}
    if not isinstance(recipe, dict) or recipe.get("kind") not in KINDS:
        raise ValueError("unknown facade assembly")
    kind = recipe["kind"]
    guarded = kind in ("balcony", "loggia")
    if set(recipe) != (fields | {"guard_m"} if guarded else fields):
        raise ValueError("incomplete or unknown assembly fields")
    w, h, d, t = width, height, number(recipe["depth_m"]), number(recipe["section_m"])
    frame, glass = recipe["frame"], recipe["glass"]
    cols, rows = recipe["columns"], recipe["rows"]
    if any(type(n) is not int or not 1 <= n <= 35 for n in (frame, glass)) or frame == glass:
        raise ValueError("expected distinct frame and glazing material IDs")
    if any(type(n) is not int or not 1 <= n <= 32 for n in (cols, rows)):
        raise ValueError("invalid assembly subdivisions")
    if not 0 < t < min(w/4, h/4, d, reveal):
        raise ValueError("assembly members do not fit")
    if kind == "curtain_wall" and d > reveal:
        raise ValueError("curtain wall exceeds reveal")
    if kind == "loggia" and d <= max(reveal, 2*t):
        raise ValueError("loggia needs a recessed back wall")

    verts, faces, ids = [], [], []

    def member(x0, x1, y0, y1, z0, z1, material=frame):
        if not (x0 < x1 and y0 < y1 and z0 < z1):
            raise ValueError("invalid assembly member")
        box = projection_box((x0, z0, x1, z1), y1-y0, material, y1)
        start = len(verts)
        verts.extend(box["verts"])
        faces.extend([[start+i for i in face] for face in box["faces"]])
        ids.extend(box["mat_ids"])

    def grid(left, right, bottom, top, front, back):
        dx = (right-left-t)/cols
        dz = (top-bottom-t)/rows
        if min(dx, dz) <= t:
            raise ValueError("subdivisions leave no glazing")
        for i in range(cols+1):
            x = left+i*dx
            member(x, x+t, front, back, bottom, top)
        for i in range(cols):
            x0, x1 = left+i*dx+t, left+(i+1)*dx
            for j in range(rows+1):
                z = bottom+j*dz
                member(x0, x1, front, back, z, z+t)
                if j < rows:
                    mid = (front+back)/2
                    member(x0, x1, mid-t/8, mid+t/8, z+t, bottom+(j+1)*dz, glass)

    if kind == "curtain_wall":
        grid(0, w, 0, h, 0, d)
    elif kind == "decor":
        grid(0, w, 0, h, 0, t)
        for x in (0, w-t):
            member(x, x+t, -d/2, 0, t, h-t)
        member(0, w, -d, 0, h-t, h)
        member(0, w, -d, 0, 0, t)
    else:
        rail = t+number(recipe["guard_m"])
        if not 2*t < rail < h-t:
            raise ValueError("guard does not fit opening")
        if kind == "balcony":
            member(0, w, -d, 0, 0, t)
            grid(0, w, t, h, 0, t)
            for x in (0, w-t):
                member(x, x+t, -d+t, 0, t, rail-t, glass)
                member(x, x+t, -d+t, 0, rail-t, rail)
            left, right, y = 0, w, -d
        else:
            for z in (0, h-t):
                member(0, w, 0, d, z, z+t)
            for x in (0, w-t):
                member(x, x+t, 0, d, t, h-t)
            grid(t, w-t, t, h-t, d-t, d)
            left, right, y = t, w-t, 0
        member(left, right, y, y+t, t, rail-t, glass)
        member(left, right, y, y+t, rail-t, rail)
    return dict(verts=verts, faces=faces, mat_ids=ids, panes=cols*rows)
