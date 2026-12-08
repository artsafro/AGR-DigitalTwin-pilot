"""new-case: current stage picture, exact question coverage and local reply provenance."""
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo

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


@pytest.fixture
def staged_bootstrap(tmp_path, monkeypatch):
    monkeypatch.setenv("AGR_INTAKE_ROOT", str(tmp_path))
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    source = inputs / "incoming.fbx"
    source.write_bytes(b"authorized fixture copy")
    job = tmp_path / "jobs" / "fixture-job"
    job.mkdir(parents=True)
    source_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    dump = synthetic_dump()
    dump["sha256"] = source_sha
    cached = write(job / "stage-sheet-dump.json", dump)
    receipt = {
        "schema": "opencode-stage-sheet-input/1", "source_sha256": source_sha,
        "dump_sha256": hashlib.sha256(cached.read_bytes()).hexdigest(),
        "section": "fixture section", "floor_z_m": [-1.0, 7.0],
        "coverage": "complete-section-at-floor-z", "scope_evidence": "fixture datum receipt",
    }
    write(job / "stage-sheet-input.json", receipt)
    return job, source, receipt


def test_bootstrap_new_job_is_consumable_once(staged_bootstrap):
    job, source, receipt = staged_bootstrap
    call = cli("stage-bootstrap", job.name, "inputs/incoming.fbx")
    assert call.returncode == 0, call.stderr
    result = json.loads(call.stdout)
    config = job / "stage-sheet.json"
    before = config.read_bytes()
    assert result == {
        "schema": "agr-stage-bootstrap/1", "status": "prepared", "job": job.name, "config": str(config),
        "config_sha256": hashlib.sha256(before).hexdigest(), "source_sha256": receipt["source_sha256"],
        "input_sha256": hashlib.sha256((job / "stage-sheet-input.json").read_bytes()).hexdigest(),
        "scope": receipt, "step0_accepted": False,
    }
    assert {p.name for p in job.iterdir()} == {"stage-sheet.json", "stage-sheet-dump.json", "stage-sheet-input.json"}
    assert sheet(job)["stage"] == "0"
    repeat = cli("stage-bootstrap", job.name, "inputs/incoming.fbx")
    assert repeat.returncode == 2
    assert json.loads(repeat.stdout)["status"] == "blocked"
    assert config.read_bytes() == before
    assert source.read_bytes() == b"authorized fixture copy"
    assert not (job / "gate1").exists()


@pytest.mark.parametrize("case", ["unregistered", "missing", "unknown_coverage", "nan", "source_changed", "dump_changed", "alias"])
def test_bootstrap_refuses_unbound_inputs_without_writes(staged_bootstrap, case):
    job, source, receipt = staged_bootstrap
    receipt_path = job / "stage-sheet-input.json"
    source_arg = "inputs/incoming.fbx"
    if case == "unregistered":
        source_arg = str(source)
    elif case == "missing":
        receipt_path.unlink()
    elif case == "unknown_coverage":
        write(receipt_path, {**receipt, "coverage": "partial"})
    elif case == "nan":
        write(receipt_path, {**receipt, "floor_z_m": [float("nan"), 7]})
    elif case == "source_changed":
        source.write_bytes(b"stale source")
    elif case == "dump_changed":
        (job / "stage-sheet-dump.json").write_bytes(b"{}")
    elif case == "alias":
        os.link(source, source.with_name("other.fbx"))
    snapshot = {p: p.read_bytes() for p in job.iterdir()}
    call = cli("stage-bootstrap", job.name, source_arg)
    assert call.returncode == 2
    result = json.loads(call.stdout)
    assert result["status"] == "blocked" and result["reason"] and result["step0_accepted"] is False
    assert {p: p.read_bytes() for p in job.iterdir()} == snapshot


def sheet(job, *args):
    result = cli("stage-sheet", job, "3", "--plan-only", *args)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def reply(job, receipt, text):
    return cli("stage-decision", job, receipt["stage"], "--sheet", receipt["sha256"], "--text", text,
               "--who", "reviewer", "--source", "opencode", "--session", "test-session")


@pytest.fixture
def partial_bundle(bundle):
    job, config, groups = bundle
    ids = groups[0]
    (job / "assembly.max").write_bytes(b"synthetic assembly, not a Max measurement")
    Image.new("RGB", (180, 120), "skyblue").save(job / "assembly.png")
    report = dict(
        schema="agr-partial-review/1", inventory_ids=ids, detached_ids=ids[:36], bake_ids=[],
        remainder=[dict(ids=ids[36:69], status="deferred", reason="Behind nominated plane"),
                   dict(ids=ids[69:85], status="deferred", reason="Support step"),
                   dict(ids=ids[85:97], status="deferred", reason="Side face"),
                   dict(ids=ids[97:], status="deferred", reason="Competing reference")],
        deferred_groups=[dict(id="W-e1d68591", reason="Drawing not verified")],
        method="separate_geometry", assembly="complete", assembled_ids=ids[:36], serial_placement_allowed=False,
        independent_steps=[dict(id="material-audit", text="Продолжай проверку материалов", who="reviewer",
                                session="earlier-session")],
    )
    write(job / "review.json", report)
    config.update(review_report="review.json", review_artifact="assembly.max", review_picture="assembly.png")
    config.pop("questions")
    write(job / "stage-sheet.json", config)
    return job, config, report


def partial_sheet(job):
    result = cli("stage-sheet", job, "readback", "--plan-only")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def partial_read(job, data):
    return cli("stage-decision", job, "readback", "--sheet", data["sha256"], "--read")


def test_partial_review_refuses_to_show_12_of_36(partial_bundle):
    job, _, report = partial_bundle
    report.update(assembly="partial", assembled_ids=report["detached_ids"][:12])
    write(job / "review.json", report)

    result = cli("stage-sheet", job, "readback", "--plan-only")
    assert result.returncode == 2, result.stdout
    assert "12 из 36" in result.stderr
    assert not list((job / "stage-sheets").iterdir())


def test_partial_review_refuses_legacy_12_of_36_decision_on_restart(partial_bundle):
    job, _, report = partial_bundle
    data = partial_sheet(job)
    result = reply(job, data, "Да")
    assert result.returncode == 0, result.stderr
    record = json.loads(result.stdout)

    # Recreate the former format: internally consistent digests, but a question
    # highlighting all 36 and a saved yes when only 12 were assembled.
    report.update(assembly="partial", assembled_ids=report["detached_ids"][:12])
    report_path = write(job / "review.json", report)
    receipt_path = job / data["receipt"]
    receipt = json.loads(receipt_path.read_bytes())
    del receipt["sha256"]
    receipt["inputs"]["review_report"] = hashlib.sha256(report_path.read_bytes()).hexdigest()

    def digest(payload):
        return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                         separators=(",", ":")).encode("utf-8")).hexdigest()

    receipt.update(partial_review=report, inputs_sha256=digest(receipt["inputs"]))
    metadata = PngInfo()
    metadata.add_text("review_binding", digest(receipt))
    png = job / data["png"]
    with Image.open(png) as image:
        metadata.add_itxt("review_caption", image.info["review_caption"])
        picture = image.copy()
    picture.save(png, pnginfo=metadata)
    receipt["sha256"] = hashlib.sha256(png.read_bytes()).hexdigest()
    write(receipt_path, receipt)
    record.update(partial_review=report, inputs=receipt["inputs"], sheet_sha256=receipt["sha256"])
    legacy_record = write(job / "stage-sheets" / f"readback-{receipt['sha256']}-decision.json", record)
    before = legacy_record.read_bytes()

    restarted = partial_read(job, receipt)
    assert restarted.returncode == 2, restarted.stdout[:200]
    assert "12 из 36" in restarted.stderr
    retried = reply(job, receipt, "Да")
    assert retried.returncode == 2 and "12 из 36" in retried.stderr
    assert legacy_record.read_bytes() == before


def test_partial_review_survives_a_fresh_process_without_promoting_stage(partial_bundle):
    job, _, report = partial_bundle
    data = partial_sheet(job)
    assert data["questions"][0]["highlighted_names"] == sorted(report["detached_ids"])
    assert data["reply_options"] == ["Да", "Нет"]
    assert "floor_review" not in data
    with Image.open(data["png"]) as image:
        caption = image.info["review_caption"]
    # The merged compose call must render the same scoped criteria as the receipt.
    assert all(criterion in caption for criterion in data["judge"])
    assert "Как ответить: Да  /  Нет" in caption
    result = reply(job, data, "Да!")
    assert result.returncode == 0, result.stderr
    saved = json.loads(result.stdout)
    assert saved["decision"] == "partial_accept" and saved["stage_accepted"] is False
    assert saved["partial_review"] == report
    assert saved["text"] == "Да!" and saved["who"] == "reviewer" and saved["session"] == "test-session"
    assert saved["sheet_sha256"] == data["sha256"]
    for role, name in {"review_report": "review.json", "review_artifact": "assembly.max"}.items():
        assert saved["inputs"][role] == hashlib.sha256((job / name).read_bytes()).hexdigest()
    restarted = partial_read(job, data)
    assert restarted.returncode == 0, restarted.stderr
    assert json.loads(restarted.stdout) == saved
    before = {p: p.read_bytes() for p in (job / "stage-sheets").rglob("*.json")}
    replay = reply(job, data, "Да!")
    assert replay.returncode == 0 and json.loads(replay.stdout) == saved
    assert {p: p.read_bytes() for p in (job / "stage-sheets").rglob("*.json")} == before
    assert not (job / "stage-sheets" / "readback-decision.json").exists()


@pytest.mark.parametrize("mutation", ["unknown", "overlap", "missing", "extra_question", "serial", "assembly"])
def test_partial_review_refuses_invalid_scope(partial_bundle, mutation):
    job, config, report = partial_bundle
    if mutation == "unknown":
        report["detached_ids"][0] = report["inventory_ids"][0] = "not in source"
    elif mutation == "overlap":
        report["bake_ids"].append(report["detached_ids"][0])
    elif mutation == "missing":
        report["remainder"][0]["ids"].pop()
    elif mutation == "extra_question":
        config["questions"] = [dict(names=report["detached_ids"], question="Уточнить?", proposal="Оставить",
                                    reply_options=["Да", "Нет"])]
    elif mutation == "serial":
        report["serial_placement_allowed"] = True
    else:
        report["assembled_ids"].append(report["remainder"][0]["ids"][0])
    write(job / "review.json", report)
    write(job / "stage-sheet.json", config)
    result = cli("stage-sheet", job, "readback", "--plan-only")
    assert result.returncode == 2, result.stdout
    assert not list((job / "stage-sheets").iterdir())


@pytest.mark.parametrize("name", ["review.json", "assembly.max", "assembly.png"])
def test_partial_replay_refuses_stale_inputs_on_read_and_write(partial_bundle, name):
    job, _, _ = partial_bundle
    data = partial_sheet(job)
    assert reply(job, data, "Да").returncode == 0
    record, = (job / "stage-sheets").glob("*-decision.json")
    before = record.read_bytes()
    with (job / name).open("ab") as stream:
        stream.write(b"changed bytes")
    assert partial_read(job, data).returncode == 2
    assert reply(job, data, "Да").returncode == 2
    assert record.read_bytes() == before


def test_partial_replay_refuses_other_sheet_and_conflicting_reply(partial_bundle):
    job, _, _ = partial_bundle
    first, second = partial_sheet(job), partial_sheet(job)
    assert first["sha256"] != second["sha256"]
    assert reply(job, first, "Да").returncode == 0
    record, = (job / "stage-sheets").glob("*-decision.json")
    before = record.read_bytes()
    assert partial_read(job, second).returncode == 2
    assert cli("stage-decision", job, "readback", "--read", "--sheet", first["sha256"],
               "--receipt", second["receipt"]).returncode == 2
    assert reply(job, first, "Нет").returncode == 2
    assert record.read_bytes() == before


def test_partial_parallel_retries_share_one_record(partial_bundle):
    job, _, _ = partial_bundle
    data = partial_sheet(job)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = list(pool.map(lambda _: reply(job, data, "Да"), range(2)))
    assert all(result.returncode == 0 for result in writes), [result.stderr for result in writes]
    assert json.loads(writes[0].stdout) == json.loads(writes[1].stdout) == json.loads(partial_read(job, data).stdout)
    record, = (job / "stage-sheets").glob("*-decision.json")
    modified = json.loads(record.read_bytes())
    modified["stage_accepted"] = True
    write(record, modified)
    assert partial_read(job, data).returncode == 2


def test_partial_review_asks_on_ambiguous_reply_and_saves_explicit_no(partial_bundle):
    job, _, _ = partial_bundle
    data = partial_sheet(job)
    for text in ("Да, но не все", "принимаю", "Да?", "неплохо, только они не все расставлены"):
        result = reply(job, data, text)
        assert result.returncode == 0 and set(json.loads(result.stdout)) == {"clarifying_question"}
    assert partial_read(job, data).returncode == 2
    denied = reply(job, data, "Нет.")
    assert denied.returncode == 0 and json.loads(denied.stdout)["decision"] == "partial_reject"
    assert json.loads(partial_read(job, data).stdout)["stage_accepted"] is False


def test_verified_resume_keeps_body_checkpoint_separate_from_partial_review(partial_bundle):
    job, _, _ = partial_bundle
    data = partial_sheet(job)
    assert reply(job, data, "Да").returncode == 0
    visual = json.loads(partial_read(job, data).stdout)
    record, = (job / "stage-sheets").glob("*-decision.json")
    body = job / "verified-body.fbx"
    body.write_bytes(b"separately verified body checkpoint fixture")

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    step, = visual["partial_review"]["independent_steps"]
    plan = write(job / "resume.json", dict(schema="verified-resume/1", run_id="k3-shaped-fixture", inputs=[
        dict(path=path.relative_to(job).as_posix(), sha256=digest(path))
        for path in (record, job / "review.json", job / "assembly.max")
    ], stages=[dict(id="body", artifact=body.name, receipt="body.json", checks=["readback"]),
               dict(id=step["id"], artifact="audit.txt", receipt="audit.json", checks=["readback"])]))
    write(job / "body.json", dict(stage="body", plan_sha256=digest(plan), previous_receipt_sha256=None,
                                  artifact_sha256=digest(body), status="pass", checks={"readback": "pass"}))
    command = [sys.executable, "tools/qa/production_preflight.py", "resume", str(plan)]
    result = subprocess.run(command, capture_output=True, check=True)
    assert json.loads(result.stdout)["checkpoint"]["artifact_sha256"] == digest(body)
    assert json.loads(result.stdout)["next_stage"] == step["id"] == "material-audit"
    assert visual["stage_accepted"] is visual["partial_review"]["serial_placement_allowed"] is False
    record.write_bytes(record.read_bytes() + b" ")
    assert subprocess.run(command, capture_output=True).returncode == 2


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
