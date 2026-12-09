"""Blender side of the stage-3 outer contour (#2245): plan sections of a source model at given heights.

Pattern: n/a | new-case: read-only horizontal sections (xy segments) of every mesh of a source FBX/.blend at the
requested z, the input of outer_contour.py when a job has no per-layer readback.

blender -b --factory-startup --python tools/methods/body/source_sections_blender.py -- SRC NEW.json Z [Z ...]
        [--exclude REGEX]
For #2264, replace `NEW.json Z [Z ...]` with `NEW.npy --triangles` for world-metre triangle readback.

SRC is an FBX (imported into an empty scene) or a .blend (opened read-only, never saved). NEW.json (schema
`body-sections/1`): {"schema", "source", "sha256", "exclude", "sections": {"<z>": [[x0, y0, x1, y1], ...]},
"objects_cut": {"<z>": n}, "excluded": [names]}. Every mesh object is cut (world space, metres) unless its name
matches --exclude (the job states that regex; nothing is excluded by default and nothing by a built-in list).
NEW.json must not exist and must not be SRC. Blender 5.1.2 crashes on some Revit FBX imports: use Blender 4.4.
"""
import hashlib
import json
import os
import re
import sys

import bpy  # noqa: E402
import numpy as np  # noqa: E402


def _args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    dump = "--triangles" in argv
    if dump:
        argv.remove("--triangles")
    exclude = None
    if "--exclude" in argv:
        i = argv.index("--exclude")
        exclude = argv[i + 1]
        del argv[i:i + 2]
    if (dump and len(argv) != 2) or (not dump and len(argv) < 3):
        raise ValueError("usage: ... -- SRC (NEW.json Z [Z ...] | NEW.npy --triangles) [--exclude REGEX]")
    src, out, zs = argv[0], argv[1], [float(z) for z in argv[2:]]
    src, out = os.path.realpath(src), os.path.realpath(out)
    if os.path.lexists(out) or os.path.normcase(out) == os.path.normcase(src):
        raise ValueError("refused: output exists or is source")
    if not src.lower().endswith((".fbx", ".blend")) or not out.lower().endswith(".npy" if dump else ".json"):
        raise ValueError("refused: unsupported input or output extension")
    if not all(np.isfinite(zs)) or len(set(zs)) != len(zs):
        raise ValueError("refused: section levels must be finite and unique")
    return src, out, zs, (re.compile(exclude) if exclude else None), dump


def cut(tris, z):
    """(n, 3, 3) world triangles -> (m, 4) xy segments where the plane z crosses them (touching gives none)."""
    d = tris[:, :, 2] - z
    hit = (d.min(1) < 0) & (d.max(1) > 0)
    out = []
    for t, dd in zip(tris[hit], d[hit]):
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (dd[i] < 0) != (dd[j] < 0):
                s = dd[i] / (dd[i] - dd[j])
                pts += list((t[i] + s * (t[j] - t[i]))[:2])
        if len(pts) == 4 and (pts[0], pts[1]) != (pts[2], pts[3]):
            out.append([round(float(v), 4) for v in pts])
    return out


def _digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    src, out, zs, exclude, dump = _args()
    sha = _digest(src)
    if src.lower().endswith(".blend"):
        bpy.ops.wm.open_mainfile(filepath=src)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if bpy.ops.import_scene.fbx(filepath=src, use_image_search=False) != {'FINISHED'}:
            raise ValueError("FBX import failed")
    dg = bpy.context.evaluated_depsgraph_get()
    sections = {str(z): [] for z in zs}
    counts = {str(z): 0 for z in zs}
    excluded, blocks, empty_meshes = [], [], []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        if exclude and exclude.search(ob.name):
            excluded.append(ob.name)
            continue
        ob_eval = ob.evaluated_get(dg)
        me = ob_eval.to_mesh()
        me.calc_loop_triangles()
        n = len(me.loop_triangles)
        if n:
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            mw = np.array(ob_eval.matrix_world)
            co = co @ mw[:3, :3].T + mw[:3, 3]
            idx = np.empty(n * 3, np.int64)
            me.loop_triangles.foreach_get("vertices", idx)
            tris = co[idx.reshape(-1, 3)]
            if not np.isfinite(tris).all():
                raise ValueError(f"non-finite triangle in {ob.name}")
            if dump:
                blocks.append(tris)
            for z in zs:
                segs = cut(tris, z)
                if segs:
                    sections[str(z)] += segs
                    counts[str(z)] += 1
        else:
            empty_meshes.append(ob.name)
        ob_eval.to_mesh_clear()
    if _digest(src) != sha:
        raise ValueError("source changed during readback")
    if dump:
        if not blocks:
            raise ValueError("no measured triangles")
        tris = np.concatenate(blocks)
        with open(out, "xb") as stream:
            np.save(stream, tris, allow_pickle=False)
        print("TRIANGLES", json.dumps({"source": src, "sha256": sha, "readback_sha256": _digest(out),
                                       "blender": bpy.app.version_string, "units": "m",
                                       "triangles": len(tris), "included_meshes": len(blocks),
                                       "excluded_by_regex": sorted(excluded),
                                       "meshes_without_faces": sorted(empty_meshes)}))
        return
    rep = {"schema": "body-sections/1", "source": src, "sha256": sha,
           "exclude": exclude.pattern if exclude else None, "sections": sections, "objects_cut": counts,
           "excluded": sorted(excluded)}
    with open(out, "x", encoding="utf-8") as fh:
        json.dump(rep, fh)
    print("SECTIONS", json.dumps({z: len(s) for z, s in sections.items()}), "excluded", len(excluded))


main()
