"""Dry pass: stage-scoped fixture arguments for a tool that two stages call (#2414).

Pattern: n/a | new-case: synthetic MCP controls for stage-scoped dry-pass fixture arguments.

Blender-free: a scripted session stands in for the core MCP, so no DCC and no real object is used.
The OKS VPM catalogue calls ``stage_sheet`` at ``scene-prepare`` and again at ``inspect``; a flat
``calls.stage_sheet`` entry may bind only the first occurrence, the second needs
``stage_calls.inspect.stage_sheet`` or the pass stops there, naming the stage and the tool.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import anyio
import pytest

from dt_ai.intake import dry_pass

SHEET_TOOL = "stage_sheet"


class _Tool:
    def __init__(self, name, required):
        self.name, self.inputSchema = name, {"required": required}


class _Reply:
    def __init__(self, payload):
        self.payload = payload

    def model_dump(self):
        return {"structuredContent": self.payload, "isError": self.payload.get("exit_code") != 0}


class _Session:
    """Scripted MCP session: a sheet tool echoes its own ``out``; other tools pass; ``refuse`` tools exit 2."""

    def __init__(self, tools, sheet=(), refuse=()):
        self.tools, self.sheet, self.refuse, self.calls = tools, set(sheet), set(refuse), []

    async def list_tools(self):
        return type("Listed", (), {"tools": [_Tool(n, r) for n, r in self.tools.items()]})()

    async def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name in self.refuse:
            return _Reply({"exit_code": 2, "result": None, "stdout": "refused"})
        if name in self.sheet:
            digest = f"{len(self.calls):064x}"
            return _Reply({"exit_code": 0, "result": {"png": arguments["out"], "sha256": digest,
                                                       "stage": arguments["stage"], "requested_stage": arguments["stage"]}})
        return _Reply({"exit_code": 0, "result": {"status": "pass"}})


def _catalog(stages, tools):
    commands = {tool: {"access": "agent", "mcp_name": tool, "argv": ["agr", tool], "result": {"channel": "stdout"}}
                for tool in tools}
    return {"commands": commands}, {"id": "s", "status": "contracted", "stages": stages}


def _walk(tmp_path, stages, tools, fixture, sheet=(SHEET_TOOL,), refuse=()):
    catalog, scenario = _catalog(stages, tools)
    session = _Session(tools, sheet, refuse)
    results = tmp_path / "results"
    results.mkdir(exist_ok=True)
    return anyio.run(dry_pass._walk, session, catalog, scenario, fixture, tmp_path, results), session


def _stage(sid, *commands, status="available"):
    return {"id": sid, "status": status, "commands": list(commands)}


TOOLS = {SHEET_TOOL: ["job", "stage", "out"], "inspect": []}
PREPARE, INSPECT = _stage("scene-prepare", SHEET_TOOL), _stage("inspect", "inspect", SHEET_TOOL)
STEP0 = {"job": "j", "stage": "0", "out": "{workspace}/sheets/step0.png"}
STEP3 = {"job": "j", "stage": "3", "out": "{workspace}/sheets/step3.png"}
ANSWERS = {"scene-prepare": {"text": "Принять"}, "inspect": {"text": "Принять"}}


def _filled(tmp_path, args):
    return {**args, "out": args["out"].replace("{workspace}", tmp_path.as_posix())}


@pytest.mark.parametrize("first", ["flat", "scoped"])
def test_two_stages_get_their_own_stage_sheet_arguments(tmp_path, first):
    fixture = {"calls": {"inspect": {}}, "stage_calls": {"inspect": {SHEET_TOOL: STEP3}}, "answers": ANSWERS}
    if first == "flat":
        fixture["calls"][SHEET_TOOL] = STEP0
    else:
        fixture["stage_calls"]["scene-prepare"] = {SHEET_TOOL: STEP0}
    walk, session = _walk(tmp_path, [PREPARE, INSPECT], TOOLS, fixture)
    assert walk["missing"] is None and walk["failed_stage"] is None and walk["not_reached"] == []
    assert session.calls == [(SHEET_TOOL, _filled(tmp_path, STEP0)), ("inspect", {}),
                             (SHEET_TOOL, _filled(tmp_path, STEP3))]
    assert [len(s["calls"]) for s in walk["stages"]] == [1, 2]
    outs = [c["arguments"]["out"] for s in walk["stages"] for c in s["calls"] if c["tool"] == SHEET_TOOL]
    assert outs == [f"{tmp_path.as_posix()}/sheets/step0.png", f"{tmp_path.as_posix()}/sheets/step3.png"]
    assert walk["stages"][0]["answer"]["sheet_sha256"] != walk["stages"][1]["answer"]["sheet_sha256"]


def test_repeated_occurrence_without_scoped_arguments_stops_naming_stage_and_tool(tmp_path):
    fixture = {"calls": {SHEET_TOOL: STEP0, "inspect": {}}, "answers": ANSWERS}
    walk, session = _walk(tmp_path, [PREPARE, INSPECT], TOOLS, fixture)
    assert walk["failed_stage"] == "inspect"
    assert walk["missing"] == {
        "kind": "input", "name": f"stage_calls.inspect.{SHEET_TOOL}",
        "reason": f"{SHEET_TOOL} repeats at stage inspect; the flat calls.{SHEET_TOOL} binds only its first "
                  "occurrence (stage scene-prepare)"}
    assert session.calls == [(SHEET_TOOL, _filled(tmp_path, STEP0)), ("inspect", {})]  # no reuse of step0
    assert [(s["id"], s["status"], len(s["calls"])) for s in walk["stages"]] == [
        ("scene-prepare", "pass", 1), ("inspect", "fail", 1)]


def test_scoped_arguments_for_a_later_stage_do_not_bind_the_first(tmp_path):
    fixture = {"calls": {"inspect": {}}, "stage_calls": {"inspect": {SHEET_TOOL: STEP3}}, "answers": ANSWERS}
    walk, session = _walk(tmp_path, [PREPARE, INSPECT], TOOLS, fixture)
    assert (walk["failed_stage"], walk["missing"]["name"]) == ("scene-prepare", f"{SHEET_TOOL}.job, "
                                                               f"{SHEET_TOOL}.out, {SHEET_TOOL}.stage")
    assert session.calls == []


def test_partial_scoped_arguments_name_the_stage_tool_and_key(tmp_path):
    fixture = {"calls": {SHEET_TOOL: STEP0, "inspect": {}},
               "stage_calls": {"inspect": {SHEET_TOOL: {"job": "j", "stage": "3"}}}, "answers": ANSWERS}
    walk, session = _walk(tmp_path, [PREPARE, INSPECT], TOOLS, fixture)
    assert (walk["failed_stage"], walk["missing"]["kind"], walk["missing"]["name"]) == (
        "inspect", "input", f"stage_calls.inspect.{SHEET_TOOL}.out")
    assert len(session.calls) == 2


@pytest.mark.parametrize("stop", ["gap", "refusal"])
def test_missing_scoped_arguments_are_checked_only_when_the_stage_is_reached(tmp_path, stop):
    fixture = {"calls": {SHEET_TOOL: STEP0, "inspect": {}}, "answers": ANSWERS}  # inspect would fail later
    if stop == "gap":
        stages = [PREPARE, _stage("sources-dwg", status="missing"), INSPECT]
        stages[1]["missing_command"] = "agr source-intake"
        want = ("sources-dwg", {"kind": "command", "name": "agr source-intake",
                                "reason": "catalogue stage status 'missing'", "issue": None})
        refuse = ()
    else:
        stages, refuse = [PREPARE, INSPECT], ("inspect",)
        want = ("inspect", {"kind": "input", "name": "inspect", "reason": "refused"})
    walk, session = _walk(tmp_path, stages, TOOLS, fixture, refuse=refuse)
    assert (walk["failed_stage"], walk["missing"]) == want
    assert [name for name, _ in session.calls] == [SHEET_TOOL] + (["inspect"] if stop == "refusal" else [])


def test_a_tool_repeated_inside_one_stage_fails_closed(tmp_path):
    stage = _stage("twice", SHEET_TOOL, SHEET_TOOL)
    fixture = {"stage_calls": {"twice": {SHEET_TOOL: STEP0}}, "answers": {"twice": {"text": "Да"}}}
    walk, session = _walk(tmp_path, [stage], TOOLS, fixture)
    assert (walk["failed_stage"], walk["missing"]["name"]) == ("twice", f"stage_calls.twice.{SHEET_TOOL}")
    assert "more than once" in walk["missing"]["reason"] and len(session.calls) == 1


def test_generated_probe_never_reuses_arguments_across_stages(tmp_path):
    """Seeded brute force over repeated tools: each call gets its own stage's or its first-occurrence flat
    arguments, and the pass stops exactly at the first reached occurrence without them."""
    rng = random.Random(2414)
    tools = {f"t{i}": ["k"] for i in range(3)}
    checked = stopped = 0
    for case in range(1000):
        stages, scoped, flat, seen, want_calls, want_stop, stray = [], {}, {}, {}, [], None, []
        for i in range(rng.randint(1, 6)):
            sid, cmds = f"s{i}", rng.sample(sorted(tools), rng.randint(1, 2))
            stages.append(_stage(sid, *cmds))
            for tool in cmds:
                if rng.random() < 0.7:
                    scoped.setdefault(sid, {})[tool] = {"k": f"{sid}:{tool}"}
        for tool in tools:
            if rng.random() < 0.6:
                flat[tool] = {"k": f"flat:{tool}"}
        for stage in stages:
            for tool in stage["commands"]:
                first = seen.setdefault(tool, stage["id"])
                own = scoped.get(stage["id"], {}).get(tool)
                if first == stage["id"] and own and tool in flat:
                    stray.append(f"calls.{tool} (shadowed by stage_calls.{first}.{tool})")
                if want_stop is None:
                    args = own or (flat.get(tool) if first == stage["id"] else None)
                    if args is None:
                        want_stop = (stage["id"], f"{tool}.k" if first == stage["id"] else f"stage_calls.{stage['id']}.{tool}")
                    else:
                        want_calls.append((tool, args))
        stray += [tool for tool in flat if tool not in seen]  # flat entry for a tool no stage calls
        fixture = {"calls": flat, "stage_calls": scoped, "answers": {}}
        catalog, scenario = _catalog(stages, tools)
        assert sorted(dry_pass._stray_keys(catalog, scenario, fixture)) == sorted(stray), case
        if stray:
            continue
        root = tmp_path / str(case)
        root.mkdir()
        walk, session = _walk(root, stages, tools, fixture, sheet=())
        got = None if walk["missing"] is None else (walk["failed_stage"], walk["missing"]["name"])
        assert got == want_stop, (case, stages, fixture)
        assert session.calls == want_calls, case
        flats = [args["k"] for _, args in session.calls if args["k"].startswith("flat:")]
        assert len(flats) == len(set(flats)), case  # a flat entry is never used twice
        checked += 1
        stopped += want_stop is not None
    assert checked > 150 and 0 < stopped < checked


def test_real_oks_vpm_catalogue_binds_flat_stage_sheet_to_scene_prepare_only():
    catalog = json.loads(dry_pass.CATALOG.read_text(encoding="utf-8"))
    scenario = dry_pass._scenario(catalog, "oks-vpm")
    occurrences = dry_pass._occurrences(catalog, scenario)
    assert occurrences[SHEET_TOOL] == ["scene-prepare", "inspect"]


@pytest.mark.parametrize("bad, key", [
    ({"stage_calls": {"ghost-stage": {SHEET_TOOL: STEP0}}}, "stage_calls.ghost-stage"),
    ({"stage_calls": {"sources-dwg": {SHEET_TOOL: STEP3}}}, f"stage_calls.sources-dwg.{SHEET_TOOL}"),
    ({"calls": {SHEET_TOOL: STEP0}, "stage_calls": {"scene-prepare": {SHEET_TOOL: STEP0}}}, f"calls.{SHEET_TOOL}"),
    ({"calls": {"ghost_tool": {}}}, "ghost_tool"),
    ({"calls": {"stage_decision": {}}}, "stage_decision"),  # human_reply: never an MCP call of the pass
])
def test_unknown_or_shadowed_fixture_keys_are_refused_before_any_run(tmp_path, bad, key):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"schema": dry_pass.FIXTURE_SCHEMA, "scenario": "oks-vpm", **bad}), encoding="utf-8")
    with pytest.raises(dry_pass.DryPassError, match=key.replace(".", r"\.")):
        dry_pass.run(path, tmp_path, tmp_path / "never.json")
    assert not (tmp_path / "never.json").exists() and not (tmp_path / "never.json.results").exists()


@pytest.mark.parametrize("stage_calls", [[], {"inspect": []}, {"inspect": {SHEET_TOOL: []}}, {"inspect": {SHEET_TOOL: "x"}}])
def test_malformed_stage_calls_are_refused(tmp_path, stage_calls):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"schema": dry_pass.FIXTURE_SCHEMA, "scenario": "oks-vpm", "stage_calls": stage_calls}),
                    encoding="utf-8")
    with pytest.raises(dry_pass.DryPassError, match="stage_calls"):
        dry_pass.load_fixture(path)


def test_legacy_fixture_without_stage_calls_still_loads(tmp_path):
    path = tmp_path / "legacy.json"
    legacy = {"schema": dry_pass.FIXTURE_SCHEMA, "scenario": "oks-vpm", "calls": {SHEET_TOOL: STEP0}}
    path.write_text(json.dumps(legacy), encoding="utf-8")
    assert dry_pass.load_fixture(path) == legacy


def test_repeated_sheets_do_not_supply_the_delivery_export_reply(tmp_path):
    """Joint contract for #2414 and #2423, isolated from production jobs and DCC."""
    catalog = json.loads(dry_pass.CATALOG.read_bytes())
    scenario = dry_pass._scenario(catalog, "oks-vpm")
    stages = {s["id"]: s for s in scenario["stages"]}
    # Exercise only the sheet and reply boundaries, without simulating model approval.
    subset = [dict(stages[sid], commands=["stage-sheet"]) for sid in ("scene-prepare", "inspect")]
    subset.append(stages["delivery-export"])
    fixture = {"calls": {SHEET_TOOL: STEP0}, "stage_calls": {"inspect": {SHEET_TOOL: STEP3}},
               "answers": ANSWERS}
    session = _Session(TOOLS, sheet=[SHEET_TOOL])
    walk = anyio.run(dry_pass._walk, session, catalog, dict(scenario, stages=subset), fixture, tmp_path, tmp_path)
    assert [args["stage"] for _, args in session.calls] == ["0", "3"]
    assert walk["failed_stage"] == "delivery-export"
    assert walk["missing"]["name"] == "answer:delivery-export"
    assert walk["stages"][-1]["calls"] == []
