"""Round 197 (OBSERVE): per-mesh V004 topology breakdown of a delivered package ZIP.

Reads every FBX member of a ZIP through the unchanged official readback
(twinqa.scene.readback -> tools/blender/fbx_readback.py -> twinqa.geometry.topology)
and writes the per-mesh counters the V004 'topology defects' finding sums.
The ZIP is read only; members are extracted to a fresh temporary directory.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package/topo_breakdown.py ZIP OUT.json
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

KEYS = ("duplicate_vertices", "duplicate_edges", "duplicate_polygons", "self_intersections",
        "isolated_vertices", "isolated_edges", "isolated_polygons", "zero_length_edges",
        "duplicates_and_self_intersections", "tol_m")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def breakdown(zip_path: Path) -> dict:
    from twinqa.scene import readback
    out = {"zip": zip_path.name, "zip_sha256": sha256(zip_path), "members": []}
    with zipfile.ZipFile(zip_path) as zf, tempfile.TemporaryDirectory() as tmp:
        for name in sorted(n for n in zf.namelist() if n.lower().endswith(".fbx")):
            target = Path(tmp) / Path(name).name
            target.write_bytes(zf.read(name))
            t0 = time.perf_counter()
            try:
                rb = readback(target)
            except Exception as exc:  # recorded, not hidden: the official run reports it too
                rb = {"meshes": [], "error": f"{type(exc).__name__}: {str(exc)[:300]}"}
            wall = time.perf_counter() - t0
            meshes = []
            for mesh in rb.get("meshes", []):
                topo = mesh.get("topology") or {}
                meshes.append({"name": mesh.get("name"),
                               "vertices": mesh.get("vertices") or mesh.get("vertex_count"),
                               "polygons": mesh.get("polygons") or mesh.get("polygon_count"),
                               "topology": {k: topo.get(k) for k in KEYS} if "error" not in topo
                               else {"error": topo["error"]}})
            out["members"].append({"member": name, "sha256": sha256(target),
                                   "readback_s": round(wall, 3), "meshes": meshes,
                                   "error": rb.get("error")})
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    zip_path, out = Path(argv[0]), Path(argv[1])
    if out.exists() or out.resolve() == zip_path.resolve():
        print(f"refuse: {out} exists or aliases the input")
        return 2
    before = sha256(zip_path)
    data = breakdown(zip_path)
    if sha256(zip_path) != before:
        print("refuse: input changed during readback")
        return 2
    out.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    for m in data["members"]:
        for mesh in m["meshes"]:
            t = mesh["topology"]
            print(m["member"], mesh["name"], mesh["vertices"], mesh["polygons"],
                  {k: t.get(k) for k in KEYS[:4]} if "error" not in t else t)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
