"""#1359: event storm + context map generator (drift / existence) and the jobs/ duplicate guard."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "architecture"))
import duplicate_guard as guard  # noqa: E402
import mini_yaml  # noqa: E402
import route_map  # noqa: E402

YAMLS = [ROOT / route_map.EVENTS, ROOT / route_map.CONTEXTS]


def test_2089_tile_scale_cites_current_vpm_decisions():
    events = mini_yaml.load(ROOT / route_map.EVENTS)
    hotspot = next(h for h in events["hotspots"] if h["id"] == "tile-scale")
    assert hotspot["stage"] == "uv"
    assert hotspot["rules"] == ["D320", "D400"]
    assert hotspot["ru"].startswith("ВПМ:")
    assert "не универсальный лимит НПМ ОКС" in hotspot["ru"]


# ---------------------------------------------------------------- #1636: source-backed route wording, not delivery certification
@pytest.mark.parametrize("item", ["context", "npm", "sources", "readback", "sintez", "delivered"])
def test_1636_npm_route_matches_current_tools(item):
    events = mini_yaml.load(ROOT / route_map.EVENTS)
    contexts = mini_yaml.load(ROOT / route_map.CONTEXTS)
    stages = {s["id"]: s for s in events["stages"]}
    if item == "context":
        assert stages["npm"]["context"] == "npm"
        npm = next(c for c in contexts["contexts"] if c["id"] == "npm")
        assert npm["owner"] == "tools/derive/export_npm.py"
        assert {f["name"] for f in npm["functions"]} == {"main"}
    elif item == "npm":
        assert "Экспортированный НПМ-FBX с привязкой к мастеру" in stages["npm"]["event_ru"]
        assert "перед экспортом" not in stages["npm"]["event_ru"]
    elif item == "sources":
        source = events["scheme"]["source_ru"]
        assert "состав исходников фиксируется путями и SHA-256 (кроме RVT)" in source
        assert "неизвестная ревизия останавливает выпуск" not in source
        assert "#1592" in source
    elif item == "readback":
        stage = stages[item]
        assert {"agr build-manifest", "dt qa xview"} <= set(stage["commands"])
        assert "fbx_readback" in stage["event_ru"] and "manifest_findings" in stage["event_ru"]
        assert "ZIP" in stage["event_ru"] and "одного FBX" in stage["event_ru"]
    elif item == "sintez":
        assert stages[item]["evidence"] == ["tools/qa/sintez_checker.py"]
    else:
        step = next(s for s in events["scheme"]["steps"] if s["stages"] == "delivered")
        assert step["artifact_ru"] == "Пакет или сцена Max QUAD для приёмки"
        assert "D262" in stages[item]["rules"]  # unresolved relocation stays out of scope


@pytest.mark.parametrize("rule,qualname", [
    ("delivery-zip", "main"), ("blender-launch", "main"), ("blender-launch", "main.dcc"),
])
def test_1652_vatutino_history_does_not_claim_delivery_acceptance(rule, qualname):
    contexts = mini_yaml.load(ROOT / route_map.CONTEXTS)
    at = f"jobs/VATUTINO-SITE/run_delivery.py::{qualname}"
    rows = [row for context in contexts["contexts"] for row in context.get("duplicates", [])
            if row["at"] == at and row["rule"] == rule]
    assert len(rows) == 1
    row = rows[0]
    assert row["status"] == "historical"
    sheet = ROOT / "docs/deliveries/vatutino-site-2026-11-09.md"
    assert "Verdict: **not passed**" in sheet.read_text(encoding="utf-8")
    assert "verdict not passed" in row["ru"]
    assert "v009" in row["ru"] and "2026-11-09" in row["ru"]
    assert "запуск не меняем" in row["ru"]
    owners = {rel: text for rel, text in route_map.render(ROOT)[2].items()
              if rel.name.endswith("-owners.md")}
    assert len(owners) == 6
    for rel, text in owners.items():
        matching = [line for line in text.splitlines()
                    if line.startswith(f"| {rule} |") and f"run_delivery.py::{qualname}`" in line]
        assert len(matching) == 1, rel
        assert f"| historical | {row['ru']} |" in matching[0], rel


# ---------------------------------------------------------------- generator: drift, references, labels
def test_committed_files_equal_generator_output():
    _, _, files = route_map.render(ROOT)
    assert len(files) == 42  # 24 detailed views + 6 short schemes x2 + 6 owner tables (#1425)
    for rel, text in files.items():
        assert (ROOT / rel).read_bytes() == text.encode("utf-8"), f"{rel} drifted; rerun route_map.py"


def test_generator_is_deterministic_and_ids_unique():
    a = route_map.render(ROOT)[2]
    b = route_map.render(ROOT)[2]
    assert a == b
    for rel, text in a.items():
        if rel.suffix == ".excalidraw":
            ids = [e["id"] for e in json.loads(text)["elements"]]
            assert len(ids) == len(set(ids))


def test_every_named_command_d_row_path_and_function_exists():
    events, contexts, _ = route_map.render(ROOT)
    assert route_map.verify_references(ROOT, events, contexts) == []


def test_check_cli_passes_on_repo(capsys):
    assert route_map.main(["--check"]) == 0


def test_every_drawn_label_is_russian():
    for rel in ("npm-oks-route.excalidraw", "contexts.excalidraw"):
        doc = json.loads((ROOT / "docs/architecture" / rel).read_text(encoding="utf-8"))
        texts = [e["text"] for e in doc["elements"] if e["type"] == "text"]
        assert texts
        bad = [t for t in texts if not route_map.CYRILLIC.search(t)]
        assert bad == [], f"{rel}: labels without Russian text: {bad}"


def test_npm_v2_tool_choice_atlas_and_current_owners():
    """#1440: route presentation follows D293 without certifying a model."""
    events = mini_yaml.load(ROOT / route_map.EVENTS)
    actors = {a["id"]: a["ru"] for a in events["actors"]}
    assert actors["agent-dcc"] == "Агент: Blender / Max / AGR Tools"
    stages = {s["id"]: s for s in events["stages"]}
    for name in ("model", "uv", "npm", "export", "readback"):
        assert stages[name]["actor"] == "agent-dcc"
        assert "D293" in stages[name]["rules"]
    ids = list(stages)
    assert ids.index("uv") < ids.index("npm") < ids.index("export")
    assert "атласе" in stages["npm"]["event_ru"]
    assert "D312" in stages["model"]["rules"]
    assert "adapters/max/agr_tools/package_core.py" in stages["export"]["evidence"]
    assert "agr package-npm" in stages["export"]["commands"]
    hotspots = {h["id"]: h for h in events["hotspots"]}
    for name, issue in (("udim", "#1376"), ("package", "#1377"), ("dcc-runner", "#1378")):
        assert issue in hotspots[name]["ru"]
        assert "Закрыто" not in hotspots[name]["ru"]
    assert hotspots["udim"]["status"] == "closed"
    assert hotspots["package"]["status"] == "open"


def _hotspot(**fields):
    events, contexts = _loaded()
    hotspot = dict(id="status-probe", stage="uv", ru="Состояние", evidence=["docs/decisions.md"])
    hotspot.update(fields)
    events["hotspots"] = [hotspot]
    return events, contexts


@pytest.mark.parametrize(("fields", "diagnostic"), [
    ({"typo": True}, "typo"), ({"status": "Artem"}, "status"),
    ({"status": ""}, "status"), ({"status": None}, "status"),
    ({"status": []}, "status"), ({"status": float("nan")}, "status"),
    ({"status": float("inf")}, "status"), ({"owner": " "}, "owner"),
    ({"guard_rule": 0}, "guard_rule"), ({"status": "closed"}, "guard_rule"),
    ({"status": "decided"}, "decision"), ({"status": "decided", "decision": "D292"}, "decision"),
    ({"decision": "D292(5)"}, "decision"), ({"evidence": []}, "evidence"),
    ({"rules": [None]}, "rules"), ({"ru": "Закрыто вручную"}, "status"),
])
def test_1664_hotspot_schema(fields, diagnostic):
    events, contexts = _hotspot(**fields)
    with pytest.raises(route_map.SchemaError, match=diagnostic):
        route_map.check_schema(events, contexts)


def test_1664_duplicate_hotspot():
    events, contexts = _hotspot()
    events["hotspots"] *= 2
    with pytest.raises(route_map.SchemaError, match="duplicate.*status-probe"):
        route_map.check_schema(events, contexts)


@pytest.mark.parametrize(("fields", "diagnostic"), [
    ({"status": "closed", "guard_rule": "typo"}, "typo"),
    ({"status": "open", "guard_rule": "typo"}, "typo"),
    ({"status": "decided", "decision": "D999(5)"}, "D999"),
])
def test_1664_hotspot_references(fields, diagnostic):
    events, contexts = _hotspot(**fields)
    route_map.check_schema(events, contexts)
    assert any("status-probe" in p and diagnostic in p
               for p in route_map.verify_references(ROOT, events, contexts))


# ---------------------------------------------------------------- #1968: decision item existence and stage key audit
@pytest.mark.parametrize("decision,valid", [
    ("D293(1)", True), ("D292(4)", True), ("D292(5)", True),   # current accepted citations
    ("D104(1)", False),   # D104 is an unnumbered row
    ("D293(7)", False),   # nonexistent item in a real numbered row (D293 has items 1..6)
])
def test_1968_decision_item_citation(decision, valid):
    events, contexts = _hotspot(status="decided", decision=decision)
    route_map.check_schema(events, contexts)   # all are well-formed Dxxx(n)
    problems = route_map.verify_references(ROOT, events, contexts)
    if valid:
        assert problems == [], problems
    else:
        assert any("status-probe" in p and "no numbered item" in p for p in problems), problems


def test_1968_stage_unknown_key_is_rejected():
    events, contexts = _loaded()
    sid = events["stages"][0]["id"]
    events["stages"][0]["issue"] = "#123"
    with pytest.raises(route_map.SchemaError, match=f"stage '{sid}' has unknown key 'issue'"):
        route_map.check_schema(events, contexts)


def test_1968_supported_stage_keys_still_pass():
    events, contexts = _loaded()
    assert any(s.get("commands") and s.get("branches") for s in events["stages"])
    route_map.check_schema(events, contexts)   # optional commands/branches stay accepted


def test_1664_closed_hotspot_registry():
    events, contexts = _hotspot(status="closed", guard_rule="udim-tile", owner="UDIM team")
    route_map.check_schema(events, contexts)
    row_list = next(c["duplicates"] for c in [contexts["shared_kernel"], *contexts["contexts"]]
                    if any(d.get("rule") == "udim-tile" for d in c.get("duplicates", [])))
    rows = [d for d in row_list if d.get("rule") == "udim-tile"
            and d["status"] == "historical"][:2]
    assert len(rows) == 2
    # Other rules' live rows exist; only this rule and this registry snapshot count.
    for count in (0, 1, 2, 1, 0):
        for i, row in enumerate(rows):
            row["status"] = "live-bypass" if i < count else "historical"
            if i < count:
                row["step"] = "-"
            else:
                row.pop("step", None)
        problems = route_map.verify_references(ROOT, events, contexts)
        if count:
            assert any(f"{count} live-bypass" in p and "status-probe" in p for p in problems)
            with pytest.raises(route_map.SchemaError, match="live-bypass"):
                route_map.route_board(events, contexts)
        else:
            assert problems == []
            maps = {**route_map.load_context_maps(ROOT), "contexts": contexts}
            for view in (route_map.route_board(events, contexts).excalidraw(),
                         route_map.owners_markdown(events, contexts, maps)):
                view = view.replace(r"\n", " ")  # canvas wraps long captions
                assert "учтённых обходов нет" in view and "сверено" not in view
                assert "проверка предусмотрена тестом test_duplicate_status_1424" in view
                assert all(f"{top}/" in view for top in guard.GUARDED["udim-tile"])
                assert "*.py" in view


def test_1664_decided_caption():
    events, contexts = _hotspot(status="decided", decision="D292(5)")
    assert route_map.verify_references(ROOT, events, contexts) == []
    for view in (route_map.route_board(events, contexts).excalidraw(),
                 route_map.owners_markdown(events, contexts, route_map.load_context_maps(ROOT))):
        assert "D292(5)" in view
        assert "решено человеком, машиной не проверено" in view.replace(r"\n", " ")


def test_1664_route_facts():
    events, _ = _loaded()
    hs = {h["id"]: h for h in events["hotspots"]}
    assert {sid: hs[sid]["decision"] for sid in ("windows", "parapet-roof-seam", "tool-choice")} == {
        "windows": "D292(5)", "parapet-roof-seam": "D292(4)", "tool-choice": "D293(1)",
    }
    assert all(s in hs["two-atlases"]["ru"] for s in ("npm_atlas_udim используют atlas_core.layout_cells", "D330 сузило D225", "#1141 отложен"))
    assert "единственный" not in hs["package"]["ru"] and "live-bypass" in hs["package"]["ru"]
    assert "docs/architecture/contexts.yaml" in hs["package"]["evidence"]
    assert "канон — run_blender; известный обход на стадии npm" in hs["dcc-runner"]["ru"]
    bypass = hs["npm-blender-bypass"]
    assert bypass["stage"] == "npm" and bypass["status"] == "open" and "#1663" in bypass["ru"]
    assert "src/dt_ai/cli/shared_tools.py" in bypass["evidence"]
    xview = hs["xview-overlaps"]
    assert "status" not in xview and "jobs/KPP1/STATE.md" in xview["evidence"]
    assert all(s in xview["ru"] for s in ("НПМ 0/0", "R1-v003", "Max ждёт проверки", "112/116", "v002"))
    assert "85/0" not in xview["ru"]
    vpm = mini_yaml.load(ROOT / "docs/architecture/vpm-oks-route.events.yaml")
    measurement = next(h for h in vpm["hotspots"] if "85/0" in h["ru"])
    assert "R1-v003" in measurement["ru"] and "jobs/KPP1/STATE.md" in measurement["evidence"]
    stages = {s["id"]: s for s in events["stages"]}
    bench = "docs/research/bench-npm-derivation.md"
    assert bench in stages["uv"]["evidence"]
    assert stages["readback"]["evidence"] == ["tools/derive/build_manifest.py", bench]
    assert "jobs/KPP1/STATE.md" in stages["validate"]["evidence"] and bench not in stages["validate"]["evidence"]


@pytest.mark.parametrize("case", ["live-bypass", "hardlink alias", "foreign partial", "source changed"])
def test_1664_cli_refuses_without_writes(tmp_path, case, monkeypatch, capsys):
    for rel in [*route_map.route_events().values(), *route_map.context_maps().values()]:
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dest)
    src = tmp_path / route_map.EVENTS
    out = tmp_path / route_map.OUTPUTS["route"].with_suffix(".svg")
    if case == "live-bypass":
        # Exercise a real regression in this temporary map even when production ZIP callers are clean.
        ctx = tmp_path / route_map.CONTEXTS
        before_rule, rule, rest = ctx.read_text(encoding="utf-8").partition("        rule: delivery-zip")
        assert rule and "status: historical" in rest.split("      - at:", 1)[0]
        ctx.write_text(before_rule + rule + rest.replace("status: historical",
                                                        'status: live-bypass\n        step: "#1377"', 1),
                       encoding="utf-8")
        text = src.read_text(encoding="utf-8").split("\nhotspots:\n")[0]
        src.write_text(text + '\nhotspots:\n  - id: false-closure\n    stage: uv\n    ru: "Архив"\n'
                       '    status: closed\n    guard_rule: delivery-zip\n    evidence:\n'
                       '      - docs/decisions.md\n', encoding="utf-8")
    elif case == "hardlink alias":
        os.link(src, out)
    elif case == "foreign partial":
        out.with_name(out.name + ".partial").write_bytes(b"foreign")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    if case == "source changed":
        render_all = route_map.render_all
        before[src] += b"\n# concurrent source edit\n"

        def render_then_edit(root):
            rendered = render_all(root)
            src.write_bytes(before[src])
            return rendered

        monkeypatch.setattr(route_map, "render_all", render_then_edit)
        assert route_map.main(["--root", str(tmp_path)]) != 0 and case in capsys.readouterr().err
    else:
        proc = subprocess.run([sys.executable, str(ROOT / "tools/architecture/route_map.py"), "--root", str(tmp_path)],
                              capture_output=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
        assert proc.returncode != 0 and case in proc.stderr
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("needle", [
    "<original>__<job>", "оригинал не меняем", "ВСЕГДА с opacity",
    "отдельная opacity-карта формирует силуэт", "Diffuse с alpha",
    "50k / 60k / 70k", "ВПМ: сторона квада 3.8–4 м для тайла 4096",
    "тайловые UV-острова можно накладывать (stack); это не универсальный лимит НПМ ОКС [D320, D400]",
    "n-gon >4 запрещён", "почему одной строкой", "МАФ-ограды/навесы без UCX",
    "удаляем с записью причины", "UCX только ВПМ",
])
def test_npm_v2_rules_reach_rendered_view(needle):
    """Generated-view probe: no copy/opacity/topology/placement rule is dropped."""
    events, contexts = _loaded()
    board = route_map.route_board(events, contexts)
    doc = json.loads(board.excalidraw())
    text = " ".join(" ".join(e["text"].split()) for e in doc["elements"] if e["type"] == "text")
    assert needle in text


def test_route_covers_the_issue_stages_and_hotspots():
    events = mini_yaml.load(ROOT / route_map.EVENTS)
    assert [s["id"] for s in events["stages"]] == [
        "sources", "parts", "gate1", "model", "uv", "npm", "export", "readback", "validate", "sintez", "delivered"]
    assert {"agent", "agent-dcc", "artem", "checker"} == {a["id"] for a in events["actors"]}
    assert {"parapet-roof-seam", "windows", "udim", "package"} <= {h["id"] for h in events["hotspots"]}
    contexts = mini_yaml.load(ROOT / route_map.CONTEXTS)
    assert len(contexts["contexts"]) == 15  # #1644: distinct SINTEZ and PartsList owners


@pytest.mark.parametrize("command,ok", [
    ("agr inspect", True), ("agr validate", True), ("agr vpm-to-npm", True), ("agr package-vpm", True),
    ("dt derive atlas", True), ("dt qa xview", True), ("dt spec compare", True), ("dt inspect", True),
    ("agr unwrap-atlas", False), ("agr ucx", True), ("agr brick-seams", True), ("agr body", True), ("agr maf-npm-to-vpm", True), ("agr open-in-max", False), ("agr", False), ("dt derive nonsense", False),
    ("dt nonsense", False), ("python tools/x.py", False), ("dt qa xview extra", False), ("", False),
])
def test_command_exists(command, ok):
    assert route_map.command_exists(command) is ok


def _loaded():
    events, contexts = route_map.load_routes(ROOT)["route"], route_map.load_context_maps(ROOT)["contexts"]
    # Mutation probes target the body contract, independent of added owner inventory rows (#1441).
    contexts["contexts"].sort(key=lambda c: c["id"] != "body")
    return events, contexts


@pytest.mark.parametrize("mutate,needle", [
    (lambda e, c: e["stages"][0]["commands"].append("agr unwrap-atlas"), "agr unwrap-atlas"),
    (lambda e, c: e["stages"][0]["rules"].append("D999"), "D999"),
    (lambda e, c: e["stages"][0]["rules"].append("D24"), "D24 "),
    (lambda e, c: e["hotspots"][0]["evidence"].append("jobs/KPP1/nope.md"), "jobs/KPP1/nope.md"),
    (lambda e, c: c["contexts"][0]["functions"].append({"name": "no_such_fn", "contract": "х"}), "no_such_fn"),
    (lambda e, c: c["contexts"][0].update(owner="src/dt_ai/ops/nope.py"), "nope.py"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].update(at="jobs/KPP1/scripts/seal.py:1"), "does not contain"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].update(at="jobs/KPP1/scripts/seal.py:99999"), "past the end"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].update(at="jobs/KPP1/scripts/gone.py:3"), "does not exist"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].update(at="src/dt_ai/ops/operations.py:44",
                                                           match="def run_operation("), "owner itself"),
])
def test_unknown_reference_is_reported(mutate, needle):
    events, contexts = _loaded()
    mutate(events, contexts)
    problems = route_map.verify_references(ROOT, events, contexts)
    assert any(needle in p for p in problems), problems


@pytest.mark.parametrize("mutate,needle", [
    (lambda e, c: e["stages"][0].update(event_ru="Sources received"), "no Russian"),
    (lambda e, c: e["stages"][0].update(actor="robot"), "unknown actor"),
    (lambda e, c: e["stages"][0].update(context="nowhere"), "unknown context"),
    (lambda e, c: e["stages"][1].update(id="sources"), "duplicate stage"),
    (lambda e, c: e["hotspots"][0].update(stage="nowhere"), "unknown stage"),
    (lambda e, c: e["stages"][0].pop("rules"), "'rules'"),
    (lambda e, c: e["stages"][0].update(commands=[]), "'commands'"),
    (lambda e, c: c["relations"][0].update(to="nowhere"), "unknown context"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].update(at="jobs/x.py"), "path.py:line"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].update(issue="1359"), "#<number>"),
    (lambda e, c: c["contexts"][0]["duplicates"][0].pop("ru"), "'ru'"),
    (lambda e, c: c["shared_kernel"]["duplicates"][0].update(rule="nope"), "unknown rule"),
    (lambda e, c: c["shared_kernel"]["duplicates"][0].update(at="jobs/KPP1/scripts/vpm_uv.py:151"),
     "path.py::function"),
    (lambda e, c: c["contexts"][1].update(id="body"), "duplicate context"),
])
def test_schema_errors_name_the_key(mutate, needle):
    events, contexts = _loaded()
    mutate(events, contexts)
    with pytest.raises(route_map.SchemaError, match=needle.replace("(", r"\(").replace("'", "'")):
        route_map.check_schema(events, contexts)


def _tmp_arch(tmp_path):
    shutil.copytree(ROOT / "docs/architecture", tmp_path / "docs/architecture")
    shutil.copy2(ROOT / "docs/decisions.md", tmp_path / "docs/decisions.md")
    return tmp_path


def test_check_without_decisions_is_an_error_not_a_pass(tmp_path):
    root = _tmp_arch(tmp_path)
    (root / "docs/decisions.md").unlink()
    assert route_map.main(["--root", str(root), "--check"]) == 2


def test_check_detects_hand_edited_drift(tmp_path, capsys):
    root = _tmp_arch(tmp_path)
    target = root / "docs/architecture/contexts.excalidraw"
    target.write_bytes(target.read_bytes().replace("Корпус".encode(), "Кopпус".encode(), 1))
    assert route_map.main(["--root", str(root), "--check"]) == 1
    assert "drift: docs/architecture/contexts.excalidraw" in capsys.readouterr().out


def test_check_detects_missing_output(tmp_path, capsys):
    root = _tmp_arch(tmp_path)
    (root / "docs/architecture/npm-oks-route.svg").unlink()
    assert route_map.main(["--root", str(root), "--check"]) == 1
    assert "drift: docs/architecture/npm-oks-route.svg" in capsys.readouterr().out


def test_write_mode_is_idempotent_and_leaves_no_partial(tmp_path):
    root = _tmp_arch(tmp_path)
    before = {p.name: p.read_bytes() for p in (root / "docs/architecture").iterdir()}
    assert route_map.main(["--root", str(root)]) == 0
    after = {p.name: p.read_bytes() for p in (root / "docs/architecture").iterdir()}
    assert before == after


def test_output_that_is_an_input_is_refused(tmp_path, monkeypatch):
    root = _tmp_arch(tmp_path)
    alias = root / "docs/architecture/contexts.svg"
    alias.write_bytes((root / route_map.CONTEXTS).read_bytes())
    before = alias.read_bytes()
    monkeypatch.setattr(route_map, "CONTEXTS", Path("docs/architecture/contexts.svg"))
    assert route_map.main(["--root", str(root)]) == 2
    assert alias.read_bytes() == before
    assert not list((root / "docs/architecture").glob("*.partial"))


def test_malformed_yaml_exits_2_and_writes_nothing(tmp_path):
    root = _tmp_arch(tmp_path)
    (root / route_map.EVENTS).write_text("stages: [a, b]\n", encoding="utf-8")
    before = (root / "docs/architecture/npm-oks-route.excalidraw").read_bytes()
    assert route_map.main(["--root", str(root)]) == 2
    assert (root / "docs/architecture/npm-oks-route.excalidraw").read_bytes() == before


# ---------------------------------------------------------------- mini_yaml
@pytest.mark.parametrize("path", YAMLS, ids=lambda p: p.name)
def test_mini_yaml_matches_pyyaml_on_the_sources(path):
    text = path.read_text(encoding="utf-8")
    assert mini_yaml.loads(text) == yaml.safe_load(text)


@pytest.mark.parametrize("text", [
    "", "# only a comment\n", "a: [1, 2]\n", "a: {b: 1}\n", "a: yes\n", "a: null\n", "a: 1.5\n", "a: .inf\n",
    "a: x # comment\n", "a: 1\na: 2\n", "a:\tb\n", "a: &x 1\n", "a: |\n  t\n", "a:\n", "- a\nb: 1\n",
    "a: 'x'\n", "a: b: c\n", "a: \"open\n", "---\na: 1\n", "a:\n  - x\n   - y\n", "a: \n", "a: -x\n",
])
def test_mini_yaml_fails_closed(text):
    with pytest.raises(mini_yaml.MiniYamlError):
        mini_yaml.loads(text)


def test_mini_yaml_generated_documents_match_pyyaml():
    import random
    rng = random.Random(1359)
    words = ["альфа", "beta", "D271", "agr inspect", "path/to/x.py:12", "#1337", "a -> b", "Ёж"]

    def gen(depth):
        if depth == 0 or rng.random() < 0.3:
            return rng.choice(words + [rng.randint(-50, 5000)])
        if rng.random() < 0.5:
            return [gen(depth - 1) for _ in range(rng.randint(1, 3))]
        return {f"k{i}": gen(depth - 1) for i in range(rng.randint(1, 3))}

    def dump(v, ind):
        pad = " " * ind
        if isinstance(v, dict):
            out = []
            for k, x in v.items():
                out.append(f"{pad}{k}:" + ("\n" + dump(x, ind + 2) if isinstance(x, (dict, list)) else " " + sc(x)))
            return "\n".join(out)
        out = []
        for x in v:
            if isinstance(x, dict):
                body = dump(x, ind + 2).split("\n")
                body[0] = pad + "- " + body[0].lstrip()
                out.append("\n".join(body))
            elif isinstance(x, list):
                out.append(f"{pad}- " + json.dumps("nested", ensure_ascii=False))
            else:
                out.append(f"{pad}- {sc(x)}")
        return "\n".join(out)

    def sc(x):
        return str(x) if isinstance(x, int) else json.dumps(x, ensure_ascii=False)

    n = 0
    for _ in range(300):
        doc = {"root": gen(4)}
        text = dump(doc, 0) + "\n"
        assert mini_yaml.loads(text) == yaml.safe_load(text), text
        n += 1
    assert n == 300


# ---------------------------------------------------------------- duplicate guard
def test_guard_green_on_repo_with_allowlist(capsys):
    assert guard.main([]) == 0, capsys.readouterr().out


def test_allowlist_rows_carry_an_issue_and_name_only_known_rules():
    allowed = guard.allowlist(mini_yaml.load(ROOT / route_map.CONTEXTS))
    assert {k[0] for k in allowed} <= set(guard.RULES)   # #1381: seam-seal has no listed copy left; #1407: site-placement neither
    assert not any(k[0] == 'window-generator' for k in allowed)  # #1405: no grandfathered copies
    assert all(allow.issue.startswith("#") and allow.copies >= 1 for allow in allowed.values())
    jobs = [k for k in allowed if k[1].startswith("jobs/")]
    zip_paths = [k[1] for k in jobs if k[0] == "delivery-zip"]
    assert len(zip_paths) == 13
    assert not set(zip_paths) & {"jobs/TEC26-OKS/scripts/package_vpm.py", "jobs/elv-tc-vpm/scripts/package_vpm_v006.py"}
    assert len([k for k in jobs if k[0] == "udim-tile"]) == 34   # #1531 removes two live copies; #1370 retains six historical OBR22 copies
    # #1387: rows are keyed by file + function (+ hash), never by a bare line number
    assert all(qual and ":" not in path for _, path, qual, _ in allowed)


def test_kpp1_package_copies_owned_by_the_packaging_issue():
    """#1387: the KPP1 package-1278 builder and the place_package writers point at #1377 (packaging owner)."""
    allowed = guard.allowlist(mini_yaml.load(ROOT / route_map.CONTEXTS))
    kpp1 = {k: v for k, v in allowed.items()
            if k[1] in ("jobs/KPP1/package-1278/build_package.py", "jobs/KPP1/site-1255/place_package.py")}
    assert {(k[1], k[2]) for k in kpp1} == {("jobs/KPP1/package-1278/build_package.py", "repair_artifacts"),
                                            ("jobs/KPP1/site-1255/place_package.py", "<module>")}
    assert len(kpp1) == 3 and set(kpp1.values()) == {"#1377"}


UDIM_COPIES = [
    "tile = 1001 + u + 10 * v\n",
    "tile = 10 * v + u + 1001\n",
    "tile = int(1001 + np.floor(a) + 10 * np.floor(b))\n",
    "t = by[1001 + tu + v * 10]\n",
    "du = (tile - 1001) % 10\n",
    "dv = (tile - 1001) // 10\n",
    "du, dv = divmod(tile - 1001, 10)\n",
    "i = udim - 1001\nx = (i % 10, i // 10)\n",
]
# #1370: single-row and split-constant expressions still implement the owner's duty.
UDIM_1370 = [
    "tile = int(np.floor(uv[:,0].mean())) + 1001",
    "uv = uv - [tile - 1001, 0]",
    "uv = pixels/size + [tile-1001, 0]",
    "x = x - (tile - 1001)",
    "tile = 1000 + 1 + u + 10*v",
    "tile = 1 + u + v*10 + 1000",
]


@pytest.mark.parametrize("code", UDIM_1370)
def test_guard_1370_udim_copy(tmp_path, code, capsys):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/copy.py": code})) == 1
    assert "NEW COPY [udim-tile]" in capsys.readouterr().out


@pytest.mark.parametrize("code", [
    pytest.param("uv - (tile - 1001, 0.0)", id="float-origin"),
    pytest.param("int(u) + 1001", id="int-tile"),
    pytest.param("u // 1 + 1001", id="floor-div-tile"),
    pytest.param("A = 1000\nA + 1 + u + 10*v", id="named-split"),
])
def test_guard_1482_udim_copy(tmp_path, code, capsys):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/x.py": code})) == 1
    assert "NEW COPY [udim-tile] jobs/NEWJOB/x.py:" in capsys.readouterr().out


def test_guard_1482_generated_named_splits():
    from itertools import permutations
    for terms in permutations(("A", "B", "u", "10*v")):
        code = "A: int = 997\nB = 4\n" + " + ".join(terms)
        assert {f.rule for f in guard.scan_text(code, "jobs/NEWJOB/x.py")} == {"udim-tile"}, terms


@pytest.mark.parametrize("code", [
    "uv - (tile - 1001, 0.5)", "uv - (tile - 1001, False)", "uv - (tile - 1001, 1e999)",
    "uv - (tile - 1001, float('nan'))", "uv - (tile - 1001,)",
    "u // 2 + 1001", "u // True + 1001", "u / 1 + 1001",
    "int(u, 16) + 1001", "obj.int(u) + 1001", "int(*u) + 1001",
    "A = 1000\nA + 2 + u + 10*v", "A = 1000\nA = 1002\nA + 1 + u + 10*v",
    "A = 1000.0\nA + 1 + u + 10*v", "A = 1000\nA + 1 + u",
])
def test_guard_1482_non_copies(tmp_path, code):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/ok.py": code})) == 0


ARCHIVE_1370 = [
    "from zipfile import ZipFile as Z; Z('a.zip', 'w')",
    "from zipfile import ZipFile as Z; Z('a.zip', mode='x')",
    "import zipfile as z; z.ZipFile('a.zip', 'a')",
    "from zipfile import ZipFile as Z; Z('a.zip', mode=mode)",
    "Z('a.zip', 'w'); from zipfile import ZipFile as Z",
    "shutil.make_archive('pkg', 'zip', d)",
    "import shutil as s; s.make_archive('pkg', format='zip', root_dir=d)",
    "from shutil import make_archive as pack; pack('pkg', 'zip', d)",
    "from shutil import make_archive; make_archive('pkg', fmt, d)",
]


@pytest.mark.parametrize("code", ARCHIVE_1370)
def test_guard_1370_archive_copy(tmp_path, code, capsys):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/copy.py": code})) == 1
    assert "NEW COPY [delivery-zip]" in capsys.readouterr().out


@pytest.mark.parametrize("code", [
    "", "tile = 1001 + u", "x = tile - 1001", "uv = uv - [tile - 1000, 0]",
    "tile = int(np.floor(uv[:,0].mean())) + 1000", "x = 1000 + 2 + u + 10*v",
    "from zipfile import ZipFile as Z; Z('a.zip')",
    "from zipfile import ZipFile as Z; Z('a.zip', mode='r')",
    "shutil.make_archive('pkg', 'gztar', d)",
    "from shutil import make_archive as pack; pack('pkg', format='tar')",
    "from other import Z; Z('a.zip', 'w')",
])
def test_guard_1370_non_copies(tmp_path, code):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/ok.py": code})) == 0


def test_guard_1370_generated_splits():
    from itertools import permutations
    for first in range(0, 1002, 37):
        for terms in permutations([str(first), str(1001 - first), "u", "10*v"]):
            findings = guard.scan_text("tile = " + " + ".join(terms), "jobs/NEWJOB/copy.py")
            assert any(f.rule == "udim-tile" for f in findings), terms


def test_guard_1370_generated_archive_aliases():
    for alias in ("Z", "Writer", "_zip"):
        for mode in ("'w'", "'x'", "'a'", "None", "float('nan')", "float('inf')"):
            source = f"from zipfile import ZipFile as {alias}; {alias}(p, mode={mode})"
            assert [f.rule for f in guard.scan_text(source)] == ["delivery-zip"]
        for fmt in ("'zip'", "None", "float('nan')", "float('inf')"):
            source = f"from shutil import make_archive as {alias}; {alias}(p, format={fmt})"
            assert [f.rule for f in guard.scan_text(source)] == ["delivery-zip"]
    assert [f.rule for f in guard.scan_text("shutil.make_archive('pkg')")] == ["delivery-zip"]


def test_guard_1370_combines_earlier_fixes():
    source = """FIRST = 1001
WIDTH = 10
from zipfile import ZipFile as Z

def outer():
    def tile_origin(tile):
        return (tile - FIRST) % WIDTH, (tile - FIRST) // WIDTH
    tile = int(np.floor(uv[:,0].mean())) + FIRST
    local = uv - [tile - FIRST, 0]
    Z('a.zip', mode=mode)
    shutil.make_archive('pkg', 'zip', d)
"""
    findings = guard.scan_text(source, "jobs/NEWJOB/copy.py")
    assert {f.qualname for f in findings} == {"outer", "outer.tile_origin"}
    assert sum(f.rule == "udim-tile" for f in findings) == 5
    assert sum(f.rule == "delivery-zip" for f in findings) == 2
    assert guard.scan_text("\n" * 10 + source, "jobs/NEWJOB/copy.py") == [
        f._replace(line=f.line + 10) for f in findings]


def test_guard_1370_real_instances():
    expected = {
        "check_npm_vpm_scale.py": {39},
        "floor_shared_uv_blender.py": {84, 88},
        "prepare_floor_shared_uv.py": {129, 181, 183},
    }
    allowed = guard.allowlist(mini_yaml.load(ROOT / route_map.CONTEXTS))
    for name, lines in expected.items():
        rel = "jobs/OBR22-K02/scripts/" + name
        findings = guard.scan_text((ROOT / rel).read_bytes(), rel)
        assert {f.line for f in findings if f.rule == "udim-tile"} == lines
        assert guard.compare(findings, {k: v for k, v in allowed.items() if k[1] == rel}) == ([], [])
        assert {v for k, v in allowed.items() if k[1] == rel and k[0] == "udim-tile"} == {"#1370"}


def test_guard_1370_reset_and_read_only(tmp_path):
    import subprocess
    code = "\n".join((UDIM_1370[0], "uv - (tile - 1001, 0.0)", "int(u) + 1001", ARCHIVE_1370[0]))
    args = _guard_root(tmp_path, {"jobs/NEWJOB/copy.py": code})
    source = tmp_path / "jobs/NEWJOB/copy.py"
    alias = tmp_path / "jobs/NEWJOB/alias.py"
    alias.hardlink_to(source)
    partial = tmp_path / "foreign.partial"
    partial.write_bytes(b"foreign")
    for text, status in [(code, 1), (code, 1), ("", 0), (code, 1), ("def (:", 2)]:
        source.write_text(text, encoding="utf-8")
        before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
        result = subprocess.run([sys.executable, str(ROOT / "tools/architecture/duplicate_guard.py"), *args],
                                capture_output=True, text=True, timeout=60)
        assert result.returncode == status, result.stdout + result.stderr
        if status == 1:
            for rel in ("alias.py", "copy.py"):
                assert result.stdout.count(f"NEW COPY [udim-tile] jobs/NEWJOB/{rel}:") == 3
                assert result.stdout.count(f"NEW COPY [delivery-zip] jobs/NEWJOB/{rel}:") == 1
        assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before


ZIP_COPIES = [
    "import zipfile\nwith zipfile.ZipFile(p, 'w') as z: pass\n",
    "import zipfile\nwith zipfile.ZipFile(p, \"x\", zipfile.ZIP_DEFLATED) as z: pass\n",
    "from zipfile import ZipFile\nZipFile(p, mode='a')\n",
    "import zipfile\nmode = 'w'\nzipfile.ZipFile(p, mode)\n",
]
NOT_COPIES = [
    "x = 1001 + u\n", "y = 10 * v + 5\n", "z = tile - 1001\n", "w = (tile - 1000) % 10\n",
    "import zipfile\nzipfile.ZipFile(p)\n", "import zipfile\nzipfile.ZipFile(p, 'r')\n",
    "import zipfile\nzipfile.ZipFile(p, mode='r')\n", "s = '1001 + u + 10 * v'\n",
]


def _guard_root(tmp_path, files, rows=""):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    for top in ("jobs", "tools", "src"):   # #1376: udim-tile guards jobs/ + tools/ + src/; each must exist
        (tmp_path / top).mkdir(exist_ok=True)
    ctx = tmp_path / "contexts.yaml"
    ctx.write_text("contexts:\n  - id: x\n    duplicates:\n" + rows if rows else "contexts:\n  - id: x\n",
                   encoding="utf-8")
    return ["--root", str(tmp_path), "--contexts", str(ctx), "--copies-only"]


@pytest.mark.parametrize("code", UDIM_COPIES + ZIP_COPIES)
def test_guard_red_on_synthetic_job_local_copy(tmp_path, code, capsys):
    args = _guard_root(tmp_path, {"jobs/NEWJOB/scripts/copy.py": code})
    assert guard.main(args) == 1
    assert "NEW COPY" in capsys.readouterr().out


# r1 review (PR #1368): named integer constants hid the formula from the guard.
NAMED_CONST_COPIES = [
    # (b) module-level FIRST=1001 then the forward formula
    "FIRST = 1001\ndef t(u, v):\n    return FIRST + int(u) + 10 * int(v)\n",
    # (c) U=10, offset by the literal, modulo by the name
    "U = 10\ndef o(t):\n    k = t - 1001\n    return k % U\n",
    # function-level constants, annotated assignment, both names
    "def t(u, v):\n    F: int = 1001\n    W = 10\n    return F + u + W * v\n",
    "def o(t):\n    F = 1001\n    W = 10\n    return divmod(t - F, W)\n",
    "B = 1001\nW = 10\ndef o(t):\n    return (t - B) // W\n",
    # owner function names re-defined in a job, whatever the body
    "def udim_tile(u, v):\n    return lookup(u, v)\n",
    "class X:\n    def tile_origin(self, t):\n        return table[t]\n",
    "def face_tile(uvs):\n    pass\n",
    "def udim_of_cell(cu, cv):\n    pass\n",
]
NAMED_CONST_NOT_COPIES = [
    "FIRST = 1000\nx = FIRST + u + 10 * v\n",
    "U = 9\nk = t - 1001\ny = k % U\n",
    "FIRST = '1001'\nx = FIRST + u + 10 * v\n",
    "def udim_tile_report(rows):\n    pass\n",
    "udim_tile = owner.udim_tile\n",
]


def test_guard_red_on_verbatim_copy_of_the_owner(tmp_path, capsys):
    """(a) The owner module itself copied into a job must be a NEW COPY."""
    owner = (ROOT / guard.RULES["udim-tile"]).read_text(encoding="utf-8")
    args = _guard_root(tmp_path, {"jobs/NEWJOB/scripts/udimtile_core.py": owner})
    assert guard.main(args) == 1
    out = capsys.readouterr().out
    assert "NEW COPY" in out and "udim-tile" in out
    # every owned function line is found, not only one of them
    hits = guard.scan(tmp_path)
    assert len([h for h in hits if h[0] == "udim-tile"]) >= 4


@pytest.mark.parametrize("code", NAMED_CONST_COPIES)
def test_guard_red_on_named_constant_copy(tmp_path, code, capsys):
    args = _guard_root(tmp_path, {"jobs/NEWJOB/scripts/copy.py": code})
    assert guard.main(args) == 1
    assert "NEW COPY" in capsys.readouterr().out


@pytest.mark.parametrize("code", NAMED_CONST_NOT_COPIES)
def test_guard_named_constant_non_copies_pass(tmp_path, code):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/scripts/ok.py": code})) == 0


@pytest.mark.parametrize("code", NOT_COPIES)
def test_guard_ignores_non_copies(tmp_path, code):
    assert guard.main(_guard_root(tmp_path, {"jobs/NEWJOB/scripts/ok.py": code})) == 0


def test_guard_red_on_synthetic_copy_inside_the_real_repo_tree(tmp_path, capsys):
    """Copy the real jobs/ tree, add one new job-local copy: the real allowlist no longer passes."""
    def only_py(directory, names):
        return [n for n in names if not (Path(directory) / n).is_dir() and not n.endswith(".py")]

    for top in ("jobs", "adapters", "tools", "src"):
        shutil.copytree(ROOT / top, tmp_path / top, ignore=only_py)
    args = ["--root", str(tmp_path), "--contexts", str(ROOT / route_map.CONTEXTS), "--copies-only"]
    (tmp_path / "jobs/KPP1/scripts/new_udim.py").write_text("t = 1001 + u + 10 * v\n", encoding="utf-8")
    assert guard.main(args) == 1
    # One scan (R262): the only printed problem is the injected copy - no other new copy, no stale row.
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 1, lines
    assert lines[0].startswith("NEW COPY [udim-tile] jobs/KPP1/scripts/new_udim.py:1 "), lines


def _row(at, rule="udim-tile", issue="#1337", digest=None):
    row = f'      - at: "{at}"\n        rule: {rule}\n' + (f'        issue: "{issue}"\n' if issue else "")
    return row + (f'        hash: "{digest}"\n' if digest else "")


FN = "def f(u, v):\n    return 1001 + u + 10 * v\n"


def test_guard_allowlisted_copy_passes_and_stale_row_fails(tmp_path, capsys):
    row = _row("jobs/J/a.py::f")
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": FN}, row)) == 0
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": "def f():\n    return 1\n"}, row)) == 1
    assert "STALE ALLOWLIST [udim-tile] jobs/J/a.py::f" in capsys.readouterr().out


@pytest.mark.parametrize("prefix,body_prefix", [
    ("\n", ""), ("# c\n" * 40, ""), ("import os\n\n\ndef g():\n    pass\n\n\n", ""),
    ("", "    x = 1\n    y = 2\n"), ("\n" * 7, "    # moved\n" * 13),
])
def test_guard_line_shift_inside_the_same_function_stays_green(tmp_path, prefix, body_prefix, capsys):
    """#1387: lines inserted above or inside an allowlisted function move the copy; it is neither NEW nor STALE."""
    code = prefix + "def f(u, v):\n" + body_prefix + "    return 1001 + u + 10 * v\n"
    for digest in (None, guard.scan_text(FN)[0].digest):
        args = _guard_root(tmp_path, {"jobs/J/a.py": code}, _row("jobs/J/a.py::f", digest=digest))
        assert guard.main(args) == 0, capsys.readouterr().out


def test_guard_new_copy_in_another_function_is_red(tmp_path, capsys):
    code = FN + "\n\ndef g(u, v):\n    return 1001 + u + 10 * v\n"
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": code}, _row("jobs/J/a.py::f"))) == 1
    out = capsys.readouterr().out
    assert "NEW COPY [udim-tile] jobs/J/a.py:6 in g" in out and "STALE" not in out


def test_guard_copy_moved_into_another_function_is_new_and_stale(tmp_path, capsys):
    code = "def g(u, v):\n    return 1001 + u + 10 * v\n"
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": code}, _row("jobs/J/a.py::f"))) == 1
    out = capsys.readouterr().out
    assert "NEW COPY [udim-tile] jobs/J/a.py:2 in g" in out and "STALE ALLOWLIST [udim-tile] jobs/J/a.py::f" in out


def test_guard_hash_row_pins_one_copy_inside_the_function(tmp_path, capsys):
    digest = guard.scan_text(FN)[0].digest
    second = FN + "    du = (t - 1001) % 10\n"
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": second}, _row("jobs/J/a.py::f", digest=digest))) == 1
    assert "NEW COPY [udim-tile] jobs/J/a.py:3 in f" in capsys.readouterr().out      # 2nd copy, other hash
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": second}, _row("jobs/J/a.py::f"))) == 1  # no hash, count 1
    assert "covers only count 1 of 2" in capsys.readouterr().out                                    # #1396
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": second},
                                  _row("jobs/J/a.py::f") + "        count: 2\n")) == 0             # no hash, count 2
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": FN}, _row("jobs/J/a.py::f", digest="0" * 10))) == 1
    out = capsys.readouterr().out
    assert "NEW COPY [udim-tile] jobs/J/a.py:2 in f" in out and "STALE ALLOWLIST [udim-tile] jobs/J/a.py::f" in out


@pytest.mark.parametrize("code,qual", [
    ("tile = 1001 + u + 10 * v\n", "<module>"),
    ("class X:\n    def tile_origin(self, t):\n        return table[t]\n", "X.tile_origin"),
    ("def outer():\n    def inner(u, v):\n        return 1001 + u + 10 * v\n", "outer.inner"),
    ("class X:\n    K = 1001 + u + 10 * v\n", "X"),
    ("async def f(u, v):\n    return 1001 + u + 10 * v\n", "f"),
    ("def f(u, v, t=1001 + u + 10 * v):\n    pass\n", "<module>"),   # a default runs in the enclosing scope
])
def test_guard_qualname_of_each_finding(code, qual):
    assert [h.qualname for h in guard.scan_text(code)] == [qual]


@pytest.mark.parametrize("row", [
    _row("jobs/J/a.py::f", issue=""),                                    # no issue
    _row("jobs/J/a.py::f", issue="1337"),                                # not an issue ref
    _row("jobs/J/a.py::f", rule="nope", issue="#1"),                     # unknown rule
    _row("jobs/J/a.py::f") + _row("jobs/J/a.py::f"),                     # duplicated row
    _row("jobs/J/a.py::f") + _row("jobs/J/a.py::f", digest="abcdef0123"),  # fn row overlaps a hash row
    _row("jobs/J/a.py:2"),                                               # #1387: a bare line is not a key
    _row("jobs/J/a.py"),                                                 # no function
    _row("jobs/J/a.py::"),                                               # empty function
    _row("jobs/J/a.py::f", digest="nothex!"),                            # malformed hash
    _row("jobs/J/a.py::f", digest="abcdef012"),                          # 9 hex: one short
    _row("jobs/J/a.py::f", digest="abcdef01234"),                        # 11 hex: one long
    _row("jobs/J/a.py::f", digest="ABCDEF0123"),                         # upper case
    _row("jobs/J/a.py::f g"),                                            # not a qualname
])
def test_guard_bad_allowlist_is_an_error(tmp_path, row, capsys):
    assert guard.main(_guard_root(tmp_path, {"jobs/J/a.py": FN}, row)) == 2
    assert "jobs/J/a.py" in capsys.readouterr().err


def test_guard_unparsable_job_file_is_an_error_naming_it(tmp_path, capsys):
    assert guard.main(_guard_root(tmp_path, {"jobs/J/broken.py": "def (:\n"})) == 2
    assert "jobs/J/broken.py" in capsys.readouterr().err


def test_guard_missing_jobs_or_empty_contexts_is_an_error(tmp_path):
    ctx = tmp_path / "contexts.yaml"
    ctx.write_text("contexts:\n  - id: x\n", encoding="utf-8")
    assert guard.main(["--root", str(tmp_path), "--contexts", str(ctx)]) == 2       # no jobs/
    (tmp_path / "jobs").mkdir()
    ctx.write_text("", encoding="utf-8")
    assert guard.main(["--root", str(tmp_path), "--contexts", str(ctx)]) == 2       # empty YAML


def test_guard_fresh_process_cli():
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "tools/architecture/duplicate_guard.py")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
