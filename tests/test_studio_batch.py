"""Batch regressions for the synthetic Studio route."""
import asyncio
import os

import pytest

from dt_ai.continuity import batch, performance, studio
from dt_ai.continuity.session import BlenderSession
from dt_ai.core.io import digest, read_json, write_json
from dt_ai.geometry import facade
from dt_ai.validate import bundle
from test_studio import fixture, run


def mixed(job):
    path = job/"facade.json"
    spec = read_json(path.read_bytes())
    for i, panel in enumerate(spec["panels"]):
        kind = ("balcony", "loggia", "curtain_wall", "decor")[i % 4]
        recipe = dict(kind=kind, columns=2, rows=2, frame=10, glass=4, section_m=.05, depth_m=.15)
        if kind in ("balcony", "loggia"):
            recipe.update(depth_m=.8, guard_m=.9)
        panel["openings"][0].update(kind="assembly", assembly=recipe, rect_m=[.75, .25, 2.25, 1.75])
        if i >= 4:
            panel["outward"] = [1, 0]
    write_json(path, spec)
    project = read_json((job/"project.json").read_bytes())
    project["project"]["inputs"]["facade.json"] = digest(path.read_bytes())
    write_json(job/"project.json", project)
    return spec["panels"], spec["config"], read_json(studio.STANDARD.read_bytes())


def test_rotated_assemblies_share_only_exact_geometry(tmp_path):
    args = mixed(fixture(tmp_path, count=8))
    plain, expected = facade.build(*args)
    linked, checks = facade.build(*args, instances=True)
    assert len(linked["meshes"]) == 5 and len(linked["objects"]) == 16
    assert checks == expected and all(c["panes"] == 4 for c in checks)
    assert list(facade.expand_instances(linked)) == plain["meshes"]
    for mesh in linked["meshes"][1:]:
        assert set(mesh["material_ids"]) == {4, 10}
    args[0][-1]["openings"][0]["assembly"]["frame"] = 9
    changed, _ = facade.build(*args, instances=True)
    assert len(changed["meshes"]) == 6


@pytest.mark.parametrize("bad", [dict(kind="typo"), dict(guard_m=1.5), dict(rows=True), dict(rows=31),
                                 dict(frame=4), dict(glass=36), dict(depth_m=.01), dict(section_m=0),
                                 dict(unknown=2), dict(section_m=float("nan"))])
def test_bad_assemblies_fail_before_export(tmp_path, bad):
    args = mixed(fixture(tmp_path))
    args[0][0]["openings"][0]["assembly"].update(bad)
    with pytest.raises(ValueError):
        facade.build(*args, instances=True)


def test_wall_time_uses_parallel_elapsed_once():
    report = performance.profile(10, 4, dict(uv=1, audit=2, export=2),
                                 dict(geometry=dict(seconds=3, cached=False),
                                      textures=dict(seconds=3.5, cached=False)))
    assert report["seconds"]["other"] == 1
    assert report["slowest_task"] == "textures" and report["bottleneck"] == "prepare"
    summary = performance.summarize([{}, dict(performance=report)])
    assert summary["samples"] == 1 and summary["share"] == .4
    assert performance.summarize([{}]) == {"samples": 0}


def test_batch_rejects_conflicting_paths(tmp_path):
    job = fixture(tmp_path)
    for jobs, out, tools in [([job], job/"result", None), ([job], tmp_path/"out", job),
                             ([job, job], tmp_path/"out", None)]:
        with pytest.raises(ValueError):
            asyncio.run(batch.run(jobs, out, blender="unused", toolbox=tools))
        assert not (job/".agr-preview.sqlite").exists()


BLENDER = os.getenv("DT_BLENDER")


@pytest.mark.skipif(not BLENDER, reason="Blender required")
def test_batch_reopens_cached_fbx_in_separate_process(tmp_path):
    jobs = [fixture(tmp_path, name=name, count=4) for name in ("Alpha", "Beta")]
    for job in jobs:
        mixed(job)
    out = tmp_path/"out"
    report = asyncio.run(batch.run(jobs, out, blender=BLENDER, toolbox=tmp_path/"tools", auto=True))
    assert report["calls"] == 6 and report["starts"] == 2 and not report["delivery_passed"]
    assert read_json((out/"batch.json").read_bytes()) == report
    records = [read_json((out/"records"/(job.name+".json")).read_bytes()) for job in jobs]
    calls = [call for r in records for call in r["blender_calls"]]
    assert len({c["pid"] for c in calls}) == len({(c["role"], c["pid"]) for c in calls}) == 2
    assert sum(c["cold"] for c in calls) == 2
    assert [c["role"] for c in records[1]["blender_calls"]] == ["audit", "audit"]
    for record in records:
        assert set(record["export"]["checks"].values()) == {"pass"}
    path = out/"jobs"/jobs[0].name
    evidence = read_json((path/"audit/dcc-roundtrip.json").read_bytes())
    assert evidence["npm"]["images"] and not evidence["vpm"]["images"]
    stale = dict(evidence["npm"], fbx_sha256="0"*64)
    failed = bundle.validate(studio.ROOT, path/"development_bundle.zip", tmp_path/"retry", BLENDER,
                             bridge=lambda *args: stale)
    assert any(c.id == "C004" and c.status == "fail" and "checksum" in c.observed for c in failed.checks)


@pytest.mark.skipif(not BLENDER, reason="Blender required")
def test_dead_reader_blocks_publication_then_supports_explicit_retry(tmp_path):
    session = BlenderSession(studio.ROOT, BLENDER, tmp_path/"logs")
    kwargs = dict(blender=BLENDER, actor="batch", session=session)
    with session:
        run(fixture(tmp_path), tmp_path/"first", **kwargs)
        writer, reader = [session._processes[role][0] for role in ("export", "audit")]
        reader.kill()
        reader.wait()
        job = fixture(tmp_path, name="Second", count=2)
        out = tmp_path/"second"
        with pytest.raises(studio.StepError, match="audit"):
            run(job, out, **kwargs)
        assert writer.poll() is not None and not out.exists()
        assert run(job, out, **kwargs)["export"]["checks"]["C004"] == "pass"
        children = [p for p, _ in session._processes.values()]
    assert session.starts == 4 and all(p.poll() is not None for p in children)
