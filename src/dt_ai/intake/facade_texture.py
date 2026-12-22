"""Pattern: new-case. Prepare NPM review textures with an explicit method and pinned source data."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from dt_ai.core.incremental import BuildRun, add_options
from dt_ai.core.publication import rename_new
from dt_ai.geometry.facade import build
from dt_ai.intake.facade import ROOT, _digest, _read
from dt_ai.intake.facade_maps import map_facade
from dt_ai.intake.transfer_review import _building
from dt_ai.parts.gate1 import require_bound_write


def _write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")


def prepare(building, mesh, recipe, target, blender=None, *, cache_dir=None, profile_run=False):
    run = BuildRun("facade-texture", target, cache_dir, profile_run)
    require_bound_write(building, mesh, recipe, outputs=run.outputs)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    standard = ROOT / "library/windows/standard.json"
    inputs = {p: _digest(p) for p in (building, mesh, recipe, standard)}

    def source(name):
        p = recipe.parent / name
        if p not in inputs:
            require_bound_write(p, outputs=run.outputs)
            inputs[p] = _digest(p)
        return p

    model, panels, _ = _building(building)
    plan = _read(recipe)
    if model["parameters"].get("variant") != "npm":
        raise ValueError("expected a measured NPM building")
    data, _ = build(list(panels.values()), model["parameters"], _read(standard), run=run)
    if data != _read(mesh):
        raise ValueError("mesh differs from NPM measurements")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        resolved, previous, adaptive = plan, {}, None
        if plan["method"] == "auto":
            from dt_ai.intake import facade_adaptive
            resolved, previous, adaptive = facade_adaptive.resolve(plan, panels, source)
        with run.stage("map-facade"):
            rects, paths, library, baked = map_facade(
                model, panels, data, resolved, source, folder, run=run, previous=previous)
        maps = {k: dict(file=p.name, sha256=_digest(p)) for k, p in paths.items()}
        _write(folder / "mesh.json", data)
        frames = {}
        offset = model["parameters"].get("mesh_origin_m", [0, 0, 0])
        for i, (name, panel) in enumerate(panels.items()):
            parts = [f"wall_{i}"] + [
                f"window_{i}_{j}" for j, op in enumerate(panel["openings"]) if op["kind"] == "window"
            ]
            frames[name] = dict(
                parts=parts,
                size_m=panel["size_m"],
                outward=panel["outward"],
                origin=(np.asarray(panel["origin_m"]) - offset).tolist(),
            )
        layout = dict(
            frames=frames,
            schema="agr-facade-texture/1",
            method=plan["method"],
            size=plan["size"],
            regions=rects,
            maps=maps,
            mesh_sha256=_digest(folder / "mesh.json"),
            building_sha256=inputs[building],
            source_mesh_sha256=inputs[mesh],
            recipe_sha256=inputs[recipe],
            standard_sha256=inputs[standard],
            assets=[v for k, v in inputs.items() if k not in (building, mesh, recipe, standard)],
            delivery_passed=False,
        )
        if adaptive:
            facade_adaptive.describe(adaptive, previous, rects)
            layout["adaptive"] = adaptive
        if baked:
            layout["baked_regions"] = baked
        if library:
            layout["library"] = library
        _write(folder / "layout.json", layout)
        if blender:
            from dt_ai.intake import facade_readback as review

            fbx = folder / "npm.fbx"
            with run.stage("blender-export"):
                review.blender(
                    blender,
                    "tools/export/export_mesh_blender.py",
                    "--facade",
                    folder / "mesh.json",
                    folder / "npm.blend",
                    fbx,
                )
            with run.stage("fbx-readback"):
                report, previews = review.check(folder, fbx, blender)
            if report["status"] != "match":
                raise ValueError(f"FBX readback failed: {str(report)[:1300]}")
            _write(folder / "review.json", report)
            (folder / "review.html").write_text(review.page(report, previews), encoding="utf-8")
        if any(_digest(p) != sha for p, sha in inputs.items()):
            raise ValueError("source changed during preparation")
        require_bound_write(*inputs, outputs=run.outputs)
        run.finish(folder)
        rename_new(folder, target)
    return dict(status="prepared", method=plan["method"], regions=len(rects), delivery_passed=False)


def main(argv):
    parser = argparse.ArgumentParser(prog="agr facade-texture", description=__doc__)
    for name in ("building", "mesh", "recipe", "target"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--blender")
    add_options(parser)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(prepare(**vars(args))))
        return 0
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OSError,
        OverflowError,
        subprocess.SubprocessError,
        Image.DecompressionBombError,
    ) as exc:
        print(f"{parser.prog}: {exc}", file=sys.stderr)
        return 2
