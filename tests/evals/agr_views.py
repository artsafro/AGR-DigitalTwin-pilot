"""Pattern: new-case. Optional six-view BlenderProc comparison of synthetic AGR mesh dumps.

Run inside Blender 4.4.3 with the same reference in both renders. Compare saved
material masks and camera-space depth outside Blender using the AGR environment.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np


def render(deps, reference, candidate, out):
    sys.path.append(str(deps.resolve()))
    os.environ["OUTSIDE_OF_THE_INTERNAL_BLENDER_PYTHON_ENVIRONMENT_BUT_IN_RUN_SCRIPT"] = "1"
    import blenderproc
    import bpy
    from blenderproc.api import camera, renderer
    from blenderproc.python.utility.Initializer import init
    from blenderproc.python.utility.SetupUtility import SetupUtility
    from mathutils import Vector

    out.mkdir(parents=True)
    SetupUtility.setup_utility_paths(str(out.resolve()))
    init()
    renderer.set_render_devices(use_only_cpu=True)
    renderer.set_max_amount_of_samples(1)
    renderer.set_denoiser(None)
    ref, model = [json.loads(p.read_bytes()) for p in (reference, candidate)]
    if ref["units"] != "m" or model["units"] != "m":
        raise ValueError("expected AGR mesh dumps in metres")
    for part in model["meshes"]:
        groups = {}
        for face, mid in zip(part["triangles"], part["material_ids"], strict=True):
            if type(mid) is not int or mid <= 0:
                raise ValueError("expected positive material IDs")
            groups.setdefault(mid, []).append(face)
        for mid, faces in groups.items():
            mesh = bpy.data.meshes.new(f"ID_{mid}")
            mesh.from_pydata(part["vertices"], [], faces)
            mesh.update()
            obj = bpy.data.objects.new(mesh.name, mesh)
            bpy.context.collection.objects.link(obj)
            obj["category_id"] = mid

    xyz = np.asarray([v for m in ref["meshes"] for v in m["vertices"]])
    center = Vector((xyz.min(axis=0) + xyz.max(axis=0)) / 2)
    distance = float(np.linalg.norm(np.ptp(xyz, axis=0))) * 1.6
    camera.set_intrinsics_from_K_matrix(np.array([[220.,0,127.5],[0,220.,95.5],[0,0,1.]]), 256, 192)
    poses = []
    for axis in [(0,-1,0), (1,0,0), (0,1,0), (-1,0,0), (1,-1,1), (-1,1,1)]:
        direction = Vector(axis).normalized()
        pose = (-direction).to_track_quat("-Z", "Y").to_matrix().to_4x4()
        pose.translation = center + direction * distance
        poses.append(np.array(pose))
        camera.add_camera_pose(poses[-1])
    renderer.enable_depth_output(activate_antialiasing=False)
    renderer.enable_segmentation_output(map_by=["category_id"], default_values={"category_id":0})
    data = renderer.render(verbose=True)
    np.savez_compressed(out / "views.npz", masks=data["category_id_segmaps"], depth=data["depth"],
                        poses=poses, versions=[bpy.app.version_string, blenderproc.__version__])


def compare(reference, candidate):
    with np.load(reference) as a, np.load(candidate) as b:
        if (a["poses"].shape != (6,4,4) or not np.isfinite(a["poses"]).all()
                or not np.array_equal(a["poses"], b["poses"])
                or not np.array_equal(a["versions"], b["versions"])):
            raise ValueError("incompatible render settings")
        mask, other = a["masks"], b["masks"]
        depth, actual = a["depth"], b["depth"]
        if any(x.shape != (6,192,256) for x in (mask,other,depth,actual)):
            raise ValueError("expected six full frames")
        for labels in (mask, other):
            if not np.isfinite(labels).all() or np.any(labels < 0) or np.any(labels != np.floor(labels)):
                raise ValueError("invalid category mask")
        errors = []
        for i in range(6):
            fg = mask[i] > 0
            if (not fg.any() or not np.isfinite(depth[i][fg]).all() or not np.isfinite(actual[i][fg]).all()
                    or np.any(depth[i][fg] <= 0) or np.any(actual[i][fg] <= 0)):
                raise ValueError("missing depth coverage")
            errors.append({"mask_pixels_changed": int((mask[i] != other[i]).sum()),
                           "depth_max_m": float(np.max(np.abs(depth[i][fg] - actual[i][fg])))})
        return {"versions": a["versions"].tolist(), "views": errors,
                "ok": all(not x["mask_pixels_changed"] and x["depth_max_m"] <= 0.001 for x in errors)}


if __name__ == "__main__":
    if "--" in sys.argv:
        render(*map(Path, sys.argv[sys.argv.index("--") + 1:]))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("reference", type=Path)
        parser.add_argument("candidate", type=Path)
        args = parser.parse_args()
        report = compare(args.reference, args.candidate)
        print(json.dumps(report, indent=2))
        sys.exit(0 if report["ok"] else 1)
