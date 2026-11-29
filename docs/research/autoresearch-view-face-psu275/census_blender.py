"""#187 Blender sidecar: PSU275 Revit FBX -> per-mesh census (world bbox m, tris, Revit id) + #183 MV visibility.

Usage: blender -b --factory-startup --python census_blender.py -- --fbx <file.fbx> --out <out.json> [--vis 1]
The visibility function is the #183 one (`vis_blender.visibility`, loaded from --vis-src, hash-checked by the runner),
so the ray grid (STEP 0.05 m, FRONT 1.0 m, 4 faces) is unchanged.
"""
import importlib.util
import json
import re
import sys
import time

ID = re.compile(r"\[(\d+)\]")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    opt = {a: argv[i + 1] for i, a in enumerate(argv) if a.startswith("--") and i + 1 < len(argv)}
    import bpy
    from mathutils import Vector

    t0 = time.perf_counter()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=opt["--fbx"])
    t_import = time.perf_counter() - t0
    rows, objects = [], []
    for o in sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name):
        mw = o.matrix_world
        vs = [tuple(mw @ v.co) for v in o.data.vertices]
        if not vs:
            continue
        m = ID.search(o.name)
        rows.append({"name": o.name, "id": m.group(1) if m else None,
                     "min": [round(min(v[i] for v in vs), 4) for i in range(3)],
                     "max": [round(max(v[i] for v in vs), 4) for i in range(3)],
                     "tris": sum(len(p.vertices) - 2 for p in o.data.polygons)})
        objects.append((vs, [list(p.vertices) for p in o.data.polygons]))
    out = {"objects": rows, "import_s": round(t_import, 3), "blender": bpy.app.version_string}
    if opt.get("--vis-src"):
        spec = importlib.util.spec_from_file_location("vis183", opt["--vis-src"])
        src = open(opt["--vis-src"], encoding="utf-8").read().replace("\nmain()\n", "\n")
        mod = importlib.util.module_from_spec(spec)
        exec(compile(src, opt["--vis-src"], "exec"), mod.__dict__)
        t1 = time.perf_counter()
        hits, rays = mod.visibility(objects)
        out.update(hits=hits, rays=rays, step_m=mod.STEP, vis_s=round(time.perf_counter() - t1, 3))
    out["total_s"] = round(time.perf_counter() - t0, 3)
    with open(opt["--out"], "w", encoding="utf-8") as f:
        json.dump(out, f, sort_keys=True, ensure_ascii=False)
    print("CENSUS", len(rows), out["total_s"])


main()
