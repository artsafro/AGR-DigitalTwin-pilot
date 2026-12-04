"""new-case: replay the K3 keep proposal through the actual AGR command."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
K3 = ROOT / "tests/fixtures/proposal_check/k3_parts.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def request(**fields):
    return {"scenario": "oks-vpm", "stage": "body", "goal": "model", **fields}


def invoke(req, parts, *extra):
    result = subprocess.run(
        [sys.executable, "-X", "utf8=0", "-m", "dt_ai.cli.agr", "proposal-check",
         str(req), str(parts), *map(str, extra)], cwd=req.parent,
        capture_output=True, encoding="utf-8", check=False,
    )
    assert result.stdout, result.stderr
    return result.returncode, json.loads(result.stdout)


def codes(result):
    return {reason["code"] for reason in result["reasons"]}


def test_k3_cli_refuses_wall_and_window_keep(tmp_path):
    rc, result = invoke(put(tmp_path / "request.json", request()), K3)
    assert rc == 2 and result["status"] == "refuse"
    assert {(r["code"], r.get("part_id")) for r in result["reasons"]} >= {
        ("body_keep", "WallsOpenings"), ("window_keep", "FramesInBlocks"),
    }
    assert all(any("а" <= c <= "я" for c in r["message"].lower()) for r in result["reasons"])
    assert "parts_sha256" not in result


@pytest.fixture
def model(tmp_path):
    parts = json.loads(K3.read_bytes())
    parts["parts"][0]["operation"] = "contour_rebuild"
    parts["parts"][1].update(operation="library_replace", library_ref="windows/F73/type-a")
    req = request(
        body={"operation": "lattice", "input": "BodyPlan",
              "measurements": ["Контуры этажей", "Отметки и размеры проёмов"],
              "acceptance_material": ["Сечения с наложением на исходник", "Обзор результата"]},
        windows={"type_determination": "Сверить форму и габариты проёмов с обмерами",
                 "library_match": "Проверить профиль F73, членение и габариты",
                 "generator_when": "При отсутствии совпадения в библиотеке"},
    )
    return req, parts, put(tmp_path / "request.json", req), put(tmp_path / "parts.json", parts)


@pytest.mark.parametrize("scenario", ["oks-vpm", "oks-npm"])
def test_model_route_passes(model, scenario):
    from dt_ai.parts.proposal_check import check_proposal

    req, _, req_path, parts_path = model
    put(req_path, {**req, "scenario": scenario})
    result = check_proposal(req_path, parts_path)
    assert result["status"] == "pass" and result["reasons"] == []
    assert result["parts_sha256"] == sha(parts_path)
    assert result["request_sha256"] == sha(req_path)


def test_control_copy_needs_its_own_request(tmp_path):
    from dt_ai.parts.proposal_check import check_proposal

    path = put(tmp_path / "req.json", request(goal="control_copy"))
    assert check_proposal(path, K3)["status"] == "refuse"
    for evidence in ({"request_text": "Сделать только контрольную копию"},
                     {"approval_ref": "artem/user-message/123"}):
        put(path, request(goal="control_copy", **evidence))
        assert check_proposal(path, K3)["status"] == "pass"


def test_windows_stage_keeps_body_context_but_not_the_window_block(model):
    from dt_ai.parts.proposal_check import check_proposal

    req, parts, req_path, parts_path = model
    put(req_path, request(stage="windows", windows=req["windows"]))
    parts["parts"][0]["operation"] = "keep"
    put(parts_path, parts)
    assert check_proposal(req_path, parts_path)["status"] == "pass"
    parts["parts"][1]["operation"] = "keep"
    del parts["parts"][1]["library_ref"]
    put(parts_path, parts)
    result = check_proposal(req_path, parts_path)
    assert result["status"] == "refuse" and codes(result) == {"window_keep"}


@pytest.fixture
def plan(model, tmp_path):
    req, _, req_path, _ = model
    font = (Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf" if os.name == "nt"
            else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    scene = tmp_path / "synthetic.fbx"
    scene.write_bytes(b"synthetic scene: exact identity only")
    split = put(tmp_path / "split.json", {
        "schema": "agr-oks-split/1", "status": "accepted", "object": "Учебный ОКС",
        "scene_sha256": sha(scene), "approval_ref": "synthetic split acceptance",
        "layers": ["01_ТЕЛО"], "objects": [{"name": "Стена", "layer": "01_ТЕЛО", "family": "Стены"}],
    })
    recipe = put(tmp_path / "recipe.json", {
        "schema": "agr-oks-modelling-recipe/1", "split_sha256": sha(split), "profile": "vpm",
        "simplification_cm": 7, "simplification": "Плоские стены", "typical_floors": "Один этаж",
        "expected_triangles": 100, "planning_ceiling_triangles": 150,
        "comparison": "Учебное сравнение",
        "rows": [{"layer": "01_ТЕЛО", "family": "Стены", "representation": "geometry", "reason": "Обмер"}],
    })
    out = tmp_path / "sheet"
    made = subprocess.run([sys.executable, str(ROOT / "tools/methods/body/modelling_plan.py"),
                           str(split), str(scene), str(recipe), str(out), "--font", str(font)],
                          cwd=tmp_path, capture_output=True, check=False)
    assert made.returncode == 0, made.stderr
    manifest = out / "modelling_plan.json"
    put(req_path, {**req, "step3_plan_sha256": sha(manifest)})
    return out, manifest, out / "modelling_plan.png"


def test_step3_real_producer_round_trip(model, plan):
    _, _, req, parts = model
    out, manifest, png = plan
    rc, result = invoke(req, parts, out)
    assert rc == 0 and result["status"] == "pass"
    assert result["plan"] == {"manifest_sha256": sha(manifest), "picture_sha256": sha(png),
                              "picture": "modelling_plan.png"}


def test_step3_rejects_source_render_and_rebinding(model, plan, tmp_path):
    from dt_ai.parts.proposal_check import check_proposal

    _, _, req, parts = model
    out, manifest, png = plan
    source = tmp_path / "source.png"
    Image.new("RGB", (100, 100), "blue").save(source)
    assert check_proposal(req, parts, source)["status"] == "refuse"
    assert check_proposal(req, parts)["status"] == "refuse"  # cannot omit a requested sheet
    png.write_bytes(source.read_bytes())
    assert "step3_picture" in codes(check_proposal(req, parts, out))
    put(manifest, {**json.loads(manifest.read_bytes()), "sheet_sha256": sha(png)})
    assert "step3_manifest" in codes(check_proposal(req, parts, out))


def test_step3_refuses_threshold(model, plan):
    from dt_ai.parts.proposal_check import check_proposal

    req, _, req_path, parts = model
    out, manifest, _ = plan
    data = json.loads(manifest.read_bytes())
    put(manifest, {**data, "expected_triangles": data["planning_ceiling_triangles"]})
    put(req_path, {**req, "step3_plan_sha256": sha(manifest)})
    assert "step3_manifest" in codes(check_proposal(req_path, parts, out))


def test_invalid_or_stale_inputs_do_not_reuse_pass(model):
    from dt_ai.parts.proposal_check import check_proposal

    req, _, req_path, parts = model
    assert check_proposal(req_path, parts)["status"] == "pass"
    for text in ("", "{}", "[", '{"goal":"model","goal":"control_copy"}',
                 json.dumps({**req, "stage": "texture"}), json.dumps({**req, "f": float("nan")}),
                 json.dumps({**req, "f": float("inf")}), json.dumps({**req, "f": 1e999}),
                 json.dumps({**req, "request_text": "\ud800"})):
        req_path.write_text(text, encoding="utf-8")
        first = check_proposal(req_path, parts)
        assert first["status"] == "refuse" and "parts_sha256" not in first
        assert check_proposal(req_path, parts) == first
    put(req_path, req)
    original = parts.read_bytes()
    bad = json.loads(original)
    bad["parts"].append({"id": "TruncatedDecoy", "operation": "keep"})
    put(parts, bad)
    assert "invalid_parts" in codes(check_proposal(req_path, parts))
    parts.write_bytes(original)
    assert check_proposal(req_path, parts)["status"] == "pass"


def test_stale_picture_stops_cli_even_with_valid_model(model, plan):
    _, _, req, parts = model
    out, _, png = plan
    png.write_bytes(png.read_bytes() + b"changed")
    rc, result = invoke(req, parts, out)
    assert rc == 2 and result["status"] == "refuse"
    assert "step3_picture" in codes(result) and "parts_sha256" not in result


def test_aliased_inputs_are_read_only(model, tmp_path):
    from dt_ai.parts.proposal_check import check_proposal

    _, _, request_path, _ = model
    original = request_path.read_bytes()
    hardlink = tmp_path / "alias.json"
    os.link(request_path, hardlink)
    for path in (request_path.parent / "." / request_path.name, hardlink):
        assert "input_alias" in codes(check_proposal(request_path, path))
        assert path.read_bytes() == original
    assert request_path.read_bytes() == original


@pytest.mark.parametrize("operation,extra", [
    ("primitive", {"build_as": "box"}), ("from_face", {}),
    ("library_replace", {"library_ref": "wall-a"}), ("detail_per_profile", {}),
    ("to_texture", {"triangle_budget": {"npm": 0, "vpm": 0}}),
])
def test_body_operation_cannot_contradict_lattice(model, operation, extra):
    from dt_ai.parts.proposal_check import check_proposal

    _, parts, req_path, parts_path = model
    parts["parts"][0].update(operation=operation, **extra)
    put(parts_path, parts)
    result = check_proposal(req_path, parts_path)
    assert result["status"] == "refuse"
    assert any(r["code"] == "body_operation" and r["part_id"] == "WallsOpenings" for r in result["reasons"])


def test_changed_input_fails_before_pass_and_resets(model, monkeypatch):
    from dt_ai.parts import proposal_check

    _, parts, req_path, parts_path = model
    classify = proposal_check._model_reasons

    def change_parts_after_capture(req, parsed):
        parts["parts"][0]["operation"] = "keep"
        put(parts_path, parts)
        return classify(req, parsed)

    with monkeypatch.context() as patch:
        patch.setattr(proposal_check, "_model_reasons", change_parts_after_capture)
        result = proposal_check.check_proposal(req_path, parts_path)
        assert "input_changed" in codes(result) and "parts_sha256" not in result
    assert "body_keep" in codes(proposal_check.check_proposal(req_path, parts_path))
    parts["parts"][0]["operation"] = "contour_rebuild"
    put(parts_path, parts)
    assert proposal_check.check_proposal(req_path, parts_path)["status"] == "pass"
