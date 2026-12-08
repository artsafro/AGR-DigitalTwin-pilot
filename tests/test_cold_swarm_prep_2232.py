"""#2232 cold-swarm prep: fail-closed probes on synthetic objects (no Blender, no Google Drive)."""
from __future__ import annotations

import importlib.util
import json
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


def test_launch_overrides_route_builder_and_evaluator_paths(world, tmp_path, monkeypatch):
    runs, work, restricted = (tmp_path / name for name in ("new-runs", "new-work", "restricted"))
    run = runs / "obj"
    args = ["--only", "obj", "--run-root", str(runs), "--work-root", str(work), "--scratch-root", str(restricted)]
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
