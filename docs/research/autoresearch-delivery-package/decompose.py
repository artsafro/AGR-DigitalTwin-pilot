"""Round 197 (OBSERVE): split the V004 regulatory topology count into intra- and inter-component parts.

For every render mesh of every FBX member of a ZIP (read-only, no DCC):
  total = twinqa.geometry.topology.count_defects(mesh)            (unchanged official counter)
  intra = sum over connected components of count_defects(component)
  inter = total - intra   (polygon pairs whose two polygons lie in different components)
Components are connected through shared tolerance clusters (vertices within 0.002 m are one
node), so pieces that merely touch are one component; this makes `inter` a lower bound of
what a component-local repair (weld, triangulation, per-piece cleanup) can never remove.
Every component-local counter (duplicates, rules 1-3, edge-on-plane) only looks at polygons
sharing a cluster, so the split is exact; `parity` compares `total` with the official
Blender readback count of the same mesh (--official JSON from topo_breakdown.py).

Controls (in memory only, never written to a package): `inject` translates a copy of the
mesh's first closed component by half its size through itself; expected direction:
inter rises, intra of the original components unchanged.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package/decompose.py ZIP OUT.json
       [--official TOPO.json] [--inject]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "qa"))

import archive_diff  # noqa: E402  (unchanged read-only binary FBX parser)
from twinqa.fbx_header import fbx_units  # noqa: E402
from twinqa.geometry import topology  # noqa: E402

TOL = topology.TOL_M
LIMIT = 100  # standards/{NPM,VPM}_STANDARD.yaml geometry.duplicate_or_self_intersection_count_max


def components(verts: np.ndarray, polys: list[list[int]]) -> list[list[int]]:
    """Polygon index groups connected through shared tolerance clusters."""
    cl = topology._cluster_ids(verts, TOL)
    parent = list(range(len(polys)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict[int, int] = {}
    for p, poly in enumerate(polys):
        for v in poly:
            c = int(cl[v])
            if c in owner:
                a, b = find(owner[c]), find(p)
                if a != b:
                    parent[max(a, b)] = min(a, b)
            else:
                owner[c] = p
    groups: dict[int, list[int]] = {}
    for p in range(len(polys)):
        groups.setdefault(find(p), []).append(p)
    return list(groups.values())


def submesh(verts: np.ndarray, polys: list[list[int]], idx: list[int]):
    used = sorted({v for p in idx for v in polys[p]})
    remap = {v: i for i, v in enumerate(used)}
    return verts[used], [[remap[v] for v in polys[p]] for p in idx]


def split(verts: np.ndarray, polys: list[list[int]]) -> dict:
    total = topology.count_defects(verts, polys)
    comps = components(verts, polys)
    intra = {k: 0 for k in ("duplicate_vertices", "duplicate_edges", "duplicate_polygons", "self_intersections")}
    hot = []
    for idx in comps:
        if len(idx) < 2:
            continue
        sv, sp = submesh(verts, polys, idx)
        c = topology.count_defects(sv, sp)
        for k in intra:
            intra[k] += c[k]
        if c["self_intersections"]:
            hot.append(c["self_intersections"])
    hot.sort(reverse=True)
    t_si = total["self_intersections"]
    i_si = intra["self_intersections"]
    return {"vertices": len(verts), "polygons": len(polys), "components": len(comps),
            "total": {k: total[k] for k in (*intra, "duplicates_and_self_intersections")},
            "intra": intra, "inter_self_intersections": t_si - i_si,
            "inter_share": round((t_si - i_si) / t_si, 6) if t_si else None,
            "components_with_intra_si": len(hot), "top_intra_si": hot[:5],
            "intra_total_upper_bound_passes": (total["duplicates_and_self_intersections"]
                                               - (t_si - i_si)) <= LIMIT}


def inject(verts: np.ndarray, polys: list[list[int]]):
    """Copy the largest component, shift it by half its bbox diagonal along x through itself."""
    comps = sorted(components(verts, polys), key=len, reverse=True)
    sv, sp = submesh(verts, polys, comps[0])
    shift = np.array([(sv[:, 0].max() - sv[:, 0].min()) / 2 + 3 * TOL, 0.0, 0.0])
    n = len(verts)
    return np.vstack([verts, sv + shift]), polys + [[v + n for v in p] for p in sp]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zip", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--official", type=Path)
    ap.add_argument("--inject", action="store_true")
    a = ap.parse_args(argv)
    if a.out.exists() or a.out.resolve() == a.zip.resolve():
        print(f"refuse: {a.out} exists or aliases the input")
        return 2
    zip_bytes = a.zip.read_bytes()
    official = {}
    if a.official:
        for m in json.loads(a.official.read_text(encoding="utf-8"))["members"]:
            for mesh in m["meshes"]:
                official[(Path(m["member"]).name, mesh["name"])] = mesh["topology"]
    out = {"zip": a.zip.name, "zip_sha256": hashlib.sha256(zip_bytes).hexdigest(), "members": []}
    t0 = time.perf_counter()
    with zipfile.ZipFile(a.zip) as zf:
        for name in sorted(n for n in zf.namelist() if n.lower().endswith(".fbx")):
            data = zf.read(name)
            rec = {"member": name, "sha256": hashlib.sha256(data).hexdigest(), "meshes": []}
            try:
                meshes = archive_diff.scene(data)
            except Exception as exc:  # unsupported member (e.g. lights): recorded, not measured
                rec["not_measured"] = f"{type(exc).__name__}: {exc}"[:200]
                out["members"].append(rec)
                continue
            unit = fbx_units(data).get("unit_scale_factor") or 1.0
            for mname, m in meshes.items():
                if mname.startswith("UCX_"):
                    continue
                verts = np.asarray(m["verts"], dtype=np.float64) * (float(unit) / 100.0)
                polys = [list(p) for p in m["polygons"]]
                row = {"name": mname, "unit_scale_factor": unit, **split(verts, polys)}
                ref = official.get((Path(name).name, mname))
                if ref and "error" not in ref:
                    row["official_total"] = ref["duplicates_and_self_intersections"]
                    row["parity"] = ref["duplicates_and_self_intersections"] == row["total"]["duplicates_and_self_intersections"]
                if a.inject and row["components"] > 1:
                    iv, ip = inject(verts, polys)
                    row["inject"] = split(iv, ip)
                rec["meshes"].append(row)
                print(name, mname, row["polygons"], "comps", row["components"], "total",
                      row["total"]["duplicates_and_self_intersections"], "official", row.get("official_total"),
                      "inter_si", row["inter_self_intersections"], "share", row["inter_share"],
                      "inject_inter", row.get("inject", {}).get("inter_self_intersections"), flush=True)
            out["members"].append(rec)
    out["wall_s"] = round(time.perf_counter() - t0, 3)
    if a.zip.read_bytes() != zip_bytes:
        print("refuse: input changed during the run")
        return 2
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wall_s", out["wall_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
