"""Compact, geometry-only preview of a synthetic facade, optionally using linked Blender meshes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from dt_ai.continuity import studio
from dt_ai.core import build
from dt_ai.core.io import file_sha256, read_json, write_json
from dt_ai.core.publication import rename_new
from dt_ai.geometry import facade


def preview(job, output, *, blender=None):
    root, output = Path(job).absolute(), Path(output).absolute()
    if (root.resolve() != root or output.resolve() != output or output.exists()
            or output.is_relative_to(root)):
        raise ValueError("expected physical job and unused separate output directory")
    pins, model, spec, _ = studio._inputs(root)
    if not spec or not spec["panels"] or len({p["id"] for p in spec["panels"]}) != len(spec["panels"]):
        raise ValueError("expected distinct facade panels")
    approved = {m.id for m in model.registry.materials if m.status == "approved"}
    scene, checks = facade.build(spec["panels"], spec["config"], read_json(studio.STANDARD.read_bytes()),
                                 instances=True)
    scene["material_map"] = spec["material_map"]
    for mesh in scene["meshes"]:
        face_ids, start = [], 0
        for size in mesh["polygon_sizes"]:
            ids = mesh["material_ids"][start:start+size-2]
            if len(set(ids)) != 1 or scene["material_map"].get(str(ids[0])) not in approved:
                raise ValueError("ambiguous or unapproved material")
            face_ids.append(ids[0])
            start += size-2
        mesh["face_ids"] = face_ids
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp)/"preview"
        stage.mkdir()
        src = stage/"scene.json"
        src.write_text(json.dumps(scene, allow_nan=False, separators=(",", ":")), encoding="utf-8")
        write_json(stage/"panels.json", checks)
        report = dict(panels=len(checks), objects=len(scene["objects"]), meshes=len(scene["meshes"]),
                      panel_types=scene["panel_types"], scene_sha256=file_sha256(src), delivery_passed=False)
        if blender:
            blend = stage/"instances.blend"
            request = dict(operation="instances", scene=str(src), blend=str(blend), result=str(Path(tmp)/"audit.json"))
            audit = build.run_blender(blender, studio.ROOT, request, Path(tmp)/"logs")
            if (not audit["reopened"] or audit["blend_sha256"] != file_sha256(blend)
                    or any(audit[k] != report[k] for k in ("meshes", "objects"))):
                raise ValueError("inconsistent Blender instance readback")
            report["audit"] = audit
        studio._assert_current(root, pins)
        write_json(stage/"preview.json", report)
        rename_new(stage, output)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--blender")
    args = p.parse_args()
    try:
        print(json.dumps(preview(args.job, args.output, blender=args.blender)))
    except (ValueError, OSError, KeyError, RuntimeError, TypeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
