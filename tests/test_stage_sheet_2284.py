"""new-case: current stage picture, exact question coverage and local reply provenance."""
import hashlib
import json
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
                          capture_output=True, encoding="utf-8", env={**__import__("os").environ, "PYTHONUTF8": "1"})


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
