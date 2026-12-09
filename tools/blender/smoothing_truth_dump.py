"""new-case: dump a reference smoothing (Artem's NPM .blend / delivery FBX) as world-space meshes + hard edges (#2252).

One JSON line per mesh object: name, world-space verts, polygons, `hard` = raw edges whose corner normals split
(what a renderer shows: sharp_edge marks, flat faces or custom normals), `sharp_attr` = edges marked sharp,
`boundary` = edges with one face. For an FBX also the file's LayerElementSmoothing mapping per geometry.

  blender --background --factory-startup --python tools/blender/smoothing_truth_dump.py -- IN.blend|IN.fbx OUT.jsonl
Exit 2 on refused input/paths (missing input, OUT resolving to IN, no meshes).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402

import assign_smoothing as asg  # noqa: E402


def dump(src: Path, out: Path) -> int:
    if src.suffix.lower() == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(src))
        fbx_info = {}
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=str(src))
        fbx_info = {k: v["mapping"].decode() if isinstance(v["mapping"], bytes) else v["mapping"]
                    for k, v in asg.read_fbx_groups(src).items()}
    objs = [o for o in bpy.data.objects if o.type == "MESH" and o.data.polygons]
    if not objs:
        raise ValueError(f"{src}: no mesh objects with faces")
    tmp = out.with_name(out.name + ".partial")
    with tmp.open("w", encoding="utf-8") as fh:
        for o in objs:
            me = o.data
            mw = o.matrix_world
            sharp = {asg.sr.edge_key(*e.vertices) for e in me.edges if e.use_edge_sharp}
            ef = asg.blender_edge_faces(me)
            row = {"name": o.name, "source": str(src), "verts": [list(mw @ v.co) for v in me.vertices],
                   "faces": [list(p.vertices) for p in me.polygons],
                   "hard": sorted(asg.effective_hard(me)), "sharp_attr": sorted(sharp),
                   "boundary": sorted(e for e, fs in ef.items() if len(fs) == 1),
                   "nonmanifold": sorted(e for e, fs in ef.items() if len(fs) > 2),
                   "flat_faces": sum(1 for p in me.polygons if not p.use_smooth),
                   "custom_normals": bool(me.has_custom_normals), "fbx_smoothing_mapping": fbx_info}
            fh.write(json.dumps(row) + "\n")
            print(f"DUMP {o.name}: faces {len(me.polygons)} hard {len(row['hard'])} sharp_attr {len(sharp)} "
                  f"boundary {len(row['boundary'])} custom {row['custom_normals']}")
    os.replace(tmp, out)
    return 0


def main(argv):
    if len(argv) != 2:
        print("usage: -- IN.blend|IN.fbx OUT.jsonl", file=sys.stderr)
        return 2
    src, out = Path(argv[0]).resolve(), Path(argv[1]).resolve()
    if not src.is_file() or src.suffix.lower() not in (".blend", ".fbx"):
        print(f"refused: input {src} missing or not .blend/.fbx", file=sys.stderr)
        return 2
    if out == src or out.suffix.lower() != ".jsonl":
        print(f"refused: output {out} must be a .jsonl different from the input", file=sys.stderr)
        return 2
    try:
        return dump(src, out)
    except ValueError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
