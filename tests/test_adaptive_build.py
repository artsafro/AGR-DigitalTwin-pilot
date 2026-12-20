"""Public contracts for adaptive Studio geometry selection."""
import os
import asyncio

import pytest

from dt_ai.continuity import batch, studio
from dt_ai.core.io import digest, read_json, write_json
from test_studio import fixture, run
from test_studio_batch import mixed


def schedule(parent, count, types, name="Job", *, complex_nodes=False):
    job = fixture(parent, name=name, count=count)
    if complex_nodes:
        mixed(job)
    path = job/"facade.json"
    spec = read_json(path.read_bytes())
    for i, panel in enumerate(spec["panels"]):
        panel["size_m"][0] += (i % types)*.01
    write_json(path, spec)
    project = read_json((job/"project.json").read_bytes())
    project["project"]["inputs"][path.name] = digest(path.read_bytes())
    write_json(job/"project.json", project)
    return job


@pytest.mark.parametrize("n,k,complex_nodes,expected", [
    (1, 1, False, "direct"), (8, 8, False, "direct"), (8, 2, False, "linked"),
    (8, 4, True, "direct"), (16, 4, True, "linked")])
def test_cold_strategy_and_fixed_modes_match(tmp_path, n, k, complex_nodes, expected):
    job = schedule(tmp_path, n, k, complex_nodes=complex_nodes)
    tools = tmp_path/"tools"
    records = [run(job, tmp_path/mode, actor="test", strategy=mode, toolbox=tools)
               for mode in ("adaptive", "linked", "direct")]
    choices = [record["toolbox"]["policy"]["strategy"] for record in records]
    assert [c["selected"] for c in choices] == [expected, "linked", "direct"]
    assert choices[0]["types"] == k and choices[0]["source"] == "cold"
    assert len({r["tasks"]["geometry"]["sha256"] for r in records}) == 1
    assert len({r["export"]["layout_sha256"] for r in records}) == 1
    assert not tools.exists()


def test_strategy_is_pinned_across_handoff(tmp_path):
    job = schedule(tmp_path, 4, 2)
    options = dict(actor="test", strategy="adaptive", toolbox=tmp_path/"tools")
    out = tmp_path/"out"
    plan = run(job, out, dispatch=("builder", "artist"), **options)
    for argv in [plan["collect"], *(a["argv"] for a in plan["assignments"])]:
        assert argv[argv.index("--strategy")+1] == "adaptive"
    with pytest.raises(ValueError, match="stale"):
        run(job, out, revision=plan["revision"], **dict(options, strategy="linked"))
    first = run(job, out, revision=plan["revision"], task="geometry", **options)
    resumed = run(job, out, pause=True, **options)
    assert resumed["tasks"]["geometry"]["cached"]
    assert resumed["toolbox"]["policy"]["strategy"] == first["toolbox"]["policy"]["strategy"]
    assert not options["toolbox"].exists()


@pytest.mark.skipif(not os.getenv("DT_BLENDER"), reason="requires Blender")
def test_batch_learns_only_from_verified_builds(tmp_path):
    tools = tmp_path/"tools"
    jobs = [schedule(tmp_path, 4, 2, name=f"Case{i}") for i in range(6)]
    out = tmp_path/"out"
    report = asyncio.run(batch.run(jobs, out, toolbox=tools, strategy="adaptive", blender=os.environ["DT_BLENDER"]))
    choices = report["strategies"]
    assert choices[0]["source"] == "cold"
    assert choices[1]["source"] == "trial" and choices[1]["selected"] != choices[0]["selected"]
    assert choices[-1]["source"] == "history"
    assert min(choices[-1]["samples"].values()) >= 2
    assert len({read_json((out/"records"/(j.name+".json")).read_bytes())["export"]["layout_sha256"]
                for j in jobs}) == 1
    assert not report["delivery_passed"]
    for f in tools.glob("build-*/*.agr-build.json"):
        f.write_text("broken")
    other = schedule(tmp_path, 4, 2, name="Other")
    result = run(other, tmp_path/"more", actor="test", pause=True, toolbox=tools, strategy="adaptive")
    assert result["toolbox"]["policy"]["strategy"]["source"] == "cold"
    assert result["toolbox"]["damaged"] > 0


def test_repeated_detail_changes_cost_at_same_type_count(tmp_path):
    def decision(name, detailed):
        job = schedule(tmp_path, 8, 1, name=name)
        spec = read_json((job/"facade.json").read_bytes())
        for i, panel in enumerate(spec["panels"]):
            panel["size_m"][0] += max(0, i-3)*.01
        spec["config"]["panel_windows"] = {
            p["id"]: dict(columns=4, rows=3, inset_m=.05)
            for i, p in enumerate(spec["panels"]) if max(0, i-3) == detailed}
        write_json(job/"facade.json", spec)
        project = read_json((job/"project.json").read_bytes())
        project["project"]["inputs"]["facade.json"] = digest((job/"facade.json").read_bytes())
        write_json(job/"project.json", project)
        r = run(job, tmp_path/(name+"Out"), actor="test", pause=True,
                toolbox=tmp_path/"tools", strategy="adaptive")
        return r["toolbox"]["policy"]["strategy"]
    repeated, unique = decision("Repeated", 0), decision("Unique", 2)
    assert repeated["types"] == unique["types"] == 5
    assert (repeated["selected"], unique["selected"]) == ("linked", "direct")
    assert repeated["repeat_share"] > unique["repeat_share"]


def test_reject_unusable_strategy_before_publication(tmp_path):
    job = fixture(tmp_path, facade=False)
    for mode in ("adaptive", "typo"):
        with pytest.raises(ValueError, match="strategy"):
            run(job, tmp_path/"out", actor="test", strategy=mode, toolbox=tmp_path/"tools")
    with pytest.raises(ValueError, match="toolbox"):
        run(fixture(tmp_path, name="Other"), tmp_path/"out", actor="test", strategy="adaptive")
    assert not (tmp_path/"out").exists()
    assert not (tmp_path/"tools").exists()


@pytest.mark.parametrize("direct,expected", [(89, "direct"), (93, "linked")])
def test_history_overrides_cold_choice_only_with_clear_advantage(tmp_path, direct, expected):
    from dt_ai.continuity.strategy import select

    class History:
        strategy = "adaptive"
        version = "test"

        def build_timings(self, workload):
            return {"direct": [direct, direct, 10000], "linked": [100, 100, 100]}

    job = schedule(tmp_path, 8, 1)
    choice = select(read_json((job/"facade.json").read_bytes()), History())
    assert choice["source"] == "history" and choice["selected"] == expected


def test_resumed_choice_does_not_exceed_history_cap(tmp_path):
    from dt_ai.continuity import strategy, toolbox

    root = schedule(tmp_path, 4, 2)
    pins, job, spec, profiles = studio._inputs(root)
    box = toolbox.Toolbox(tmp_path/"library", pins["version"], root, tmp_path/"preview")
    box.automatic(job, spec)
    box.strategy = "adaptive"
    choice = box.policy["strategy"] = strategy.select(spec, box)
    choice["elapsed_ns"] = 135
    mode, workload = choice["selected"], choice["workload"]
    for i in range(9):
        box._save(toolbox.BUILD, directory=box.root/("build-"+workload),
                  workload=workload, mode=mode, elapsed_ns=i+1)
    maps, _ = studio._maps(job, profiles)
    box.learn(job, profiles, maps, dict(fbx=True, reused=False,
              checks=dict.fromkeys(("C001", "C002", "C003", "C004"), "pass")))
    assert len(box.build_timings(workload)[mode]) == 9
