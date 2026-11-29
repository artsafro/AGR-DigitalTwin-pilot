"""Round 199 (OBSERVE): split the official V004 'co-directional clearance' pairs of a package ZIP.

For every non-light FBX member: unchanged official readback (twinqa.scene.readback), faces built
exactly as twinqa.scene._clearance_finding (non-UCX meshes, polygons with >= 3 points), unchanged
twinqa.clearance.co_directional_pairs + co_directional_distribution, then each pair is classified:
  cross_object  - the two faces belong to different meshes
  inter_piece   - same mesh, different 0.002 m tolerance-connected component (round-197 piece rule)
  intra_piece   - same mesh, same component
Parity: the unchanged _clearance_finding on the same readback must agree (status + below/in/above).
Witnesses (in memory, --inject): the largest component of the mesh with most polygons, copied +3 mm in Z,
W1 into the same mesh (expected inter_piece rises), W2 as its own mesh (expected cross_object rises).
The ZIP is read only; members go to a fresh temporary directory; no package bytes are written.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package/clearance_split.py
       ZIP {npm,vpm} OUT.json [--inject]
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from twinqa.clearance import BAND_EDGE_TOL_M, co_directional_distribution, co_directional_pairs  # noqa: E402
from twinqa.geometry.topology import TOL_M, _cluster_ids  # noqa: E402

CLASSES = ("cross_object", "inter_piece", "intra_piece")
SHIFT_M = 0.003


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def components(vertices, polygons) -> list[int]:
    """Polygon -> component id; polygons joined through shared 0.002 m vertex clusters (round 197)."""
    cl = _cluster_ids(np.asarray(vertices, dtype=np.float64).reshape(-1, 3), TOL_M) if len(vertices) else []
    parent = list(range(len(polygons)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner = {}
    for p, poly in enumerate(polygons):
        for v in poly:
            c = int(cl[v])
            if c in owner:
                a, b = find(owner[c]), find(p)
                if a != b:
                    parent[max(a, b)] = min(a, b)
            else:
                owner[c] = p
    return [find(p) for p in range(len(polygons))]


def faces_of(geometry: list[dict]) -> list[dict]:
    """Same face list as _clearance_finding builds (well-formed input assumed; parity catches the rest)."""
    faces = []
    for mesh in geometry:
        shape = mesh["face_geometry"]
        vertices = shape["vertices"]
        for index, polygon in enumerate(shape["polygons"]):
            points = [vertices[v] for v in polygon]
            if len(points) >= 3:
                faces.append({"object": mesh["name"], "index": index, "points": points})
    return faces


def classify(geometry: list[dict], band_min: float, band_max: float) -> dict:
    comp = {m["name"]: components(m["face_geometry"]["vertices"], m["face_geometry"]["polygons"]) for m in geometry}
    pairs = co_directional_pairs(faces_of(geometry))
    dist = co_directional_distribution(pairs, band_min, band_max)
    bands = {b: {c: 0 for c in CLASSES} for b in ("below", "in", "above")}
    below_zero = {c: 0 for c in CLASSES}  # below band and coplanar (< 1 mm)
    objects: dict[str, int] = {}
    worst = []
    for pair in pairs:
        (oa, ia), (ob, ib) = pair["a"], pair["b"]
        cls = "cross_object" if oa != ob else ("inter_piece" if comp[oa][ia] != comp[oa][ib] else "intra_piece")
        d = pair["distance_m"]
        band = "below" if d < band_min - BAND_EDGE_TOL_M else "above" if d > band_max + BAND_EDGE_TOL_M else "in"
        bands[band][cls] += 1
        if band == "below":
            if d < 0.001:
                below_zero[cls] += 1
            key = " / ".join(sorted((oa, ob)))
            objects[key] = objects.get(key, 0) + 1
            worst.append((d, cls, f"{oa}#{ia}/{ob}#{ib}"))
    worst.sort()
    below = bands["below"]
    return {"distribution": {k: dist[k] for k in ("pairs", "below_band", "in_band", "above_band")},
            "pieces": {name: len(set(c)) for name, c in comp.items()},
            "bands": bands, "below_lt_1mm": below_zero,
            "below_by_object_pair": dict(sorted(objects.items(), key=lambda kv: -kv[1])),
            "left_after_best_per_piece": below["cross_object"] + below["inter_piece"],
            "left_after_best_per_mesh": below["cross_object"],
            "worst_below": [f"{c} d={d * 1000:.2f} mm {lab}" for d, c, lab in worst[:8]]}


def inject(geometry: list[dict], separate: bool) -> tuple[list[dict], dict]:
    """In-memory witness: largest component of the biggest mesh copied +3 mm in Z."""
    geo = copy.deepcopy(geometry)
    host = max(geo, key=lambda m: len(m["face_geometry"]["polygons"]))
    shape = host["face_geometry"]
    comp = components(shape["vertices"], shape["polygons"])
    sizes: dict[int, int] = {}
    for c in comp:
        sizes[c] = sizes.get(c, 0) + 1
    big = max(sizes, key=sizes.get)
    idx = [p for p, c in enumerate(comp) if c == big]
    used = sorted({v for p in idx for v in shape["polygons"][p]})
    moved = [[shape["vertices"][v][0], shape["vertices"][v][1], shape["vertices"][v][2] + SHIFT_M] for v in used]
    if separate:
        remap = {v: i for i, v in enumerate(used)}
        geo.append({"name": host["name"] + "__W2", "face_geometry": {
            "vertices": moved, "polygons": [[remap[v] for v in shape["polygons"][p]] for p in idx]}})
    else:
        base = len(shape["vertices"])
        remap = {v: base + i for i, v in enumerate(used)}
        shape["vertices"] = list(shape["vertices"]) + moved
        shape["polygons"] = list(shape["polygons"]) + [[remap[v] for v in shape["polygons"][p]] for p in idx]
    return geo, {"host": host["name"], "copied_polygons": len(idx), "shift_m": SHIFT_M}


def split_member(rb: dict, src: str, profile: dict, role: str, do_inject: bool) -> dict:
    from twinqa.scene import _clearance_finding
    meshes = rb["meshes"]
    ucx = [m for m in meshes if m["name"].upper().startswith("UCX_")]
    geometry = [m for m in meshes if m not in ucx]
    band = profile["geometry"]["near_coplanar_spacing_m"]
    band_min, band_max = float(band["min"]), float(band["max"])
    official = _clearance_finding(meshes, ucx, src, profile)
    row = {"role": role, "official_status": official.status, "official_observed": official.observed[:400]}
    if any("face_geometry" not in m for m in geometry) or official.status == "not_run":
        row["not_measured"] = "no face geometry"
        return row
    t0 = time.perf_counter()
    row.update(classify(geometry, band_min, band_max))
    d = row["distribution"]
    expect_status = "fail" if d["below_band"] else "review" if d["above_band"] else "pass"
    head = (f"{d['pairs']} co-directional overlapping pairs: {d['below_band']} < {band_min * 1000:g} mm, "
            f"{d['in_band']} in band, {d['above_band']} > {band_max * 1000:g} mm")
    row["parity"] = official.status == expect_status and head in official.observed
    row["classify_s"] = round(time.perf_counter() - t0, 3)
    if do_inject:
        for tag, separate in (("W1_same_mesh", False), ("W2_own_mesh", True)):
            geo, info = inject(geometry, separate)
            res = classify(geo, band_min, band_max)
            info["below"] = res["bands"]["below"]
            info["delta_below"] = {c: res["bands"]["below"][c] - row["bands"]["below"][c] for c in CLASSES}
            info["delta_all"] = {c: sum(res["bands"][b][c] for b in res["bands"])
                                 - sum(row["bands"][b][c] for b in row["bands"]) for c in CLASSES}
            row[tag] = info
    return row


def run(zip_path: Path, kind: str, do_inject: bool) -> dict:
    from twinqa.profiles import load_profiles
    from twinqa.scene import readback
    from tools.qa.validate_package import fbx_role
    profile = load_profiles().profile(kind)
    out = {"zip": zip_path.name, "zip_sha256": sha256(zip_path), "profile": kind, "members": []}
    with zipfile.ZipFile(zip_path) as zf, tempfile.TemporaryDirectory() as tmp:
        for name in sorted(n for n in zf.namelist() if n.lower().endswith(".fbx")):
            role = fbx_role(name)
            entry = {"member": name, "role": role}
            if role == "light":
                entry["skipped"] = "light FBX: official clearance is not run for role 'light'"
                out["members"].append(entry)
                continue
            target = Path(tmp) / Path(name).name
            target.write_bytes(zf.read(name))
            entry["sha256"] = sha256(target)
            t0 = time.perf_counter()
            try:
                rb = readback(target)
            except Exception as exc:  # recorded, not hidden
                rb = {"readback_ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
            entry["readback_s"] = round(time.perf_counter() - t0, 3)
            if not rb.get("readback_ok"):
                entry["not_measured"] = rb.get("error", "readback failed")
            else:
                entry.update(split_member(rb, Path(rb["source"]).name, profile, role, do_inject))
            entry["wall_s"] = round(time.perf_counter() - t0, 3)
            out["members"].append(entry)
    return out


def main(argv: list[str]) -> int:
    args = [a for a in argv if a != "--inject"]
    if len(args) != 3 or args[1] not in ("npm", "vpm"):
        print(__doc__)
        return 2
    zip_path, kind, out = Path(args[0]), args[1], Path(args[2])
    if out.exists() or out.resolve() == zip_path.resolve():
        print(f"refuse: {out} exists or aliases the input")
        return 2
    before = sha256(zip_path)
    t0 = time.perf_counter()
    data = run(zip_path, kind, "--inject" in argv)
    data["wall_s"] = round(time.perf_counter() - t0, 3)
    if sha256(zip_path) != before:
        print("refuse: input changed during readback")
        return 2
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    for m in data["members"]:
        print(m["member"], m.get("official_status"), m.get("parity"), (m.get("bands") or {}).get("below"),
              m.get("not_measured") or m.get("skipped") or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
