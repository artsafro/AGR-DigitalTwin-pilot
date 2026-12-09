"""Scenario router (tools/hooks/scenario_router.py) and its table docs/scenarios/scenarios.json."""
import importlib.util
import json
import os
import re
import subprocess
import sys
from itertools import permutations
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TABLE = json.loads((ROOT / "docs/scenarios/scenarios.json").read_text(encoding="utf-8"))
PROMPT_HOOKS = ROOT / "tools/hooks/prompt_hooks.py"


def _router():
    spec = importlib.util.spec_from_file_location("scenario_router", ROOT / "tools/hooks/scenario_router.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


router = _router()


@pytest.mark.parametrize("prompt, cells, ask", [
    ("делаем ВПМ ОКС по Элеваторной", ["oks-vpm"], None),
    ("моделирую НПМ ОКС, средняя сложность", ["oks-npm"], None),
    ("НПМ: флора и МАФ по СПОЗУ", ["ground-npm"], None),
    ("НПМ упрощённый, благоустройство", ["ground-npm"], None),
    ("НПМ упрощённый для здания", ["oks-npm-lite"], None),
    ("Ground VPM для Ватутинок", ["ground-vpm"], None),
    ("сделай UCX для ОКС", ["oks-vpm"], None),
    ("ВПМ: ОКС и благоустройство", ["oks-vpm", "ground-vpm"], None),
    ("работаю с Ground", [], router.PROFILE_ASK),
    ("моделирую НПМ", [], router.OBJECT_ASK),
    ("нужны коллизии", [], router.UCX_ASK),
    ("посмотри PR и слей", [], None),
    ("npm install left-pad", [], None),
    ("http ссылка на lp файл", [], None),
])
def test_route(prompt, cells, ask):
    result = router.route(prompt, TABLE)
    assert result["cells"] == cells
    assert result["ask"] == ask


@pytest.mark.parametrize("prompt", ["типовая секция, базик, окна", "вот FBX, начни типовую секцию"])
def test_oks_without_product_asks(prompt):
    result = router.route(prompt, TABLE)
    assert result == {"profiles": [], "objects": ["oks"], "cells": [], "ask": router.PROFILE_ASK}
    assert "НПМ, НПМ упрощённый или ВПМ?" in result["ask"]


@pytest.mark.parametrize("word", ["секция", "типовую секцию", "базик", "окна"])
@pytest.mark.parametrize("form", [str.lower, str.upper, "начни: {}".format], ids=["lower", "upper", "prefixed"])
def test_oks_signal_variants(word, form):
    result = router.route(form(word), TABLE)
    assert result["objects"] == ["oks"]
    assert result["cells"] == [] and result["ask"] == router.PROFILE_ASK


@pytest.mark.parametrize("prompt, profile, kind, label", [
    ("НПМ ОКС UCX", "npm", "oks", "НПМ ОКС"),
    *((" ".join(words), "npm-lite", "ground", "НПМ (упрощённая) Ground")
      for words in sorted(set(permutations(("UCX", "UCX", "НПМ упрощённый", "Ground"))))),
])
def test_ucx_without_vpm_asks(prompt, profile, kind, label):
    result = router.route(prompt, TABLE)
    assert result["profiles"] == [profile]
    assert result["objects"] == [kind, "ucx"]
    assert result["ask"] and all(term in result["ask"] for term in ("UCX", "ВПМ", label, "ТЗ заказчика?"))
    assert result["cells"] == []


def test_ucx_with_explicit_vpm_keeps_both_profiles():
    result = router.route("UCX НПМ ВПМ ОКС", TABLE)
    assert result["cells"] == ["oks-npm", "oks-vpm"] and result["ask"] is None


@pytest.mark.parametrize("relative", [
    "docs/procedure/TASK_TO_MODEL.md",
    ".agents/skills/scenario/SKILL.md",
    ".claude/skills/scenario/SKILL.md",
])
def test_model_entry_sequence(relative):
    text = (ROOT / relative).read_text(encoding="utf-8")
    # One explicit sequence from either entry, not an independently inferred order.
    sequence = "`docs/scenarios/<cell>.md` -> `jobs/<ID>/TASK.md` / contract questions -> `jobs/<ID>/job.yaml` gates"
    assert sequence in text
    if relative.startswith("docs/"):
        assert ".agents/skills/scenario/SKILL.md#step-3" in text
    else:
        handover = text.split("## Step 4", 1)[0].split("## Step 3", 1)[1]
        assert "TASK_TO_MODEL.md#gates" in handover
        assert "eight gates" in handover
    assert "docs/procedure/TASK_TO_MODEL.md" in (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert (ROOT / ".agents/skills/scenario/SKILL.md").read_bytes() == (
        ROOT / ".claude/skills/scenario/SKILL.md").read_bytes()


def test_oks_vpm_route_policy():
    cell = (ROOT / "docs/scenarios/oks-vpm.md").read_text(encoding="utf-8")
    route = cell.split("## Route by stage", 1)[1].split("## Etalons", 1)[0]
    # #1895: stage-1 body = lattice only [D373]/[D392]; D250/R14 stay only as history for the body
    for required in ("agr body", "[D373]", "[D392]", "body", "windows", "roof", "after Gate 1", "R14",
                     "path: deviation", "all eight gates", "[D250]", "AGR Tools stages 2–4"):
        assert required in route, required
    assert "AGR Tools stages 1–4" not in route and "dt_ai.ops" not in route
    procedure = (ROOT / "docs/procedure/TASK_TO_MODEL.md").read_text(encoding="utf-8")
    operations = next(line for line in procedure.splitlines() if line.startswith("| operations |"))
    assert "oks-vpm.md#route-by-stage" in operations
    assert "cell's standard route" in operations
    decision = next(line for line in (ROOT / "docs/decisions.md").read_text(encoding="utf-8").splitlines()
                    if line.startswith("| D250 |"))
    assert "2026-11-11" in decision and "path: deviation" in decision


def test_real_building_cold_run_pointer():
    text = (ROOT / "docs/procedure/TASK_TO_MODEL.md").read_text(encoding="utf-8")
    assert "No real-building run is required." not in text
    assert "../../jobs/KPP1/cold-run-1172/RUN-LOG.md" in text


@pytest.mark.parametrize("relative", [
    "docs/procedure/TASK_TO_MODEL.md", ".agents/skills/scenario/SKILL.md",
    ".claude/skills/scenario/SKILL.md",
])
def test_model_entry_links(relative):
    source = ROOT / relative
    for target in re.findall(r"\]\(([^)]+)\)", source.read_text(encoding="utf-8")):
        path, _, anchor = target.partition("#")
        destination = (source.parent / path).resolve() if path else source
        assert destination.exists(), f"{relative}: {target}"
        if anchor:
            headings = re.findall(r"^#+ (.+)$", destination.read_text(encoding="utf-8"), re.M)
            slugs = {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-") for heading in headings}
            assert anchor in slugs, f"{relative}: missing anchor {target}"


GROUND_VPM = ROOT / "docs/scenarios/ground-vpm.md"
GROUND_STAGES = (
    "sources", "zero", "surfaces", "quads", "textures", "relief", "skirt", "ucx",
    "placement", "npm", "package", "validate", "sintez",
)


def _ground_stages(text):
    return re.findall(r"^\| \d+ — `([a-z]+)` \|", text, re.M)


def test_ground_vpm_ready():
    cell = next(c for c in TABLE["cells"] if c["id"] == "ground-vpm")
    assert cell["status"] == "ready"
    assert cell["card"] == "docs/scenarios/ground-vpm.md"
    result = router.check({"prompt": "Ground VPM"})
    assert cell["card"] in result["hookSpecificOutput"]["additionalContext"]


def test_ground_vpm_stage_order():
    import yaml

    stages = yaml.safe_load((ROOT / "docs/architecture/ground-route.events.yaml").read_text(encoding="utf-8"))
    ids = tuple(s["id"] for s in stages["stages"])
    # The scenario groups export/readback and packaging in one row; the map shows the handoff.
    assert ids[ids.index("npm") + 1:ids.index("validate")] == ("export", "package")
    assert tuple(s for s in ids if s != "export") == GROUND_STAGES
    assert tuple(_ground_stages(GROUND_VPM.read_text(encoding="utf-8"))) == GROUND_STAGES


def test_ground_vpm_gates():
    text = GROUND_VPM.read_text(encoding="utf-8")
    for gate in ("inputs", "parts", "operations", "budgets", "export_readback", "report", "visual", "checker"):
        assert f"| `{gate}` |" in text
    for token in ("Gate 1", "before build", "all eight", "passed=true", "final SINTEZ",
                  "Evidence checklist", "Stop and ask", "Minimal contract"):
        assert token in text


def test_ground_vpm_rules():
    text = GROUND_VPM.read_text(encoding="utf-8")
    for token in (
        "[D293]", "Blender / Max / AGR Tools", "one-line why", "flat Ground", "relief LAST",
        "[D298]", "no UCX at any thickness", "[D299]", "stand-in", "[D300]", "Artem",
        "[D301]", "<original>__<job>", "job manifest", "[D302]", "deleted", "placement report",
        "[D312]", "n-gon", "per-object triangle count", "face share", "before export triangulation",
        "6892291256", "opacity", "ALWAYS", "separate opacity", "diffuse with alpha",
        "50k / MAF 60k / Flora 70k", "[D167]", "2–3 options", "Artem cuts",
        "6893094521", "4096", "3.8–4.0 m", "overlap/stack", "no UV-overlap check",
        "same coordinates", "Ground geometry is the same", "512–1706", "S_ter - S_pz",
    ):
        assert token in text, token


def test_ground_vpm_command_limits():
    text = GROUND_VPM.read_text(encoding="utf-8")
    rows = {match[0]: match[1] for match in re.findall(
        r"^\| \d+ — `([a-z]+)` \| (.+)$", text, re.M)}
    # #1843: these stages name their existing command, not a blanket "no command" (RED) claim.
    for stage, command in {
        "zero": "agr zero",
        "surfaces": "agr ground site",
        "textures": "agr ground site",
        "relief": "agr ground site",
        "ucx": "agr ucx",
        "placement": "agr place",
        "sintez": "agr checker",
    }.items():
        assert command in rows[stage], stage
        assert "RED" not in rows[stage], stage
    # The false absence claims are gone everywhere.
    for token in ("is unavailable", "no generic", "no agr/dt placement command",
                  "no boundary/zero command", "no site-wide"):
        assert token not in text, token
    # The remaining manual / unwired items stay visible.
    for token in ("agr ucx", "obj-to-ucx", "obj-to-placement", "D366", "not_run",
                  "projection misses", "not a pass", "C18", "no D-id",
                  "preliminary SINTEZ", "D365"):
        assert token in text, token


def test_ground_vpm_stage_mutations():
    text = GROUND_VPM.read_text(encoding="utf-8")
    # Independent malformed sequences: empty, every omitted/repeated stage and each adjacent swap.
    rows = re.findall(r"^\| \d+ — `[a-z]+` \|.+$", text, re.M)
    assert len(rows) == len(GROUND_STAGES)
    mutants = [""]
    for row in rows:
        mutants.extend((text.replace(row, ""), text.replace(row, row + "\n" + row)))
    for left, right in zip(rows, rows[1:]):
        mutants.append(text.replace(left, "SWAP_ROW").replace(right, left).replace("SWAP_ROW", right))
    for mutant in mutants:
        assert tuple(_ground_stages(mutant)) != GROUND_STAGES


def test_table_points_at_real_files():
    ids = [c["id"] for c in TABLE["cells"]]
    assert len(ids) == len(set(ids))
    for cell in TABLE["cells"]:
        assert cell["status"] in ("ready", "todo"), cell["id"]
        if cell["status"] == "ready":
            assert (ROOT / cell["card"]).is_file(), cell["card"]
        for path in cell.get("reads", []):
            assert (ROOT / path).exists(), path
    for kind in TABLE["object_cell"].values():
        assert kind is None or any(c.startswith(kind + "-") for c in ids)


@pytest.mark.parametrize("card", sorted((ROOT / "docs/scenarios").glob("*.md")))
def test_card_links_and_decisions_exist(card):
    text = card.read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text):
        if target.startswith(("https://", "http://")):
            # External decision sources are not repository-relative files.
            from urllib.parse import urlsplit

            assert urlsplit(target).netloc, f"{card.name}: malformed external link {target}"
            continue
        assert (card.parent / target).resolve().exists(), f"{card.name}: {target}"
    for path in re.findall(r"`((?:jobs|tools|src|library|docs|\.agents)/[^`*<> ]+)`", text):
        assert (ROOT / path).exists(), f"{card.name}: {path}"
    known = set(re.findall(r"^\| (D\d+) ", (ROOT / "docs/decisions.md").read_text(encoding="utf-8"), re.M))
    for decision in set(re.findall(r"\[(D\d+)\]", text)):
        assert decision in known, f"{card.name}: unknown {decision}"


def test_cell_announced_once_per_session_and_question_repeats(tmp_path):
    transcript = tmp_path / "s.jsonl"
    transcript.write_text("", encoding="utf-8")
    payload = {"session_id": "s1", "transcript_path": str(transcript), "prompt": "ВПМ ОКС"}
    first = router.check(payload)
    assert "oks-vpm" in first["hookSpecificOutput"]["additionalContext"]
    assert router.check(payload) == {}
    assert router.check(payload | {"session_id": "s2"}) != {}
    ask = payload | {"prompt": "моделирую НПМ"}
    assert router.check(ask) and router.check(ask)
    conflict = payload | {"prompt": "НПМ ОКС UCX"}
    for _ in range(2):
        context = router.check(conflict).get("hookSpecificOutput", {}).get("additionalContext", "")
        assert "ТЗ заказчика?" in context and "Scenario cell" not in context


@pytest.mark.parametrize("length", [1199, 1200, 1201])
def test_task_length_boundary(length):
    task = "окна " + "x" * (length - 5)
    for prompt in (task, f"{task} C:/Мой диск/VPM sample.fbx,"):
        result = router.check({"prompt": prompt})
        if length <= 1200:
            assert router.PROFILE_ASK in result.get("hookSpecificOutput", {}).get("additionalContext", "")
        else:
            assert result == {}


@pytest.mark.parametrize("prompt", [
    "", "секц", "окнохранилище", "NaN inf", r'"C:\VPM\ОКС\sample.fbx"', "C:/VPM/ОКС sample.fbx)",
])
def test_non_task_is_silent(prompt):
    assert router.check({"prompt": prompt}) == {}


def test_slash_command_is_ignored():
    assert router.check({"prompt": "/handover ВПМ ОКС"}) == {}


@pytest.mark.parametrize("prompt", [
    "<pasted_content id=\"x\">ВПМ ОКС</pasted_content>",
    "Отчёт доски: ВПМ ОКС. " + "Задача заведена, ждёт ответа. " * 60,
    "Статус: НПМ и ВПМ, ОКС и Ground, флора и МАФ — всё по плану",
])
def test_pasted_reports_stay_silent(prompt):
    assert router.check({"prompt": prompt}) == {}


def test_two_cells_still_route():
    out = router.check({"prompt": "ВПМ: ОКС и благоустройство"})
    assert "oks-vpm" in out["hookSpecificOutput"]["additionalContext"]


def test_prompt_dispatcher_carries_the_scenario(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_")}
    env |= {"AGR_USAGE_LOG": str(tmp_path / "u.jsonl"), "CLAUDE_PROJECT_DIR": str(ROOT)}
    payload = {"session_id": "s1", "hook_event_name": "UserPromptSubmit", "prompt": "НПМ флора по СПОЗУ"}
    result = subprocess.run([sys.executable, str(PROMPT_HOOKS)], input=json.dumps(payload), capture_output=True,
                            text=True, encoding="utf-8", env=env, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "ground-npm" in context and "docs/scenarios/ground-npm.md" in context


def _dispatch_prompt(tmp_path, prompt):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("CLAUDE_CODE_") and k not in {"PYTHONUTF8", "PYTHONIOENCODING"}}
    env |= {"AGR_USAGE_LOG": str(tmp_path / "u.jsonl"), "CLAUDE_PROJECT_DIR": str(ROOT)}
    payload = {"session_id": "s1", "hook_event_name": "UserPromptSubmit", "prompt": prompt}
    result = subprocess.run([sys.executable, "-X", "utf8=0", str(PROMPT_HOOKS)],
                            input=json.dumps(payload, ensure_ascii=False).encode("utf-8"), capture_output=True,
                            env=env, cwd=ROOT, check=True)
    return json.loads(result.stdout or b"{}")


def _assert_profile_question(output):
    assert output == {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext":
                      f"Scenario unclear (matched oks). {router.PROFILE_ASK} Then use docs/scenarios/scenarios.json."}}


@pytest.mark.parametrize("attachment", [r'"C:\VPM\source models\model.fbx"', r"C:\VPM\source\model.FBX"])
def test_dispatcher_routes_long_task_with_fbx_attachment(tmp_path, attachment):
    # Put the routing words at the end: cutting the raw prompt at the limit loses the task.
    tail = "вот FBX, начни типовую секцию"
    task = ("Уточни детали перед работой. " * 50)[:1200 - len(tail) - 1]
    prompt = f"{attachment}\n{task} {tail}"
    assert len(prompt) > 1200
    _assert_profile_question(_dispatch_prompt(tmp_path, prompt))


@pytest.mark.parametrize("attachment", [
    pytest.param("G:/Мой диск/AGR-assets/VPM_x.fbx", id="spaces"),
    pytest.param("C:/a/VPM_b.fbx,", id="punctuation"),
])
def test_dispatcher_ignores_unquoted_fbx_attachment(tmp_path, attachment):
    task = "вот FBX, начни типовую секцию. " + "x" * 1150
    _assert_profile_question(_dispatch_prompt(tmp_path, f"{task} {attachment}"))


@pytest.mark.parametrize("root", ["C:/", "C:\\", "\\\\server\\share\\"])
@pytest.mark.parametrize("ext", ["fbx", "FBX"])
@pytest.mark.parametrize("suffix", ["", ".", ",", ";", ":", ")"])
def test_unquoted_fbx_attachment_variants(root, ext, suffix):
    expected = router.check({"prompt": "типовая секция ВПМ"})
    assert "`oks-vpm`" in expected["hookSpecificOutput"]["additionalContext"]
    prompt = f"типовая секция {root}Мой диск/NPM sample.{ext}{suffix} ВПМ"
    assert router.check({"prompt": prompt}) == expected


def test_repeated_fbx_attachment_and_session_reset(tmp_path):
    path = r"\\server\share\source models\NPM sample.fbx,"
    expected = router.check({"prompt": "ВПМ ОКС"})
    payload = {"session_id": "s1", "transcript_path": str(tmp_path / "s.jsonl"),
               "prompt": f"{path} ВПМ ОКС {path}"}
    assert router.check(payload) == expected
    assert router.check(payload) == {}
    assert router.check(payload | {"session_id": "s2"}) == expected


@pytest.mark.parametrize("other", [r"C:/backup/extra.fbx.bak", r"C:/backup/extra.fb", r"\\server\share\extra.fbx.zip"])
@pytest.mark.parametrize("separator", [" ", "\n"])
def test_non_fbx_path_does_not_swallow_task(other, separator):
    expected = router.check({"prompt": "ВПМ типовая секция"})
    prompt = rf"{other}{separator}ВПМ \\server\share\NPM sample.fbx типовая секция"
    assert router.check({"prompt": prompt}) == expected
