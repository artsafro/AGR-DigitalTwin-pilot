"""Round 213 (OBSERVE): split the Moskovsky NPM v001 SM_Ground V003 skirt / V004 topology failures by material class.

Reads a copy of the delivered ZIP (SHA-256 preflight), extracts the Ground member to OUT, runs the unchanged official
readback (twinqa.scene.readback -> tools/blender/fbx_readback.py) three times in fresh Blender processes and, on the
`*_Ground` mesh, evaluates the unchanged official functions on three in-memory states:
  full     - all polygons (parity with the official finding values)
  terrain  - polygons whose material does not contain "Marking"
  marking  - only the marking polygons
plus a known-bad control `terrain_noskirt` (terrain minus *_Skirt / near-vertical polygons) that must fail the skirt.
An accepted control (Vatutino Ground v015 NPM) is read once; without marking polygons it is `not_exercised`.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r213/run.py OUT_DIR [--runs 3]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from twinqa import scene  # noqa: E402

W_ZIP = Path("G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip")
W_SHA = "ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d"
CTRL = Path("G:/Мой диск/AGR-assets/ground/v015/npm/SM_Vatutino_Ground.fbx")
LIMIT = 100
EVID = Path("G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs")
CONFIG = EVID / "site-npm-v001/assemble-config.json"
MARK_OBJ = EVID / "ground-npm-v003/markings/SM_MoskovskySosh1200_GroundMarkings/SM_MoskovskySosh1200_GroundMarkings.obj"
BLENDER_SIDE = Path(__file__).with_name("blender_r213.py")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def marking_class() -> tuple[set, dict]:
    """Attempt 2 rule (attempt 1 matched 'Marking' in the name; the packager renames slots to M_<addr>_Ground_<n>):
    the packaged slot n = position of 'Marking_White' in the assembly config's ground_slots (1-based), bound to the
    markings OBJ face count."""
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    idx = cfg["ground_slots"].index("Marking_White") + 1
    name = f"M_{cfg['address']}_Ground_{idx}"
    faces = sum(1 for line in MARK_OBJ.read_text(encoding="utf-8", errors="replace").splitlines() if line.startswith("f "))
    return {name}, {"config_sha256": sha(CONFIG), "markings_obj_sha256": sha(MARK_OBJ), "slot": idx,
                    "material": name, "markings_obj_faces": faces}


def subset(mesh: dict, keep) -> dict:
    shape = mesh["face_geometry"]
    polys = [p for i, p in enumerate(shape["polygons"]) if keep(i)]
    mats = [m for i, m in enumerate(shape["polygon_material"]) if keep(i)]
    return {**mesh, "face_geometry": {"vertices": shape["vertices"], "polygons": polys, "polygon_material": mats}}


def near_vertical(verts, poly) -> bool:
    nx, ny, nz = scene._polygon_normal(verts, poly)
    return abs(nz) < 0.05 * math.hypot(nx, ny, nz)


def state_facts(mesh: dict) -> dict:
    polys = mesh["face_geometry"]["polygons"]
    probe = scene._skirt_perimeter_drop(mesh) if polys else None
    return {"polygons": len(polys), "skirt": None if probe is None else {"status": probe[0], "drop_m": probe[1]}}


def analyse(fbx: Path, marking: set, tag: str, out_dir: Path) -> dict:
    t0 = time.perf_counter()
    rb = scene.readback(fbx)
    rb_wall = round(time.perf_counter() - t0, 3)
    meshes = rb.get("meshes", [])
    ucx = [m for m in meshes if m["name"].startswith("UCX_")]
    out = {"readback_wall_s": rb_wall, "official": {}, "states": {}}
    sk = scene._ground_skirt_finding(meshes, ucx, fbx.name)
    tp = scene._topology_finding(meshes, {"geometry": {}}, fbx.name)
    out["official"] = {"ground_skirt_depth": {"status": sk.status, "observed": sk.observed},
                       "topology_defects": {"status": tp.status, "observed": tp.observed}}
    ground = [m for m in meshes if m["name"].endswith("_Ground") and m not in ucx]
    if len(ground) != 1:
        out["error"] = f"expected one *_Ground mesh, got {[m['name'] for m in ground]}"
        return out
    g = ground[0]
    out["mesh"] = g["name"]
    out["readback_topology"] = g.get("topology")
    mats = g["face_geometry"]["polygon_material"]
    if marking == {"__name_contains_marking__"}:  # control: no assembly config, name rule only
        marking = {m for m in mats if m is not None and "marking" in str(m).lower()}
    out["marking_materials"] = sorted(marking)
    counts: dict = {}
    for m in mats:
        counts[str(m)] = counts.get(str(m), 0) + 1
    out["polygons_by_material"] = counts
    n_mark = sum(1 for m in mats if m in marking)
    out["marking_polygons"] = n_mark
    verts = g["face_geometry"]["vertices"]
    polys = g["face_geometry"]["polygons"]
    states = {"full": g}
    if n_mark:
        states["terrain"] = subset(g, lambda i: not (mats[i] in marking))
        states["marking"] = subset(g, lambda i: (mats[i] in marking))
    else:
        states["terrain"] = g
    states["terrain_noskirt"] = subset(
        g, lambda i: not (mats[i] in marking) and not str(mats[i]).endswith("_Skirt") and not near_vertical(verts, polys[i]))
    for name, mesh in states.items():
        out["states"][name] = state_facts(mesh)
    from dt_ai.core.blender_runner import run_blender
    side = out_dir / f"{tag}.topology.json"
    bt = run_blender(BLENDER_SIDE, [str(fbx), str(side), ",".join(sorted(marking))], output_json=side,
                     timeout=1800, log_path=out_dir / f"{tag}.blender.log")
    out["topology_states"] = bt
    rt = g.get("topology") or {}
    keys = ("duplicate_vertices", "duplicate_edges", "duplicate_polygons", "self_intersections",
            "duplicates_and_self_intersections")
    full = (bt.get("states") or {}).get("full", {}).get("topology") or {}
    out["parity_topology_blender_vs_readback"] = bool(full) and all(full.get(k) == rt.get(k) for k in keys)
    if n_mark and full:
        st = bt["states"]
        si = {k: st[k]["topology"]["self_intersections"] for k in ("full", "terrain", "marking")}
        out["si_cross_pairs"] = si["full"] - si["terrain"] - si["marking"]
        total = full["duplicates_and_self_intersections"]
        terrain_total = st["terrain"]["topology"]["duplicates_and_self_intersections"]
        out["terrain_v004_count"] = terrain_total
        out["share_involving_marking"] = round((total - terrain_total) / total, 6) if total else None
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--runs", type=int, default=3)
    a = ap.parse_args(argv)
    if a.out.exists():
        print(f"refuse: {a.out} exists")
        return 2
    a.out.mkdir(parents=True)
    t_all = time.perf_counter()
    got = sha(W_ZIP)
    if got != W_SHA:
        print(f"refuse: W sha {got} != {W_SHA}")
        return 2
    wz = a.out / W_ZIP.name
    shutil.copyfile(W_ZIP, wz)
    with zipfile.ZipFile(wz) as zf:
        member = [n for n in zf.namelist() if n.endswith("_Ground.fbx")]
        assert len(member) == 1, member
        fbx = a.out / Path(member[0]).name
        fbx.write_bytes(zf.read(member[0]))
    marking, binding = marking_class()
    receipt = {"round": 213, "w_zip_sha256": got, "w_member": member[0], "w_member_sha256": sha(fbx),
               "marking_binding": binding, "runs": []}
    for r in range(a.runs):
        res = analyse(fbx, marking, f"W_run{r + 1}", a.out)
        res["marking_binding_ok"] = res.get("marking_polygons") == binding["markings_obj_faces"]
        receipt["runs"].append(res)
        (a.out / f"W_run{r + 1}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(f"W run {r + 1}: {json.dumps({k: res.get(k) for k in ('readback_wall_s', 'parity_topology_blender_vs_readback', 'marking_binding_ok', 'share_involving_marking', 'si_cross_pairs', 'terrain_v004_count')})}")
    for r in receipt["runs"]:
        r.get("topology_states", {}).pop("source", None)
    keys = [json.dumps({k: v for k, v in r.items() if k != "readback_wall_s"}, sort_keys=True, default=str)
            for r in receipt["runs"]]
    receipt["deterministic"] = len(set(keys)) == 1
    if CTRL.exists():
        ctrl = a.out / CTRL.name
        shutil.copyfile(CTRL, ctrl)
        receipt["control"] = {"path": str(CTRL), "sha256": sha(ctrl), **analyse(ctrl, {"__name_contains_marking__"}, "control", a.out)}
        receipt["control"]["exercised"] = receipt["control"].get("marking_polygons", 0) > 0
    else:
        receipt["control"] = {"path": str(CTRL), "not_measured": "missing"}
    receipt["wall_s"] = round(time.perf_counter() - t_all, 3)
    (a.out / "receipt.json").write_text(json.dumps(receipt, indent=1, default=str), encoding="utf-8")
    print("deterministic", receipt["deterministic"], "wall", receipt["wall_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
