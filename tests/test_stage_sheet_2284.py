"""new-case: current stage picture, exact question coverage and local reply provenance."""
import hashlib
import json
import os
import re
import subprocess
import sys

import pytest
from PIL import Image

from test_scene_prepare_1867 import box, synthetic_dump


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def bundle(tmp_path):
    source = tmp_path / "copy.fbx"
    source.write_bytes(b"fixture scene identity")
    dump = synthetic_dump()
    dump["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    groups = [[f"Импост {i:03d}" for i in range(102)], [f"Неизвестный {i:03d}" for i in range(28)]]
    for j, names in enumerate(groups):
        for i, name in enumerate(names):
            x, y = 1 + (i % 18) * 0.4, 1 + j * 4 + (i // 18) * 0.4
            dump["objects"].append(box(name, x, y, x + 0.12, y + 0.16, 0.8, 2.1))
    write(tmp_path / "dump.json", dump)
    config = {"source": source.name, "dump": "dump.json", "questions": [
        {"names": names, "question": question, "proposal": "Оставить на проверку",
         "reply_options": ["Принять", "Указать правку"]}
        for names, question in zip(groups, ("Считать импосты рейками?", "Уточнить назначение деталей?"))
    ]}
    write(tmp_path / "stage-sheet.json", config)
    return tmp_path, config, groups


def cli(command, job, *args):
    return subprocess.run([sys.executable, "-m", "dt_ai.cli.agr", command, str(job), *args],
                          capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})


def sheet(job, *args):
    result = cli("stage-sheet", job, "3", "--plan-only", *args)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def reply(job, receipt, text):
    return cli("stage-decision", job, receipt["stage"], "--sheet", receipt["sha256"], "--text", text,
               "--who", "reviewer", "--source", "opencode", "--session", "test-session")


def test_missing_split_shows_new_step_zero(bundle):
    job, _, _ = bundle
    data = sheet(job)
    assert (data["stage"], data["status"], data["requested_stage"]) == ("0", "proposed", "3")
    assert 3 <= len(data["judge"]) <= 5
    assert all(re.search("[А-Яа-яЁё]", line) and not re.search("[A-Za-z]", line) for line in data["judge"])
    with Image.open(data["png"]) as image:
        assert "Что оценить" in image.info["review_caption"]
        for line in data["judge"]:
            assert line in image.info["review_caption"]
        assert image.crop((0, 0, image.width, 240)).getcolors(1) is None  # rendered, not metadata alone


def test_floor_review_keeps_all_source_walls_and_compares_same_crop(bundle):
    job, config, groups = bundle
    dump = json.loads((job / "dump.json").read_text(encoding="utf-8"))
    # Isolated source walls outside both the question and the crop must still appear.
    far = [box(f"Базовая стена контроль {i}", 23 + i, 2, 23.4 + i, 4, 0, 4) for i in range(31)]
    dump["objects"].extend(far)
    write(job / "dump.json", dump)
    shown = dump["objects"][0]["name"]
    review = {"wall_name_prefixes": ["Базовая стена"], "crop_xy_m": [-0.1, -0.1, 0.9, 1.1],
              "shown_names": [shown]}
    write(job / "stage-sheet.json", dict(config, floor_z_m=[0.0, 4.2], floor_review=review))
    data = sheet(job)
    evidence = data["floor_review"]
    expected = {o["name"] for o in dump["objects"] if o["name"].startswith("Базовая стена")}
    assert set(evidence["overview"]["wall_names"]) == expected
    assert evidence["overview"]["locator_xy_m"] == review["crop_xy_m"]
    close = evidence["closeup"]
    hidden = sorted(dump["objects"][i]["name"] for i in (3, 5))  # includes roof, not just walls
    assert close["source_names"] == sorted([shown, *hidden])
    assert close["shown_names"] == [shown]
    assert close["hidden_names"] == hidden
    assert close["counts"] == {"source": 3, "shown": 1, "hidden": 2}
    assert [set(q["highlighted_names"]) for q in data["questions"][:2]] == list(map(set, groups))
    with Image.open(data["png"]) as image:
        panels = {key: image.crop(bounds) for key, bounds in evidence["panel_boxes"].items()}
        assert (230, 0, 0) in panels["overview"].get_flattened_data()
        assert (200, 200, 200) in panels["overview"].get_flattened_data()
        assert panels["source"].size == panels["shown"].size
        assert panels["source"].tobytes() != panels["shown"].tobytes()
        assert "Скрыто: 2" in image.info["review_caption"]
    # Changing only the comparison invalidates the old whole-sheet receipt.
    write(job / "stage-sheet.json", dict(config, floor_z_m=[0.0, 4.2],
                                         floor_review=dict(review, shown_names=close["source_names"])))
    assert reply(job, data, "Принято").returncode != 0


@pytest.mark.parametrize("change", [None, {"wall_name_prefixes": []}, {"wall_name_prefixes": ["нет стен"]},
    {"crop_xy_m": [0, 0, 0, 2]}, {"crop_xy_m": [0, 0, float("inf"), 2]},
    {"crop_xy_m": [0, 0, float("nan"), 2]}, {"shown_names": ["нет объекта"]}, {"unmapped": 1}])
def test_floor_review_rejects_unbound_or_invalid_comparison(bundle, change):
    job, config, _ = bundle
    review = {"wall_name_prefixes": ["Базовая стена"], "crop_xy_m": [-0.1, -0.1, 1.0, 2.0],
              "shown_names": ["Базовая стена ADSK_Наружная_уте_0000001"]}
    if change is not None:
        config["floor_z_m"] = [0.0, 4.2]
        review.update(change)
    write(job / "stage-sheet.json", dict(config, floor_review=review))
    out = job / "invalid-floor-review"
    result = cli("stage-sheet", job, "0", "--plan-only", "--out", str(out))
    assert result.returncode != 0 and not out.exists()


@pytest.mark.parametrize("mutate", ["source", "dump", "config", "png", "missing_png"])
def test_stale_sheet_refused(bundle, mutate):
    from pathlib import Path

    job, config, _ = bundle
    data = sheet(job)
    assert reply(job, data, "принимаю").returncode == 0
    target = {"source": job / config["source"], "dump": job / config["dump"],
              "config": job / "stage-sheet.json", "png": Path(data["png"]), "missing_png": Path(data["png"])}[mutate]
    original = target.read_bytes()
    if mutate == "missing_png":
        target.unlink()
    else:
        target.write_bytes(original + b" ")
    rejection = reply(job, data, "принимаю")
    assert rejection.returncode != 0 and "устарел" in rejection.stderr.lower()
    target.write_bytes(original)
    current = sheet(job)
    assert current["sha256"] != data["sha256"]
    assert reply(job, current, "принимаю").returncode == 0


@pytest.mark.parametrize(("text", "expected"), [
    ("  Принимаю!  ", "accept"), ("правки: 2 — окна библиотекой", "edits"), ("отклоняю", "reject"),
    ("принимаю, но поменяй окна", None), ("правки: 999 — окна", None), ("", None),
])
def test_plain_reply(bundle, text, expected):
    job, _, _ = bundle
    data = sheet(job)
    result = reply(job, data, text)
    assert result.returncode == 0, result.stderr
    doc = json.loads(result.stdout)
    assert not (job / "gate1" / "confirmation.json").exists()  # Step 0 is not Gate 1.
    path = job / "stage-sheets" / "split-decision.json"
    if expected is None:
        assert list(doc) == ["clarifying_question"] and doc["clarifying_question"].count("?") == 1
        assert not path.exists()
    else:
        assert json.loads(path.read_text(encoding="utf-8")) == doc
        assert (doc["decision"], doc["text"], doc["source"], doc["who"], doc["session"], doc["sheet_sha256"]) == (
            expected, text, "opencode", "reviewer", "test-session", data["sha256"])


def test_question_panels(bundle):
    job, _, groups = bundle
    receipt = sheet(job)
    for panel, names in zip(receipt["questions"][:2], groups, strict=True):
        assert set(panel["highlighted_names"]) == set(panel["names"]) == set(names)
        assert set(panel["context_names"]) - set(names)
        with Image.open(receipt["png"]) as image:
            colors = image.crop(tuple(panel["panel_box"])).getcolors(2**24)
            assert colors is not None
            assert (200, 200, 200) in {rgb for _, rgb in colors}
            assert (230, 0, 0) in {rgb for _, rgb in colors}


def test_missing_question_target_refuses(bundle):
    job, config, _ = bundle
    config["questions"][0]["names"][-1] = "missing-decoy"
    write(job / "stage-sheet.json", config)
    out = job / "new-out"
    result = cli("stage-sheet", job, "0", "--out", str(out), "--plan-only")
    assert result.returncode != 0 and "missing-decoy" in result.stderr
    assert not out.exists()


def test_existing_output_is_not_touched(bundle):
    job, config, _ = bundle
    out = job / config["source"]
    initial = out.read_bytes()
    result = cli("stage-sheet", job, "0", "--out", str(out), "--plan-only")
    assert result.returncode != 0 and out.read_bytes() == initial


@pytest.fixture
def accepted_job(tmp_path):
    from pathlib import Path

    from test_modelling_plan_1896 import inputs

    scene, split, recipe, _, _, spec = getattr(inputs, "__wrapped__")(tmp_path)
    spec["profile"] = "vpm"
    write(recipe, spec)
    root = Path(__file__).resolve().parents[1]
    parts = json.loads((root / "jobs/4bk-k3/parts/k3_parts_v001.json").read_bytes())
    write(tmp_path / "parts.json", parts)
    write(tmp_path / "request.json", dict(scenario="oks-vpm", stage="body", goal="control_copy",
                                          request_text="Сделать только контрольную копию"))
    write(tmp_path / "stage-sheet.json", dict(source=scene.name, split=split.name, recipe=recipe.name,
                                             parts="parts.json", request="request.json"))
    return tmp_path


@pytest.fixture
def proposal_owner(monkeypatch):
    """Test double at #2280's explicit branch interface, not at the generator."""
    from types import SimpleNamespace

    calls = []

    def check(request, parts, plan):
        manifest = plan / "modelling_plan.json"
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        assert json.loads(request.read_bytes())["step3_plan_sha256"] == digest
        picture = hashlib.sha256((plan / "modelling_plan.png").read_bytes()).hexdigest()
        assert json.loads(manifest.read_bytes())["sheet_sha256"] == picture
        calls.append(plan.name)
        return dict(status="pass", parts_sha256=hashlib.sha256(parts.read_bytes()).hexdigest(),
                    plan=dict(manifest_sha256=digest, picture_sha256=picture, picture="modelling_plan.png"))

    monkeypatch.setitem(sys.modules, "dt_ai.parts.proposal_check", SimpleNamespace(check_proposal=check))
    return calls


def test_step3_writes_shared_local_record_and_refuses_each_changed_input(accepted_job, proposal_owner):
    from dt_ai.intake.stage_sheet import StageSheetError, stage_decision, stage_sheet

    def decide():
        return stage_decision(accepted_job, "3", sheet_data["sha256"], "принимаю",
                              who="artsafro", session="k3-test", source="opencode")

    sheet_data = stage_sheet(accepted_job, "3")
    assert sheet_data["stage"] == "3" and len(proposal_owner) == 1
    assert sheet_data["proposal_check"]["picture"] == "modelling_plan.png"
    record = decide()
    target = accepted_job / "gate1/confirmation.json"
    assert record == json.loads(target.read_bytes())
    assert record["schema"] == "agr-gate1-confirmation/1"
    assert record["stage"] == "gate1" and "session" not in record
    [provenance] = list(target.parent.glob("session-*.json"))
    bound = json.loads(provenance.read_bytes())
    assert (bound["session"], bound["stage"], bound["confirmation_sha256"]) == (
        "k3-test", "3", hashlib.sha256(target.read_bytes()).hexdigest())
    assert record["status"] == "local" and record["project_ref"] is None
    assert record["parts_list_sha256"] == sheet_data["inputs"]["parts"]
    before = target.read_bytes()
    for name in ("synthetic.fbx", "split.json", "recipe.json", "parts.json", "request.json"):
        path = accepted_job / name
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(StageSheetError, match="устарел"):
            decide()
        assert target.read_bytes() == before
        path.write_bytes(original)


def test_modelling_plan_replaced_while_combined_png_stays_same(accepted_job, proposal_owner):
    from pathlib import Path

    from dt_ai.intake.stage_sheet import StageSheetError, stage_sheet, validate_sheet

    data = stage_sheet(accepted_job, "3")
    plan_image = Path(data["receipt"]).parent / "modelling_plan.png"
    plan_image.write_bytes(plan_image.read_bytes() + b" ")
    with pytest.raises(StageSheetError, match="устарел"):
        validate_sheet(accepted_job, "3", data["sha256"])


def test_local_reply_cannot_replace_project_confirmation(accepted_job, proposal_owner):
    from dt_ai.intake.stage_sheet import StageSheetError, stage_decision, stage_sheet

    data = stage_sheet(accepted_job, "3")
    kwargs = dict(who="artsafro", session="test", source="opencode")
    record = stage_decision(accepted_job, "3", data["sha256"], "принимаю", **kwargs)
    target = accepted_job / "gate1/confirmation.json"
    write(target, dict(record, status="project", project_ref="https://example.org/decision"))
    sealed = target.read_bytes()
    with pytest.raises(StageSheetError, match="проектное подтверждение"):
        stage_decision(accepted_job, "3", data["sha256"], "отклоняю", **kwargs)
    assert target.read_bytes() == sealed


def test_readback_uses_existing_owner_and_refuses_false_success(bundle, monkeypatch):
    from dt_ai.intake import scene_prepare, stage_sheet

    job, config, _ = bundle
    config.update(questions=[], review_scene="current.blend", review_frame="W01")
    write(job / "stage-sheet.json", config)
    (job / config["review_scene"]).write_bytes(b"scene")
    calls = []

    def render(script, args, _blender):
        assert script.name == "stage2_review.py"
        assert args[:2] == ["--load", job / config["review_scene"]]
        assert args[3] == config["review_frame"]
        out = args[2]
        out.mkdir()
        for label in ("iso", "window", "capsule", "cut")[:(4 if not calls else 3)]:
            Image.new("RGB", (40, 30), "gray").save(out / f"{label}.png")
        calls.append(out)

    monkeypatch.setattr(scene_prepare, "_blender", render)
    result = stage_sheet.stage_sheet(job, "readback")
    assert result["stage"] == "readback" and "review_scene" in result["inputs"]
    out = job / "not-produced"
    with pytest.raises(FileNotFoundError, match="cut.png"):
        stage_sheet.stage_sheet(job, "readback", out=out)
    assert not out.exists()


@pytest.mark.parametrize("scope", [[], [1], [2, 2], [float("nan"), 3], [0, float("inf")]])
def test_invalid_numeric_scope_does_not_publish(bundle, scope):
    job, config, _ = bundle
    write(job / "stage-sheet.json", dict(config, floor_z_m=scope))
    result = cli("stage-sheet", job, "0", "--plan-only")
    assert result.returncode == 2 and not (job / "stage-sheets").exists()


def test_proposal_branch_interface(accepted_job):
    """Run with #2280 module on dt_ai.parts.__path__, or when #2280 is merged."""
    from dt_ai.intake.stage_sheet import _optional_module, stage_sheet

    if _optional_module("dt_ai.parts.proposal_check") is None:
        pytest.skip("proposal-check #2280 not on this checkout")
    data = stage_sheet(accepted_job, "3")
    assert data["proposal_check"]["picture"] == "modelling_plan.png"


def test_gate1_reader_is_optional_and_receives_only_current_sheet(accepted_job, proposal_owner, monkeypatch):
    from types import SimpleNamespace

    from dt_ai.intake import stage_sheet as stage

    data = stage.stage_sheet(accepted_job, "3")
    real_loader = stage._optional_module
    monkeypatch.setattr(stage, "_optional_module", lambda name: None if name.endswith(".gate1") else real_loader(name))
    info = {"who": "artsafro", "session": "k3-test", "source": "dsh"}
    stage.stage_decision(accepted_job, "3", data["sha256"], "принимаю", **info)
    assert stage.current_gate1(accepted_job, data["sha256"]) is False
    monkeypatch.setattr(stage, "_optional_module", real_loader)
    calls = []
    owner = SimpleNamespace(gate1_confirmed=lambda job: calls.append(job) or True)
    monkeypatch.setitem(sys.modules, "dt_ai.parts.gate1", owner)
    assert stage.current_gate1(accepted_job, data["sha256"]) is True
    assert calls == [accepted_job]
    other = stage.stage_sheet(accepted_job, "3")
    assert stage.current_gate1(accepted_job, other["sha256"]) is False
    assert calls == [accepted_job]


def test_refuses_receipt_edit_even_when_png_and_current_inputs_match(bundle):
    from pathlib import Path

    job, _, _ = bundle
    data = sheet(job)
    target = Path(data["receipt"])
    payload = json.loads(target.read_bytes())
    payload["questions"][0]["highlighted_names"][0] = "wrong-object-with-same-count"
    write(target, payload)
    assert reply(job, data, "принимаю").returncode == 2


def test_rechecks_inputs_changed_during_composition(bundle, monkeypatch):
    from dt_ai.intake import stage_sheet as stage, stage_sheet_picture as picture

    job, config, _ = bundle
    original = picture.compose

    def change(*args, **kw):
        result = original(*args, **kw)
        (job / config["source"]).write_bytes(b"replaced during the run")
        return result

    monkeypatch.setattr(picture, "compose", change)
    out = job / "stale-output"
    with pytest.raises(stage.StageSheetError, match="устарел"):
        stage.stage_sheet(job, "0", out=out, plan_only=True)
    assert not out.exists()


def test_new_split_invalidates_fallback_and_duplicate_input_refused(bundle):
    job, config, _ = bundle
    config["split"] = "future.json"
    write(job / "stage-sheet.json", config)
    data = sheet(job)
    assert data["inputs"]["split"] is None
    os.link(job / config["source"], job / config["split"])
    assert reply(job, data, "принимаю").returncode == 2
    result = cli("stage-sheet", job, "0", "--plan-only")
    assert result.returncode == 2 and "Повтор входного файла" in result.stderr


@pytest.mark.xfail(strict=False, raises=AssertionError,
                   reason="TODO #2276: merge both readers and expose separate local-pilot admission")
def test_real_proposal_and_gate1_consumers(accepted_job):
    from dt_ai.intake.stage_sheet import _optional_module, current_gate1, stage_decision, stage_sheet

    assert _optional_module("dt_ai.parts.proposal_check") is not None
    assert _optional_module("dt_ai.parts.gate1") is not None
    data = stage_sheet(accepted_job, "3")
    stage_decision(accepted_job, "3", data["sha256"], "принимаю", who="artsafro", session="test", source="opencode")
    assert current_gate1(accepted_job, data["sha256"]) is True
