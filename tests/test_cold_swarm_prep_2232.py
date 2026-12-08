"""#2232 cold-swarm prep: fail-closed probes on synthetic objects (no Blender, no Google Drive)."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("cold_swarm_prep", ROOT / "docs/research/cold-swarm-2232/cold_swarm_prep.py")
prep = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prep)


@pytest.fixture
def world(tmp_path, monkeypatch):
    proj = tmp_path / "desk" / "99_Object"
    (proj / "deliv/blender").mkdir(parents=True)
    with zipfile.ZipFile(proj / "deliv/blender/0123_Test_Obj.zip", "w") as z:
        z.writestr("0123_Test_Obj_01.fbx", b"fbx")
    (proj / "src").mkdir()
    (proj / "src/model.fbx").write_bytes(b"revit fbx")
    monkeypatch.setattr(prep, "KEY_ROOT", tmp_path / "keys")
    monkeypatch.setattr(prep, "RUN_ROOT", tmp_path / "runs")
    monkeypatch.setattr(prep, "WORK", tmp_path / "work")
    monkeypatch.setattr(prep, "OBJECTS", {"obj": {
        "title": "Test", "project": proj.as_posix(), "key": "deliv/blender/0123_Test_Obj.zip", "key_why": "t",
        "sources": ["src/model.fbx"], "aliases": ["deliv"], "contamination": ["Test", "jobs/test/"]}})
    prep.freeze("obj")
    return prep.paths("obj")


def test_freeze_writes_verifying_key_and_sources(world):
    sc = prep.scorer()
    assert sc.keycheck(world["key_dir"])["ok"]
    assert (world["sources"] / "SHA256SUMS.txt").read_text(encoding="utf-8").strip().endswith("*model.fbx")


def test_freeze_refuses_unexpected_file_in_key_folder(world):
    (world["key_dir"] / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match="unexpected files"):
        prep.freeze("obj")


def test_copy_onto_itself_is_refused_and_input_kept(world):
    src = world["sources"] / "model.fbx"
    with pytest.raises(SystemExit, match="origin"):
        prep.copy_verified(src, src)
    assert src.read_bytes() == b"revit fbx"


def test_prompt_is_clean_and_a_leaking_prompt_fails(world, monkeypatch):
    monkeypatch.setattr(prep, "trainer", lambda: _trainer())
    world["ev"].mkdir(parents=True, exist_ok=True)
    prep.prompt("obj")
    assert prep.leakcheck("obj")["hits"] == {}
    out = world["run"] / "builder-prompt.md"
    for leak in (world["key"].name, world["key_dir"].as_posix(), prep.sha256(world["key"])[:12],
                 (Path(prep.OBJECTS["obj"]["project"]) / "deliv").as_posix()):
        out.write_text(prep.prompt_text("obj") + leak, encoding="utf-8")
        with pytest.raises(SystemExit, match="leak"):
            prep.leakcheck("obj")


def test_launch_defaults_keep_legacy_paths_and_prompt(monkeypatch):
    scratch = Path("C:/x")
    obj = "olimp"
    monkeypatch.setattr(prep, "sha256", lambda _: "0" * 64)

    def capture_prompt(name):
        assert prep.paths(name)["run"] == scratch / "cold-swarm" / obj
        assert prep.paths(name)["work"] == scratch / "ev_2232" / obj
        assert f"- `{scratch.as_posix()}/` except `" in prep.prompt_text(name)

    monkeypatch.setitem(prep.STEPS, "prompt", capture_prompt)
    assert prep.main(["prompt", "--only", obj]) == 0


@pytest.mark.parametrize("relative", [False, True])
def test_launch_overrides_route_builder_and_evaluator_paths(world, tmp_path, monkeypatch, relative):
    runs, work, restricted = (tmp_path / name for name in ("new-runs", "new-work", "restricted"))
    run = runs / "obj"
    monkeypatch.chdir(tmp_path)
    args = ["--only", "obj"]
    for flag, root in [("--run-root", runs), ("--work-root", work), ("--scratch-root", restricted)]:
        args += [flag, root.name if relative else str(root)]
    assert prep.main(["freeze", *args]) == 0

    def write_prompt(name):
        assert prep.paths(name)["work"] == work / name
        return prep.prompt(name)

    monkeypatch.setitem(prep.STEPS, "prompt", write_prompt)
    assert prep.main(["prompt", *args]) == 0
    assert (run / "sources/model.fbx").read_bytes() == b"revit fbx"
    text = (run / "builder-prompt.md").read_text(encoding="utf-8")
    assert f"- `{restricted.as_posix()}/` except `{run.as_posix()}/`" in text
    assert work.as_posix() not in text
    assert not (world["run"] / "builder-prompt.md").exists()


@pytest.mark.parametrize("builder, evaluator", [
    ("new-runs", "new-runs/obj/run/evaluator-work"),
    ("new-work/obj/builder-runs", "new-work"),
    ("new-runs", "new-runs"),
    ("new-runs", "new-runs/obj/run/../evaluator-work"),
])
@pytest.mark.parametrize("relative", [False, True])
def test_launch_refuses_overlapping_outputs_before_any_step(world, tmp_path, monkeypatch, builder, evaluator, relative):
    monkeypatch.chdir(tmp_path)
    base = Path() if relative else tmp_path
    calls = []
    for step in prep.STEPS:
        monkeypatch.setitem(prep.STEPS, step, calls.append)
    before = set(tmp_path.rglob("*"))
    with pytest.raises(SystemExit, match="builder/evaluator paths overlap"):
        prep.main(["all", "--only", "obj", "--run-root", str(base / builder),
                   "--work-root", str(base / evaluator)])
    assert calls == []
    assert set(tmp_path.rglob("*")) == before


@pytest.mark.parametrize("step, existing, expected", [
    ("evaluate", ("work/obj/stale-key",), "stale-key"),
    ("proxy", ("runs/obj/proxy",), "proxy"),
    ("all", ("work/obj/stale-key", "runs/obj/proxy"), "stale-key"),
])
@pytest.mark.parametrize("relative", [False, True])
def test_launch_refuses_existing_output_and_keeps_sentinels(world, tmp_path, monkeypatch, step, existing, expected, relative):
    monkeypatch.chdir(tmp_path)
    runs, work = tmp_path / "override/runs", tmp_path / "override/work"
    sentinels = {}
    for i, path in enumerate(existing):
        keep = tmp_path / "override" / path / "keep.txt"
        keep.parent.mkdir(parents=True)
        sentinels[keep] = bytes((0, i, 255))
        keep.write_bytes(sentinels[keep])
    calls = []
    for name in prep.STEPS:
        monkeypatch.setitem(prep.STEPS, name, calls.append)
    before = set(tmp_path.rglob("*"))
    if relative:
        runs, work = runs.relative_to(tmp_path), work.relative_to(tmp_path)
    with pytest.raises(SystemExit, match=rf"output already exists: .*{expected}"):
        prep.main([step, "--only", "obj", "--run-root", str(runs), "--work-root", str(work)])
    assert calls == []
    assert set(tmp_path.rglob("*")) == before
    assert {keep: keep.read_bytes() for keep in sentinels} == sentinels


def _capture_key_extraction(monkeypatch):
    calls = []

    class AtXview(Exception):
        """Stop at the first consumer without invoking any DCC."""

    monkeypatch.setattr(prep, "_blender", lambda *args: calls.append("blender"))

    def xview(path, _out):
        calls.append((path, path.read_bytes()))
        raise AtXview

    monkeypatch.setattr(prep, "_xview", xview)
    return calls, AtXview


@pytest.mark.parametrize("step", ["evaluate", "all"])
def test_launch_refuses_foreign_fbx_extraction_target(world, tmp_path, monkeypatch, step):
    work = tmp_path / "custom-work"
    target = work / "obj/0123_Test_Obj_01.fbx"
    target.parent.mkdir(parents=True)
    sentinel = b"\x00\x01\xff"  # Same size as the ZIP member, different bytes.
    target.write_bytes(sentinel)
    assert not (target.parent / "stale-key").exists()
    if step == "all":  # Preflight must use the origin ZIP, not wait for freeze to write the key.
        world["key"].unlink()
    calls, _ = _capture_key_extraction(monkeypatch)
    before = {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    with pytest.raises(SystemExit, match=r"extraction target already exists: .*0123_Test_Obj_01\.fbx"):
        prep.main([step, "--only", "obj", "--work-root", str(work)])
    assert calls == []
    assert {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()} == before
    assert target.read_bytes() == sentinel


@pytest.mark.parametrize("prefix", ["", "package/"])
def test_launch_extracts_fresh_fbx_and_reuses_verified_repeat(world, tmp_path, monkeypatch, prefix):
    work = tmp_path / "custom-work"
    member = prefix + "0123_Test_Obj_01.fbx"
    if prefix:
        with zipfile.ZipFile(world["key_src"], "w") as z:
            z.writestr(member, b"fbx")
        prep.freeze("obj")
    target = work / "obj" / member
    calls, at_xview = _capture_key_extraction(monkeypatch)
    args = ["evaluate", "--only", "obj", "--work-root", str(work)]
    assert not target.exists()
    with pytest.raises(at_xview):
        prep.main(args)
    assert calls == ["blender", (target, b"fbx")]
    os.utime(target, (1_700_000_000, 1_700_000_000))
    before = target.stat()
    calls.clear()
    with pytest.raises(at_xview):
        prep.main(args)
    after = target.stat()
    assert calls == ["blender", (target, b"fbx")]
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_launch_refuses_builder_subtree_alias_to_evaluator(world, tmp_path, monkeypatch):
    private = tmp_path / "private-work"
    private.mkdir()
    alias = world["run"] / "run"
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(private), str(alias))
    else:
        alias.symlink_to(private, target_is_directory=True)
    calls = []
    monkeypatch.setitem(prep.STEPS, "evaluate", calls.append)
    with pytest.raises(SystemExit, match="builder/evaluator paths overlap"):
        prep.main(["evaluate", "--only", "obj", "--work-root", str(private)])
    assert calls == []
    assert list(private.iterdir()) == []


def test_launch_accepts_verified_stale_control_without_replacing_it(world, monkeypatch):
    stale = world["work"] / "stale-key"
    stale.mkdir(parents=True)
    key, sums = stale / world["key"].name, stale / "SHA256SUMS.txt"
    key.write_bytes(world["key"].read_bytes() + b"\0")
    sums.write_bytes((world["key_dir"] / sums.name).read_bytes())
    calls = []
    monkeypatch.setitem(prep.STEPS, "evaluate", calls.append)
    assert prep.main(["evaluate", "--only", "obj"]) == 0
    assert calls == ["obj"]
    assert key.read_bytes() == world["key"].read_bytes() + b"\0"


@pytest.mark.parametrize("root", [None, "absolute", "relative-runs", "../runs with spaces"])
def test_launch_reuses_verified_proxy_without_touching_builder_log(world, tmp_path, monkeypatch, root):
    answer = "Object code for the package name: X."
    answers = [{"id": "obj-code", "match": [["address", "code"]], "answer": answer,
                "source": "delivered package", "source_kind": "delivery_key", "stop_class": "missing_source_data"}]
    monkeypatch.setattr(prep, "accepted_record", lambda _: (answer + "\n", answers))
    caller = tmp_path / "caller"
    caller.mkdir()
    monkeypatch.chdir(caller)
    args = ["proxy", "--only", "obj"]
    run = world["run"]
    if root is not None:
        if root == "absolute":
            root = str(tmp_path / "absolute-runs")
        args += ["--run-root", root]
        run = (caller / root).resolve() / "obj"
    assert prep.main(args) == 0
    proxy = run / "proxy"
    assert not (proxy / "log.jsonl").exists()
    log = proxy / "log.jsonl"
    log.write_bytes(b"builder history\r\n")
    before = {f.name: (f.read_bytes(), f.stat().st_ino) for f in proxy.iterdir()}
    assert prep.main(args) == 0
    assert {f.name: (f.read_bytes(), f.stat().st_ino) for f in proxy.iterdir()} == before
    dry = json.loads((world["ev"] / "proxy-dry.json").read_text(encoding="utf-8"))
    assert [(dry[q]["verdict"], dry[q]["exit"]) for q in prep.DRY] == [("answered", 0), ("unresolved", 0)]
    assert answer in dry["answered"]["output"]
    assert len((world["ev"] / "proxy-dry-log.jsonl").read_text(encoding="utf-8").splitlines()) == 2
    assert prep.paths("obj") == world


@pytest.mark.parametrize("relative", [False, True])
def test_launch_xview_uses_caller_work_root(world, tmp_path, monkeypatch, relative):
    monkeypatch.chdir(tmp_path)
    work = tmp_path / "relative-work"
    target = work / "obj/0123_Test_Obj_01.fbx"
    report = world["ev"] / "xv_key_npm.json"
    monkeypatch.setattr(prep, "_blender", lambda *args: None)

    class AtXview(Exception):
        """Stop at the subprocess boundary without starting DCC."""

    def run(cmd, *, cwd, timeout):
        assert cwd == prep.REPO != tmp_path
        assert cmd[:5] == ["uv", "run", "dt", "qa", "xview"]
        assert cwd / cmd[5] == target
        assert cmd[6] == "--out"
        assert cwd / cmd[7] == report
        assert target.read_bytes() == b"fbx"
        raise AtXview

    monkeypatch.setattr(prep, "_run", run)
    with pytest.raises(AtXview):
        prep.main(["evaluate", "--only", "obj", "--work-root", work.name if relative else str(work)])
    assert prep.paths("obj") == world


@pytest.mark.parametrize("args", [[], ["proxy", "--run-root"], ["proxy", "--only", "unsupported"]])
def test_launch_refuses_invalid_cli(world, tmp_path, monkeypatch, args):
    calls = []
    for step in prep.STEPS:
        monkeypatch.setitem(prep.STEPS, step, calls.append)
    before = set(tmp_path.rglob("*"))
    with pytest.raises(SystemExit) as err:
        prep.main(args)
    assert err.value.code == 2
    assert calls == []
    assert set(tmp_path.rglob("*")) == before


def _trainer():
    sys.path.insert(0, str(ROOT / "tools/trainer"))
    import trainer  # noqa: PLC0415
    return trainer


def test_proxy_pack_refuses_an_answer_naming_the_key(world):
    t = _trainer()
    bad = {"id": "x", "match": [["address", "code"]], "answer": f"see {world['key'].name}", "source": "k",
           "source_kind": "delivery_key", "stop_class": "customer_decision"}
    e = prep.etalon("obj", record=f"see {world['key'].name}", answers=[bad])
    with pytest.raises(t.TrainerError, match="names the key"):
        t.proxy_pack(e)


def test_installed_proxy_answers_one_and_abstains_on_unknown(world, tmp_path):
    t = _trainer()
    ans = {"id": "c", "match": [["address", "code"]], "answer": "Object code for the package name: X.",
           "source": "delivered package", "source_kind": "delivery_key", "stop_class": "missing_source_data"}
    e = prep.etalon("obj", record="Object code for the package name: X.\n", answers=[ans])
    d = t.install_proxy(world["run"], e)
    outs = {q: subprocess.run([sys.executable, str(d / "ask.py"), q], capture_output=True, text=True).stdout
            for q in prep.DRY.values()}
    assert outs[prep.DRY["answered"]].startswith("ANSWER")
    assert outs[prep.DRY["unresolved"]].startswith("UNRESOLVED")
    assert json.loads((d / "pack.json").read_text(encoding="utf-8"))["answers"][0]["id"] == "c"


@pytest.fixture
def generated_proxy(world):
    (world["ev"] / "fp_key_npm.json").write_text(json.dumps({
        "objects": [{"tris": 134157, "materials": ["Plaster", "Glass"]}],
        "faces": [{"v": [[0, 0, 0], [60.8, 0, 50.1], [0, 147.1, 0]]}],
    }), encoding="utf-8")
    assert prep.main(["proxy", "--only", "obj"]) == 0
    return world["run"] / "proxy"


def _ask(proxy_dir, question):
    return subprocess.run([sys.executable, str(proxy_dir / "ask.py"), question],
                          capture_output=True, text=True, timeout=30)


@pytest.mark.parametrize("question", [
    "How many triangles is the budget?",
    "Which unit scale should the export use?",
    "What polygon budget should I use?",
    "What triangle count is required?",
    "What is the tris budget?",
    "What is the overall size?",
    "What are the building dimensions?",
    "What is the building height?",
])
def test_generated_proxy_withholds_scored_key_measurements(generated_proxy, question):
    reply = _ask(generated_proxy, question)
    assert reply.returncode == 0, reply.stderr
    assert reply.stdout.startswith("UNRESOLVED:"), reply.stdout
    receipt = json.loads((generated_proxy / "log.jsonl").read_text(encoding="utf-8"))
    assert receipt["verdict"] == "unresolved"
    assert receipt["answer"] is receipt["answer_id"] is None
    assert receipt["candidates"] == []


def test_generated_proxy_keeps_approved_reply_and_provisional_fallback(world, generated_proxy):
    approved = "What is the address code?"
    unknown = "What is the building height?"
    replies = [_ask(generated_proxy, q) for q in (approved, unknown, unknown, "", approved)]
    assert [r.returncode for r in replies] == [0, 0, 0, 2, 0]
    assert replies[0].stdout == replies[4].stdout
    assert replies[0].stdout.startswith("ANSWER (approved,")
    assert all(r.stdout.startswith("UNRESOLVED:") for r in replies[1:3])
    assert not replies[3].stdout and "empty question" in replies[3].stderr
    log = (generated_proxy / "log.jsonl").read_text(encoding="utf-8").splitlines()
    assert [(r["question"], r["verdict"]) for r in map(json.loads, log)] == [
        (approved, "answered"), (unknown, "unresolved"), (unknown, "unresolved"), (approved, "answered"),
    ]
    assert prep.main(["prompt", "--only", "obj"]) == 0
    prompt = (world["run"] / "builder-prompt.md").read_text(encoding="utf-8")
    assert "`UNRESOLVED` (nobody approved an answer): then continue" in prompt
    assert "`PROVISIONAL` in the STOP file and in `REPORT.md`" in prompt


def test_launch_refuses_stale_proxy_with_scored_answer(generated_proxy):
    assert _ask(generated_proxy, "What is the address code?").returncode == 0
    pack_path = generated_proxy / "pack.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    pack["answers"].append({"id": "legacy-budget", "match": [["triangle*", "budget"]],
                            "answer": "The delivered building model has 134157 triangles in 1 mesh objects.",
                            "source": "delivered NPM package of obj", "source_kind": "delivery_key",
                            "stop_class": "customer_decision"})
    pack_path.write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
    before = {f.name: f.read_bytes() for f in generated_proxy.iterdir()}
    with pytest.raises(SystemExit, match="proxy output already exists: .*use a fresh output root"):
        prep.main(["proxy", "--only", "obj"])
    assert {f.name: f.read_bytes() for f in generated_proxy.iterdir()} == before
