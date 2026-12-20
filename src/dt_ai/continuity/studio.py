"""Coordinate synthetic geometry, maps, UV and an independently checked development export."""
from __future__ import annotations

import argparse
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from functools import partial
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time

import numpy as np
from PIL import __version__ as pillow_version

from adapters.max.agr_tools import passport_core, windowgen_core
from dt_ai.continuity import rectangles, registry, reuse, session as workers_bridge, strategy as routing
from dt_ai.continuity import toolbox as library
from dt_ai.continuity.memory import Mnemos
from dt_ai.continuity.performance import profile
from dt_ai.core import blender_runner, build, incremental
from dt_ai.core.incremental import BuildRun
from dt_ai.core.io import digest, json_bytes, read_json, write_json
from dt_ai.core.models import BuildJob
from dt_ai.core.profiles import load_profiles
from dt_ai.core.publication import rename_new
from dt_ai.geometry import assemblies, facade, uv
from dt_ai.materials import textures
from dt_ai.validate import bundle

ROOT = Path(__file__).resolve().parents[3]
STANDARD = ROOT / "library/windows/standard.json"
LESSONS = {
    "geometry": "Verify the approved panel inputs and the material map before building quads.",
    "textures": "Verify material approval and profile hashes before generating maps.",
    "uv": "Check both dimensions of each face against the UDIM density bounds.",
    "export": "Check the Blender executable and export to an unused directory.",
    "audit": "Read both FBX files back and verify triangle, UV and texture bindings.",
}


def _inputs(root):
    passport, source, raw, pins = registry.project(root, content=True)
    job = BuildJob.model_validate(read_json(raw))
    norm = passport["normalization"]
    if (job.project.project_id != root.name or not job.project.synthetic or norm["units"] != "m"
            or norm["scale"] != 1 or norm["up_axis"] != "Z"):
        raise ValueError("expected matching synthetic metre-scale project")
    spec = None
    for name, checksum in job.project.inputs.items():
        data = registry.local(source.parent, name).read_bytes()
        if digest(data) != checksum:
            raise ValueError(f"input hash mismatch: {name}")
        if Path(name) == Path("facade.json"):
            if name != "facade.json":
                raise ValueError("use the exact facade.json input name")
            spec = read_json(data)
            if not isinstance(spec, dict) or set(spec) != {"panels", "config", "material_map"}:
                raise ValueError("expected a panel schedule and material mapping")
    profiles = load_profiles(ROOT)
    modules = (build, bundle, assemblies, facade, uv, textures, windowgen_core, rectangles, library, reuse,
               incremental, blender_runner, workers_bridge, routing)
    owners = [Path(m.__file__) for m in modules]
    owners.extend([Path(__file__), STANDARD, ROOT/"adapters/blender/bridge.py"])
    pins["version"] = digest(json_bytes([np.__version__, pillow_version, profiles,
                                         [digest(p.read_bytes()) for p in owners]]))
    return pins, job, spec, profiles


def geometry(job, spec, box=None):
    model = job.model_dump()
    checks = []
    if spec is not None:
        panels = spec["panels"]
        if not panels or len(set(p["id"] for p in panels)) != len(panels):
            raise ValueError("expected distinct facade panels")
        linked = bool(box and box.policy and len(panels) > 1)
        choice = None
        if box and box.strategy:
            choice = routing.select(spec, box)
            box.policy["strategy"] = choice
            linked = choice["selected"] == "linked"
            start = time.perf_counter_ns()
        mesh, checks = facade.build(panels, spec["config"], read_json(STANDARD.read_bytes()),
                                    run=box.run if box and not choice else None, instances=linked)
        if linked:
            box.policy.update(panel_types=mesh["panel_types"], meshes=len(mesh["meshes"]),
                              objects=len(mesh["objects"]))
        surfaces = []
        for m in (facade.expand_instances(mesh) if linked else mesh["meshes"]):
            for i, poly in enumerate(m["polygons"]):
                if len(poly) != 4:
                    raise ValueError("preview exporter requires quadrilateral surfaces")
                first, second = m["material_ids"][2*i:2*i+2]
                if first != second or str(first) not in spec["material_map"]:
                    raise ValueError("unmapped or ambiguous facade material")
                surfaces.append(dict(id=f"{m['name']}_{i}", material_id=spec["material_map"][str(first)],
                                     vertices=[m["vertices"][v] for v in poly]))
        if choice:
            choice["elapsed_ns"] = time.perf_counter_ns()-start
        model["master"]["surfaces"] = surfaces
        model["master"]["source"] = {"kind": "synthetic", "reference": "facade.json"}
    validated = BuildJob.model_validate(model)
    rectangles.validate(validated.master.surfaces, box)
    return validated.model_dump(), checks


def _maps(job, profiles, box=None):
    maps, allocation = build.prepare_materials(job, profiles, run=box)
    return {name: base64.b64encode(data).decode("ascii") for name, data in maps.items()}, allocation


def _layout(job, allocation, profiles, adapt):
    layout = build.assign_uv(job, allocation)
    limits = profiles["VPM_STANDARD.yaml"]["uv"]["diffuse_density_px_per_m"]
    for face in layout["surfaces"]:
        mat = layout["materials"][face["material_id"]]
        size, pad, tile = mat["vpm_size"], mat["vpm_padding"], mat["tile"]
        if adapt:
            # Local rectangular projection. Small reveals must not stretch across an entire tile.
            a, b, _, d = face["vertices"]
            w, h = math.dist(a, b), math.dist(a, d)
            density = min((limits["min"] + limits["max"])/2, (size-2*pad)/max(w, h))
            x, y = uv.tile_quad(tile, size, pad)[0]
            u, v = x+w*density/size, y+h*density/size
            face["vpm_uv"] = [[x, y], [u, y], [u, v], [x, v]]
        coords = face["vpm_uv"]
        densities = uv.edge_densities(face["vertices"], coords, size)
        if not uv.validate_uv(coords, tile, size, pad) or not all(
                limits["min"] <= n <= limits["max"] for n in densities):
            raise ValueError(f"invalid UV or texel density on {face['id']}")
    return layout


def _work(name, fn):
    start = time.perf_counter()
    try:
        return fn(), round(time.perf_counter()-start, 6)
    except Exception as exc:
        raise StepError(name, str(exc)) from exc


class StepError(RuntimeError):
    def __init__(self, step, message):
        super().__init__(f"{step}: {message}")
        self.step = step


def _report(stage, prepared, profiles, adapt, blender, box, identity, session):
    bridge = session.call if session else None
    (model, checks), (maps, allocation) = prepared
    job = BuildJob.model_validate(model)
    layout, uv_time = _work("uv", partial(_layout, job, allocation, profiles, adapt))
    assets = {k: base64.b64decode(v, validate=True) for k, v in maps.items()}
    run = BuildRun("preview", stage)
    exporter = partial(reuse.export, box.run, identity) if identity else None
    archive, export_time = _work("export", partial(build._write_bundle, ROOT, job, stage, blender, run,
                                                 assets, layout, reuse_export=exporter, bridge=bridge))
    options = {"bridge": bridge} if bridge else {}
    report, audit_time = _work("audit", partial(bundle.validate, ROOT, archive, stage/"audit", blender, **options))
    statuses = {item.id: item.status for item in report.checks if item.id.startswith("C")}
    expected = {"C001": "pass", "C002": "pass", "C003": "pass", "C004": "pass" if blender else "not_run"}
    if statuses != expected or any(c.status == "fail" for c in report.checks):
        raise StepError("audit", str([c.observed for c in report.checks if c.status == "fail"]))
    write_json(stage/"facade-checks.json", checks)
    return dict(checks=statuses, surfaces=len(job.master.surfaces), panels=len(checks),
                bundle_sha256=digest(archive.read_bytes()), layout_sha256=digest(json_bytes(layout)),
                seconds=dict(uv=uv_time, export=export_time, audit=audit_time))


def _assert_current(root, pins):
    if _inputs(root)[0] != pins:
        raise ValueError("inputs or generator changed while computing")


def _prepare(db, root, rev, pins, job, spec, profiles, workers, actor, task, collect, box):
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS studio(rev TEXT, task TEXT, sha TEXT, payload BLOB, "
               "actor TEXT, PRIMARY KEY(rev,task))")
    db.execute("CREATE TABLE IF NOT EXISTS observations(rev TEXT, stage TEXT, resolved_by TEXT, "
               "PRIMARY KEY(rev,stage))")
    tasks = {"geometry": partial(geometry, job, spec), "textures": partial(_maps, job, profiles)}
    if box:
        tasks = {key: partial(fn, box) for key, fn in tasks.items()}
    if task:
        tasks = {task: tasks[task]}
        # A remote worker owns no scene. Release the writer lock while computing its pure result.
        db.commit()
    results, stats = {}, {}
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="agr-preview") as pool:
        pending = {}
        for key, fn in tasks.items():
            row = db.execute("SELECT sha,payload,actor FROM studio WHERE rev=? AND task=?", (rev, key)).fetchone()
            if row:
                if digest(row[1]) != row[0]:
                    raise ValueError(f"damaged {key} checkpoint")
                results[key] = read_json(row[1])
                stats[key] = dict(actor=row[2], cached=True, sha256=row[0])
            elif collect:
                raise ValueError(f"missing {key} result for this revision")
            else:
                pending[key] = pool.submit(_work, key, fn)
        for key, future in pending.items():
            results[key], duration = future.result()
            payload = json_bytes(results[key])
            checksum = digest(payload)
            saved = db.execute("INSERT OR IGNORE INTO studio VALUES(?,?,?,?,?)", (rev, key, checksum, payload, actor))
            if saved.rowcount and key == "geometry" and box:
                # A worker may finish before another coordinator verifies the FBX pair.
                checkpoints = {"trial": box.sample}
                if box.strategy:
                    checkpoints["strategy"] = box.policy["strategy"]
                if box.run.pending:
                    checkpoints["panels"] = box.run.checkpoint()
                for label, value in checkpoints.items():
                    if value is not None:
                        raw = json_bytes(value)
                        db.execute("INSERT OR REPLACE INTO studio VALUES(?,?,?,?,?)",
                                   (rev, label, digest(raw), raw, actor))
            if not saved.rowcount:
                existing = db.execute("SELECT sha,actor FROM studio WHERE rev=? AND task=?", (rev, key)).fetchone()
                if existing[0] != checksum:
                    raise ValueError("conflicting worker result")
                stats[key] = dict(actor=existing[1], cached=True, sha256=checksum)
            else:
                stats[key] = dict(actor=actor, cached=False, seconds=duration, sha256=checksum)
    if box and "geometry" in stats and stats["geometry"]["cached"]:
        if box.strategy:
            row = db.execute("SELECT sha,payload FROM studio WHERE rev=? AND task='strategy'", (rev,)).fetchone()
            if not row or digest(row[1]) != row[0]:
                raise ValueError("damaged strategy checkpoint")
            box.policy["strategy"] = read_json(row[1])
        row = db.execute("SELECT sha,payload FROM studio WHERE rev=? AND task='panels'", (rev,)).fetchone()
        if row and digest(row[1]) == row[0]:
            box.run.restore(read_json(row[1]))
        row = db.execute("SELECT sha,payload FROM studio WHERE rev=? AND task='trial'", (rev,)).fetchone()
        if row and digest(row[1]) == row[0]:
            box.sample = read_json(row[1])
    _assert_current(root, pins)
    db.commit()
    return [results[k] for k in tasks], stats


async def _finish(db, root, output, rev, pins, prepared, profiles, adapt, blender, box, session):
    db.execute("BEGIN IMMEDIATE")
    _assert_current(root, pins)
    row = db.execute("SELECT sha,payload FROM studio WHERE rev=? AND task=?", (rev, str(output))).fetchone()
    identity = stamp = None
    bypass = box and box.bypass and blender and not row
    if bypass:
        stamp = _work("export", partial(reuse.blender_stamp, blender))[0]
    elif box and blender:
        identity, stamp = _work("export", partial(reuse.blender_id, blender))[0]
    if row:
        if digest(row[1]) != row[0]:
            raise ValueError("damaged export receipt")
        result = read_json(row[1])
        if result["fbx"] != bool(blender):
            raise ValueError("use a new destination for a different export mode")
        if "blender_id" in result and not box:
            identity, stamp = _work("export", partial(reuse.blender_id, blender))[0]
        if result.get("blender_id") != identity:
            raise ValueError("use a new destination for a different Blender executable")
        for name, sha in result["files"].items():
            if digest(registry.local(output, name).read_bytes()) != sha:
                raise ValueError("export changed since verification")
        db.commit()
        return dict(result, reused=True)
    if output.exists() or output.is_symlink():
        raise ValueError("use a new output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage, final = Path(tmp)/"build", Path(tmp)/"checked"
        report = partial(_report, stage, prepared, profiles, adapt, blender, box, identity, session)
        if bypass:
            # No FBX cache entry can be used. Overlap fingerprinting with the fresh export.
            with ThreadPoolExecutor(max_workers=1) as pool:
                fingerprint = pool.submit(_work, "export", partial(reuse.blender_id, blender))
                result = await asyncio.to_thread(report)
                (identity, observed), _ = fingerprint.result()
                if observed != stamp:
                    raise ValueError("Blender changed before export")
        else:
            result = await asyncio.to_thread(report)
        if identity:
            if reuse.blender_stamp(blender) != stamp:
                raise ValueError("Blender changed during export")
            result["blender_id"] = identity
        final.mkdir()
        # Native work files contain temporary paths. Publish only the self-contained archive and QA.
        for name in ("development_bundle.zip", "facade-checks.json", "audit"):
            (stage/name).rename(final/name)
        _assert_current(root, pins)
        result.update(fbx=bool(blender), reused=False, lessons=[])
        if blender:
            failed = db.execute("SELECT stage FROM observations WHERE rev=? AND resolved_by IS NULL", (rev,))
            result["lessons"] = [dict(stage=k, advice=LESSONS[k]) for k, in failed.fetchall()]
            db.execute("UPDATE observations SET resolved_by=? WHERE rev=? AND resolved_by IS NULL",
                       (result["bundle_sha256"], rev))
        write_json(final/"preview.json", dict(result, revision=rev, delivery_passed=False))
        result["files"] = {p.relative_to(final).as_posix(): digest(p.read_bytes())
                           for p in final.rglob("*") if p.is_file()}
        payload = json_bytes(result)
        db.execute("INSERT INTO studio VALUES(?,?,?,?,?)",
                   (rev, str(output), digest(payload), payload, "coordinator"))
        rename_new(final, output)
        db.commit()
    return result


async def coordinate(job_dir, output, *, actor, workers=2, memory=None, blender=None, pause=False, revision=None,
                     dispatch=None, task=None, collect=False, toolbox=None, auto=False, session=None, strategy=None):
    started = time.perf_counter()
    root, output = Path(job_dir).absolute(), Path(output).absolute()
    if (root != root.resolve() or output != output.resolve() or output.is_relative_to(root)
            or not re.fullmatch("[a-zA-Z0-9_.-]{1,64}", actor) or workers not in (1, 2)):
        raise ValueError("expected a physical job, separate output, actor and one or two workers")
    pins, job, spec, profiles = _inputs(root)
    scope = digest(json_bytes(["studio", str(root)]))[:24]
    if strategy is not None:
        if strategy not in routing.MODES or spec is None:
            raise ValueError("a geometry strategy requires a facade and a supported mode")
        auto = True
    if auto and toolbox is None:
        raise ValueError("automatic reuse requires --toolbox")
    rev = digest(json_bytes([pins, scope, strategy or "auto"] if auto else [pins, scope]))
    if revision is not None and revision != rev:
        raise ValueError("stale studio revision")
    if sum(map(bool, (dispatch, task, collect))) > 1:
        raise ValueError("choose one coordination operation")
    box = library.Toolbox(toolbox, pins["version"], root, output) if toolbox is not None else None
    if auto:
        box.automatic(job, spec)
        box.strategy = strategy
    if dispatch:
        if len(dispatch) != 2 or len(set(dispatch)) != 2 or not all(
                re.fullmatch("[a-zA-Z0-9_.-]{1,64}", label) for label in dispatch):
            raise ValueError("expected two distinct agent labels")
        prefix = [sys.executable, "-m", "dt_ai.continuity.studio", str(root), str(output), "--revision", rev]
        if box:
            prefix.extend(["--toolbox", str(box.root)])
        if strategy:
            prefix.extend(["--strategy", strategy])
        elif auto:
            prefix.append("--auto")
        return dict(revision=rev, delivery_passed=False, assignments=[
            dict(task=key, actor=label, argv=prefix+["--actor", label, "--task", key])
            for key, label in zip(("geometry", "textures"), dispatch, strict=True)],
            collect=prefix+["--actor", actor, "--collect"])
    if (task or collect) and not revision:
        raise ValueError("worker and collection calls require a pinned revision")
    if task is not None and task not in ("geometry", "textures"):
        raise ValueError("unknown worker operation")
    dbfile = root/".agr-preview.sqlite"
    if dbfile.is_symlink() or (dbfile.exists() and (not dbfile.is_file() or dbfile.stat().st_nlink != 1)):
        raise ValueError("unsafe studio journal")
    kind = "Facade" if spec is not None else "Master"
    method = "AGRStudio" + kind + pins["version"][:12]
    recipe = f"{kind} quads with NPM atlas and VPM UDIM. Verify both exports by independent FBX import."
    result = dict(revision=rev, inputs=pins, actor=actor, workers=workers, delivery_passed=False)
    with closing(sqlite3.connect(dbfile, timeout=5)) as db:
        try:
            prepare_start = time.perf_counter()
            prepared, stats = _prepare(db, root, rev, pins, job, spec, profiles, workers, actor, task, collect, box)
            preparation = time.perf_counter()-prepare_start
            result["tasks"] = stats
            if box:
                result["toolbox"] = box.report()
            if task:
                return dict(result, next_tool="collect")
            token = digest(json_bytes([rev, *[item["sha256"] for item in stats.values()]]))
            marker = f"AGR studio {token} prepared. Next operation UV."
            connection = memory.session(scope, actor) if memory else nullcontext()
            async with connection as channel:
                message = dict(method=method, advice=recipe, lessons=LESSONS)
                if channel:
                    result["entry"] = await channel.exchange(previous=marker, current=None, **message)
                    result["precautions"] = [LESSONS[k] for k in result["entry"].get("prior_recoveries", [])]
                current = marker
                if not pause:
                    exported = await _finish(db, root, output, rev, pins, prepared, profiles, spec is not None, blender, box, session)
                    result["export"] = exported
                    if box:
                        try:
                            result["toolbox"].update(box.run.metrics())
                            result["toolbox"]["recipe"] = box.learn(job, profiles, prepared[1][0], exported)
                            if result["toolbox"]["recipe"]:
                                box.run.publish()
                                db.execute("DELETE FROM studio WHERE rev=? AND task='panels'", (rev,))
                                db.commit()
                        except library.DAMAGED as exc:
                            result["toolbox"]["save_error"] = str(exc)
                    current = f"AGR studio {token} preview {exported['bundle_sha256']}. No delivery approval."
                result["next_tool"] = "uv" if pause else "done"
                if channel:
                    verified = bool(not pause and blender and not exported["reused"])
                    resolved = [item["stage"] for item in exported["lessons"]] if verified else []
                    known = result["entry"].get("known_method", False)
                    result["exit"] = await channel.exchange(previous=None, current=current, resolved=resolved,
                        publish=verified, write_only=not verified or (known and not resolved),
                        **message)
                    result["mcp_calls"] = channel.calls
        except StepError as exc:
            db.rollback()
            db.execute("CREATE TABLE IF NOT EXISTS observations(rev TEXT, stage TEXT, resolved_by TEXT, "
                       "PRIMARY KEY(rev,stage))")
            db.execute("INSERT OR REPLACE INTO observations VALUES(?,?,NULL)", (rev, exc.step))
            db.commit()
            raise
    if not pause and not exported["reused"]:
        result["performance"] = profile(time.perf_counter()-started, preparation, exported["seconds"], stats)
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("job", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--actor", default="local")
    p.add_argument("--workers", type=int, choices=[1, 2], default=2)
    p.add_argument("--pause", action="store_true")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dispatch", nargs=2, metavar=("GEOMETRY_AGENT", "TEXTURE_AGENT"))
    mode.add_argument("--task", choices=["geometry", "textures"])
    mode.add_argument("--collect", action="store_true")
    p.add_argument("--revision")
    p.add_argument("--blender")
    p.add_argument("--strategy", choices=routing.MODES, help="facade geometry selection, implies --auto")
    p.add_argument("--auto", action="store_true", help="use local templates and selective FBX admission")
    p.add_argument("--toolbox", type=Path, help="trusted local synthetic recipe directory")
    p.add_argument("--mnemos", type=Path)
    p.add_argument("--store", type=Path)
    p.add_argument("--share-methods", action="store_true")
    a = p.parse_args(argv)
    if (a.task or a.dispatch) and (a.blender or a.mnemos or a.pause):
        p.error("only the coordinator may request memory, pause or Blender during collection")
    if bool(a.mnemos) != bool(a.store) or (a.share_methods and not a.mnemos):
        p.error("memory requires --mnemos and --store")
    mem = Mnemos(a.mnemos, a.store.resolve(), a.share_methods) if a.mnemos else None
    try:
        result = asyncio.run(coordinate(a.job, a.output, actor=a.actor, workers=a.workers, memory=mem,
                                       blender=a.blender, pause=a.pause, revision=a.revision,
                                       dispatch=a.dispatch, task=a.task, collect=a.collect, toolbox=a.toolbox,
                                       auto=a.auto, strategy=a.strategy))
    except (ValueError, RuntimeError, KeyError, TypeError, OSError, sqlite3.Error, passport_core.PassportError) as exc:
        print(json.dumps(dict(status="refused", reason=str(exc))), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
