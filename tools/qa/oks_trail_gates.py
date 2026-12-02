"""Pattern: n/a | new-case: #2229 OKS NPM trail gates from the Sokolniki cold run (stdlib only).

Three fail-closed gates of `routes/npm-oks.md`:

* ``closure``   (step 3c, between 3i and 5): every opening cut in the body is closed before NPM derivation.
  Openings are the facade boundary loops of the mesh (welded at 1 mm) whose neighbouring faces lie outside the
  loop (a hole, not an island), plus any explicit ``--openings`` list. A see-through probe casts a ray through
  each opening centre along the facade normal; a face hit within ``--max-depth`` metres on either side closes it.
  Every unclosed opening is listed with its centre, normal and size.
* ``id-scheme`` (Gate 1 -> step 5) [D452]: the project's accepted ID scheme (no fixed template: the builder
  proposes the scheme from the project's finishes and window types, Artem accepts it) against the delivered
  faces. Every face label maps to exactly one scheme ID; a scheme ID with no faces is ``missing``, a label that
  carries two or more scheme IDs is ``merged``; the reveal ID area per opening is compared with the opening count.
* ``zip``       (step 6): every map the FBX materials reference is in the ZIP (member or embedded in the FBX);
  a ZIP with no map at all fails; with ``--atlas`` the ZIP maps must be the stage-5 atlas maps byte for byte and
  that atlas record must be ``passed: true``.

Faces JSON = the cold-run fingerprint format: {"faces": [{"label": str, "v": [[x, y, z], ...],
"uv": [u, v]?}]}; write it with ``blender -b --factory-startup --python tools/qa/oks_trail_gates.py -- faces
IN.fbx|IN.zip OUT.json`` (Blender 4.4 headless).

    python tools/qa/oks_trail_gates.py closure FACES.json [--openings O.json] [--max-depth 1.0] --out NEW.json
    python tools/qa/oks_trail_gates.py id-scheme SCHEME.json FACES.json --map MAP.json --openings-count N
                                       [--atlas npm_atlas.json] --out NEW.json
    python tools/qa/oks_trail_gates.py zip PACKAGE.zip [--atlas npm_atlas.json] --out NEW.json

Exit 0 pass, 1 fail, 2 bad input (nothing written). The output must be a new path that is not an input.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import posixpath
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WELD_M = 1e-3  # vertex weld for boundary edges
PLANE_TOL_M = 0.05  # loop points within this of the loop plane = a facade opening
VERTICAL_NZ = 0.3  # |n_z| below this = a facade (vertical) plane
MIN_OPENING_M2 = 0.05  # smaller boundary loops are seam slits: listed, not gated
MAX_DEPTH_M = 1.0  # a closing face must be within this of the opening plane (reveal depth)
MIN_REVEAL_M2_PER_OPENING = 0.1  # 0.6 x 0.6 m opening (perimeter 2.4 m) x 0.05 m reveal depth ~ 0.12 m2
MAP_EXT = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".dds", ".bmp", ".psd")


class GateInputError(ValueError):
    """Bad, empty, partial or unsupported gate input; the CLI exits 2 and writes nothing."""


# ----------------------------------------------------------------------------- vector helpers


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _newell(poly):
    n = [0.0, 0.0, 0.0]
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(_dot(n, n))
    return ((n[0] / ln, n[1] / ln, n[2] / ln) if ln > 1e-12 else (0.0, 0.0, 0.0)), 0.5 * ln


def _faces(data) -> list[list[tuple]]:
    if not isinstance(data, dict) or not isinstance(data.get("faces"), list) or not data["faces"]:
        raise GateInputError("faces JSON has no faces")
    out = []
    for i, f in enumerate(data["faces"]):
        try:
            poly = [tuple(float(c) for c in v) for v in f["v"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise GateInputError(f"face {i}: bad vertices ({exc})") from exc
        if len(poly) < 3 or any(len(v) != 3 or not all(math.isfinite(c) for c in v) for v in poly):
            raise GateInputError(f"face {i}: fewer than 3 vertices or a NaN/inf coordinate")
        out.append(poly)
    return out


# ----------------------------------------------------------------------------- openings (boundary loops)


def _key(v):
    return (round(v[0] / WELD_M), round(v[1] / WELD_M), round(v[2] / WELD_M))


def boundary_loops(faces: list[list[tuple]]) -> list[dict]:
    """Closed chains of edges used by exactly one face; each {'points', 'faces'} (faces = owner per edge)."""
    use, pos, owner = {}, {}, {}
    for fi, poly in enumerate(faces):
        ks = [_key(v) for v in poly]
        for v, k in zip(poly, ks):
            pos.setdefault(k, v)
        for a, b in zip(ks, ks[1:] + ks[:1]):
            if a == b:
                continue
            e = (min(a, b), max(a, b))
            use[e] = use.get(e, 0) + 1
            owner[(a, b)] = fi
    nxt = {}
    for (a, b), fi in owner.items():
        if use[(min(a, b), max(a, b))] == 1:
            nxt.setdefault(a, []).append((b, fi))
    loops, seen = [], set()
    for start in sorted(nxt):
        for b0, f0 in nxt[start]:
            if (start, b0) in seen:
                continue
            chain, owners, cur, step = [start], [f0], b0, (start, b0)
            seen.add(step)
            while cur != start and len(chain) <= len(owner):
                cand = [(b, fi) for b, fi in nxt.get(cur, []) if (cur, b) not in seen]
                if not cand:
                    break
                b, fi = cand[0]
                seen.add((cur, b))
                chain.append(cur)
                owners.append(fi)
                cur = b
            if cur == start and len(chain) >= 3:
                loops.append({"points": [pos[k] for k in chain], "faces": owners})
    return loops


def _basis(n):
    t = (-n[1], n[0], 0.0)
    ln = math.hypot(t[0], t[1]) or 1.0
    return (t[0] / ln, t[1] / ln, 0.0), (0.0, 0.0, 1.0)


def facade_openings(faces: list[list[tuple]]) -> tuple[list[dict], list[dict]]:
    """(openings, slits): facade boundary loops that are holes. A loop whose own faces lie inside it is an
    island (a loose patch), not an opening; a loop smaller than MIN_OPENING_M2 is a seam slit."""
    openings, slits = [], []
    for loop in boundary_loops(faces):
        pts = loop["points"]
        n, area = _newell(pts)
        if area < 1e-9 or abs(n[2]) >= VERTICAL_NZ:
            continue
        c = tuple(sum(p[k] for p in pts) / len(pts) for k in range(3))
        if max(abs(_dot(_sub(p, c), n)) for p in pts) > PLANE_TOL_M:
            continue
        # orient the loop normal like the facade faces around it (outward); reveal-only loops keep Newell's
        if sum(_dot(_newell(faces[fi])[0], n) for fi in loop["faces"]) < -1e-6:
            n = (-n[0], -n[1], -n[2])
        t, z = _basis(n)
        p2 = [(_dot(p, t), _dot(p, z)) for p in pts]
        signed = 0.5 * sum(p2[i][0] * p2[(i + 1) % len(p2)][1] - p2[(i + 1) % len(p2)][0] * p2[i][1]
                           for i in range(len(p2)))
        inside = 0
        for i, fi in enumerate(loop["faces"]):
            a, b = p2[i], p2[(i + 1) % len(p2)]
            inward = (-(b[1] - a[1]), b[0] - a[0]) if signed > 0 else (b[1] - a[1], -(b[0] - a[0]))
            fc = tuple(sum(v[k] for v in faces[fi]) / len(faces[fi]) for k in range(3))
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            d = (_dot(fc, t) - mid[0], _dot(fc, z) - mid[1])
            ln = math.hypot(*inward) or 1.0
            if (d[0] * inward[0] + d[1] * inward[1]) / ln > 1e-4:
                inside += 1
        if inside * 2 > len(loop["faces"]):
            continue  # island: the faces bounding this loop lie inside it
        ts, zs = [q[0] for q in p2], [q[1] for q in p2]
        rec = {"centre": [round(x, 4) for x in c], "normal": [round(x, 4) for x in n],
               "width_m": round(max(ts) - min(ts), 4), "height_m": round(max(zs) - min(zs), 4),
               "area_m2": round(area, 4), "plane_d": round(_dot(n, c), 4), "source": "boundary_loop",
               "rect_t": [round(min(ts), 4), round(max(ts), 4)], "rect_z": [round(min(zs), 4), round(max(zs), 4)]}
        (openings if area >= MIN_OPENING_M2 else slits).append(rec)
    return openings, slits


# ----------------------------------------------------------------------------- see-through probe


def _ray_tri(o, d, tri):
    """Moller-Trumbore: parameter t of the hit (any sign) or None."""
    e1, e2 = _sub(tri[1], tri[0]), _sub(tri[2], tri[0])
    p = _cross(d, e2)
    det = _dot(e1, p)
    if abs(det) < 1e-12:
        return None
    inv = 1.0 / det
    s = _sub(o, tri[0])
    u = _dot(s, p) * inv
    if u < -1e-9 or u > 1 + 1e-9:
        return None
    q = _cross(s, e1)
    v = _dot(d, q) * inv
    if v < -1e-9 or u + v > 1 + 1e-9:
        return None
    return _dot(e2, q) * inv


class _Grid:
    def __init__(self, faces, cell=1.0):
        self.cell, self.tris, self.grid = cell, [], {}
        for poly in faces:
            for i in range(1, len(poly) - 1):
                tri = (poly[0], poly[i], poly[i + 1])
                ti = len(self.tris)
                self.tris.append(tri)
                lo = [math.floor(min(v[k] for v in tri) / cell) for k in range(3)]
                hi = [math.floor(max(v[k] for v in tri) / cell) for k in range(3)]
                for x in range(lo[0], hi[0] + 1):
                    for y in range(lo[1], hi[1] + 1):
                        for zz in range(lo[2], hi[2] + 1):
                            self.grid.setdefault((x, y, zz), []).append(ti)

    def along(self, o, d, depth):
        ids, steps = set(), max(2, int(2 * depth / (self.cell / 10)) + 1)
        for i in range(steps + 1):
            s = -depth + 2 * depth * i / steps
            p = (o[0] + d[0] * s, o[1] + d[1] * s, o[2] + d[2] * s)
            ids.update(self.grid.get(tuple(math.floor(p[k] / self.cell) for k in range(3)), ()))
        return ids


def probe(grid: _Grid, centre, normal, depth: float):
    """Nearest |t| of a face crossing the opening axis within DEPTH of the opening plane, else None."""
    best = None
    for ti in grid.along(centre, normal, depth):
        t = _ray_tri(centre, normal, grid.tris[ti])
        if t is not None and abs(t) <= depth and (best is None or abs(t) < best):
            best = abs(t)
    return best


def closure_gate(fp: dict, openings: list[dict] | None = None, max_depth: float = MAX_DEPTH_M) -> dict:
    """Fail when any opening (facade boundary loop or listed opening) is see-through within MAX_DEPTH."""
    if not (isinstance(max_depth, (int, float)) and math.isfinite(max_depth) and max_depth > 0):
        raise GateInputError(f"max_depth must be a finite number > 0, got {max_depth!r}")
    faces = _faces(fp)
    found, slits = facade_openings(faces)
    listed = []
    if openings is not None:
        if not isinstance(openings, list) or not openings:
            raise GateInputError("openings list is empty")
        for i, o in enumerate(openings):
            try:
                c = tuple(float(x) for x in o["centre"])
                n = tuple(float(x) for x in o["normal"])
            except (KeyError, TypeError, ValueError) as exc:
                raise GateInputError(f"opening {o.get('id', i) if isinstance(o, dict) else i}: {exc}") from exc
            ln = math.sqrt(_dot(n, n))
            if len(c) != 3 or len(n) != 3 or not all(map(math.isfinite, c + n)) or ln < 1e-9:
                raise GateInputError(f"opening {o.get('id', i)}: centre/normal not 3 finite numbers")
            listed.append({"id": o.get("id", i), "centre": list(c), "normal": [x / ln for x in n],
                           "source": "listed"})
    grid = _Grid(faces)
    through, closed = [], 0
    for o in found + listed:
        hit = probe(grid, o["centre"], o["normal"], max_depth)
        if hit is None:
            through.append(o)
        else:
            closed += 1
    return {"gate": "closure", "status": "fail" if through else "pass",
            "openings": len(found) + len(listed), "from_boundary_loops": len(found), "listed": len(listed),
            "closed": closed, "through_holes": through, "slits_not_gated": len(slits),
            "limits": {"max_depth_m": max_depth, "min_opening_m2": MIN_OPENING_M2, "weld_m": WELD_M}}


# ----------------------------------------------------------------------------- per-project ID scheme [D452]


def _scheme_ids(scheme) -> dict:
    if not isinstance(scheme, dict) or not isinstance(scheme.get("ids"), list) or not scheme["ids"]:
        raise GateInputError("ID scheme has no 'ids' list")
    acc = scheme.get("accepted")
    if not isinstance(acc, dict) or not str(acc.get("by") or "").strip() or not str(acc.get("ref") or "").strip():
        raise GateInputError("ID scheme is not accepted: 'accepted' needs 'by' and 'ref' (Gate 1) [D452]")
    ids = {}
    for row in scheme["ids"]:
        if not isinstance(row, dict) or isinstance(row.get("id"), bool) or not isinstance(row.get("id"), int):
            raise GateInputError(f"scheme row without an integer id: {row!r}")
        if row["id"] in ids:
            raise GateInputError(f"scheme id {row['id']} listed twice")
        if not str(row.get("finish") or "").strip():
            raise GateInputError(f"scheme id {row['id']} has no finish")
        ids[row["id"]] = row
    return ids


def face_labels(fp: dict, atlas: dict | None) -> list[str]:
    """Material name, or the atlas region holding the face's UV centroid (single-material NPM)."""
    regions = (atlas or {}).get("finishes") or {}
    out = []
    for i, f in enumerate(fp["faces"]):
        label = str(f.get("label", ""))
        if regions and f.get("uv") is not None:
            u, v = f["uv"]
            hit = [n for n, r in regions.items()
                   if r["u0"] - 1e-6 <= u <= r["u0"] + r["size"] + 1e-6 and r["v0"] - 1e-6 <= v <= r["v0"] + r["size"] + 1e-6]
            label = hit[0] if hit else f"UV_OUTSIDE:{label}"
        out.append(label)
    return out


def id_scheme_gate(scheme: dict, fp: dict, id_map: dict, openings_count: int, atlas: dict | None = None,
                   min_reveal: float = MIN_REVEAL_M2_PER_OPENING) -> dict:
    """Delivered faces against the ACCEPTED project scheme: missing / merged IDs and reveal area per opening."""
    ids = _scheme_ids(scheme)
    faces = _faces(fp)
    if not isinstance(id_map, dict) or not id_map:
        raise GateInputError("label -> scheme ID map is empty")
    if isinstance(openings_count, bool) or not isinstance(openings_count, int) or openings_count < 0:
        raise GateInputError(f"openings_count must be an integer >= 0, got {openings_count!r}")
    labels = face_labels(fp, atlas)
    norm = {}
    for label, v in id_map.items():
        vals = v if isinstance(v, list) else [v]
        if not vals or any(isinstance(x, bool) or not isinstance(x, int) for x in vals):
            raise GateInputError(f"map entry {label!r}: scheme IDs must be integers, got {v!r}")
        unknown = [x for x in vals if x not in ids]
        if unknown:
            raise GateInputError(f"map entry {label!r}: ID(s) {unknown} not in the accepted scheme")
        norm[label] = sorted(set(vals))
    unmapped = sorted({lb for lb in labels if lb not in norm})
    if unmapped:
        raise GateInputError(f"face label(s) with no scheme ID: {unmapped[:20]}")
    area = {i: 0.0 for i in ids}
    label_area = {}
    for poly, label in zip(faces, labels):
        a = _newell(poly)[1]
        label_area[label] = label_area.get(label, 0.0) + a
        if len(norm[label]) == 1:
            area[norm[label][0]] += a
    merged = [{"label": lb, "ids": v, "area_m2": round(label_area.get(lb, 0.0), 3)}
              for lb, v in sorted(norm.items()) if len(v) > 1 and label_area.get(lb, 0.0) > 0]
    merged_ids = {i for m in merged for i in m["ids"]}
    missing = sorted(i for i, a in area.items() if a <= 0 and i not in merged_ids)
    reveal_ids = sorted(i for i, r in ids.items() if r.get("kind") == "reveal")
    checks = [
        {"check": "scheme_ids_present", "status": "fail" if missing else "pass", "value": missing,
         "limit": "every accepted scheme ID has faces of its own"},
        {"check": "scheme_ids_not_merged", "status": "fail" if merged else "pass", "value": merged,
         "limit": "one scheme ID per label (atlas cell / material)"},
    ]
    if openings_count == 0:
        checks.append({"check": "reveal_area_per_opening", "status": "pass", "value": "no openings",
                       "limit": "n/a"})
    elif not reveal_ids:
        checks.append({"check": "reveal_area_per_opening", "status": "fail",
                       "value": "accepted scheme has no reveal ID; reveal loss is not measurable",
                       "limit": "reveals as their own ID (orchestrator default) [D452]"})
    else:
        ra = sum(area[i] for i in reveal_ids)
        per = ra / openings_count
        checks.append({"check": "reveal_area_per_opening", "status": "pass" if per >= min_reveal else "fail",
                       "value": {"reveal_ids": reveal_ids, "reveal_area_m2": round(ra, 3),
                                 "openings": openings_count, "per_opening_m2": round(per, 4)},
                       "limit": f">= {min_reveal} m2 per opening"})
    fails = [c for c in checks if c["status"] != "pass"]
    return {"gate": "id_scheme", "status": "fail" if fails else "pass",
            "first_failing": fails[0]["check"] if fails else None, "checks": checks,
            "scheme_ids": len(ids), "area_m2": {str(i): round(a, 3) for i, a in area.items()}}


# ----------------------------------------------------------------------------- ZIP completeness


def _fbxmaps():
    spec = importlib.util.spec_from_file_location("agr_tools_fbxmaps_core",
                                                  ROOT / "adapters/max/agr_tools/fbxmaps_core.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def zip_gate(zip_path, atlas: dict | None = None) -> dict:
    """Every map an FBX in the ZIP references is in the ZIP (member or embedded); no maps at all fails."""
    core = _fbxmaps()
    try:
        zf = zipfile.ZipFile(zip_path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise GateInputError(f"not a readable ZIP: {zip_path} ({exc})") from exc
    with zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        fbx = [n for n in names if n.lower().endswith(".fbx")]
        if not fbx:
            raise GateInputError(f"ZIP has no FBX member: {zip_path}")
        members = {posixpath.basename(n).lower(): n for n in names if n.lower().endswith(MAP_EXT)}
        refs, embedded, content = [], {}, {}
        for n in fbx:
            data = zf.read(n)
            try:
                doc = core.read_material_maps(data)
            except (ValueError, IndexError, KeyError) as exc:
                raise GateInputError(f"{n}: unreadable FBX ({exc})") from exc
            for mat, rows in doc["materials"].items():
                for r in rows:
                    refs.append({"fbx": n, "material": mat, "channel": r["channel"], "file": r["file"]})
            embedded.update(doc["embedded"])
        for k, n in members.items():
            content[k] = hashlib.sha256(zf.read(n)).hexdigest()
    missing = sorted({(r["file"] or "<empty>") for r in refs
                      if not r["file"] or (r["file"].lower() not in members and r["file"].lower() not in embedded)})
    checks = [{"check": "maps_referenced_present", "status": "fail" if missing else "pass", "value": missing,
               "limit": "every referenced map is a ZIP member or embedded in the FBX"},
              {"check": "maps_exist", "status": "pass" if (members or embedded) and refs else "fail",
               "value": {"members": sorted(members), "embedded": sorted(embedded), "references": len(refs)},
               "limit": "an NPM package carries its atlas maps (an FBX-only ZIP fails)"}]
    if atlas is not None:
        maps = atlas.get("maps") if isinstance(atlas, dict) else None
        if not isinstance(maps, dict) or not maps:
            raise GateInputError("atlas record has no 'maps'")
        bad = []
        for role, m in sorted(maps.items()):
            f = str(m.get("file") or "").lower()
            if f in members:
                if content[f] != m.get("sha256"):
                    bad.append(f"{m.get('file')}: ZIP member differs from the atlas")
            elif f not in embedded:
                bad.append(f"{m.get('file')}: atlas map ({role}) not in the ZIP")
        checks.append({"check": "atlas_maps_in_zip", "status": "fail" if bad else "pass", "value": bad,
                       "limit": "the stage-5 atlas maps are the packaged maps"})
        checks.append({"check": "atlas_passed", "status": "pass" if atlas.get("passed") is True else "fail",
                       "value": {"status": atlas.get("status"), "passed": atlas.get("passed")},
                       "limit": "the packaged atlas record is passed: true"})
    fails = [c for c in checks if c["status"] != "pass"]
    return {"gate": "zip", "status": "fail" if fails else "pass", "first_failing": fails[0]["check"] if fails else None,
            "checks": checks, "zip": str(zip_path)}


# ----------------------------------------------------------------------------- Blender faces dump


def blender_faces(src: str, out: str):  # pragma: no cover - runs inside Blender
    import tempfile

    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = src
    if src.lower().endswith(".zip"):
        with zipfile.ZipFile(src) as z:
            member = next(n for n in z.namelist() if n.lower().endswith(".fbx"))
            path = z.extract(member, tempfile.mkdtemp())
    bpy.ops.import_scene.fbx(filepath=path, use_image_search=False)
    faces = []
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        m, mw, uv = o.data, o.matrix_world, o.data.uv_layers.active
        mats = [s.material.name if s.material else "-" for s in o.material_slots]
        verts = [tuple(round(c, 5) for c in (mw @ v.co)) for v in m.vertices]
        for p in m.polygons:
            rec = {"label": mats[p.material_index] if p.material_index < len(mats) else "-",
                   "v": [verts[i] for i in p.vertices]}
            if uv is not None:
                pts = [uv.data[li].uv for li in p.loop_indices]
                rec["uv"] = [round(sum(q[0] for q in pts) / len(pts), 6), round(sum(q[1] for q in pts) / len(pts), 6)]
            faces.append(rec)
    Path(out).write_text(json.dumps({"source": src, "faces": faces}, separators=(",", ":")), encoding="utf-8")
    print(f"faces {src}: {len(faces)}")


# ----------------------------------------------------------------------------- CLI


def _same(a, b) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateInputError(f"{p}: {exc}") from exc


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    if argv and argv[0] == "faces":
        blender_faces(argv[1], argv[2])
        return 0
    ap = argparse.ArgumentParser(prog="oks_trail_gates", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("closure")
    c.add_argument("faces")
    c.add_argument("--openings")
    c.add_argument("--max-depth", type=float, default=MAX_DEPTH_M)
    c.add_argument("--out", required=True)
    s = sub.add_parser("id-scheme")
    s.add_argument("scheme")
    s.add_argument("faces")
    s.add_argument("--map", required=True)
    s.add_argument("--openings-count", type=int, required=True)
    s.add_argument("--atlas")
    s.add_argument("--out", required=True)
    z = sub.add_parser("zip")
    z.add_argument("package")
    z.add_argument("--atlas")
    z.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    inputs = [p for p in (getattr(a, k, None) for k in ("faces", "openings", "scheme", "map", "atlas", "package")) if p]
    if os.path.exists(a.out) or any(_same(a.out, p) for p in inputs):
        print(f"refused: --out {a.out} exists or is an input", file=sys.stderr)
        return 2
    try:
        if a.cmd == "closure":
            res = closure_gate(_read_json(a.faces), _read_json(a.openings) if a.openings else None, a.max_depth)
        elif a.cmd == "id-scheme":
            res = id_scheme_gate(_read_json(a.scheme), _read_json(a.faces), _read_json(a.map), a.openings_count,
                                 _read_json(a.atlas) if a.atlas else None)
        else:
            res = zip_gate(a.package, _read_json(a.atlas) if a.atlas else None)
    except GateInputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{res['gate']}: {res['status']}")
    return 0 if res["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
