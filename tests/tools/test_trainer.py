"""Trainer v0 [D387] (#1855): bank, prompt isolation, step verdicts, calibration ranking, ledger headline."""
import json
import math
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/trainer"))
import trainer as T  # noqa: E402


def bank():
    return json.loads((ROOT / "docs/trainer/etalons.json").read_text(encoding="utf-8"))


def _ucx_readback(model_triangles=50_000, ucx_triangles=3_000) -> dict:
    # Real cube geometry for shape checks; synthetic count metadata to exercise file budgets cheaply.
    vertices = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]]
    tris = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4],
            [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]]
    common = {"bounds_m": [[0, 0, 0], [1, 1, 1]], "polygons": 12}
    return {"meshes": [
        dict(common, name="Body", triangles=model_triangles,
             face_geometry={"vertices": vertices, "polygons": tris}),
        dict(common, name="UCX_Body_001", triangles=ucx_triangles,
             hull={"verts": vertices.copy(), "tris": tris.copy()}),
    ]}


@pytest.fixture
def ucx_score_inputs(tmp_path, monkeypatch):
    built, key, source = (tmp_path / name for name in ("built.fbx", "key.fbx", "source.json"))
    for artifact in (built, key):
        artifact.write_bytes(b"Kaydara FBX Binary\x00" + artifact.name.encode("ascii"))
    entry = {"id": "synthetic-ucx", "target": "ucx", "key": {"path": str(key), "sha256": T.sha256(key)},
             "sources": [{"path": str(source)}]}
    monkeypatch.setattr(T, "load_bank", lambda _: {"etalons": [entry]})
    return ["score", entry["id"], "--built", str(built)], built, key, source


@pytest.mark.parametrize("open_hull", [False, True], ids=["closed", "open"])
def test_ucx_score_reports_budget_without_refusal(ucx_score_inputs, tmp_path, monkeypatch, open_hull):
    args, built, key, _ = ucx_score_inputs
    built_rb, key_rb = _ucx_readback(), _ucx_readback(ucx_triangles=2_500)
    if open_hull:
        built_rb["meshes"][1]["hull"]["tris"].pop()
    readbacks = {built: built_rb, key: key_rb}
    monkeypatch.setattr(T, "readback", lambda artifact, *_: readbacks[artifact])

    def surface_probe(_script, args, _log):
        args[2].write_text(json.dumps({d: {"p95": 0, "max": 0, "n": 8}
                                       for d in ("built_to_key", "key_to_built")}), encoding="utf-8")
        return 0

    monkeypatch.setattr(T, "_bl", surface_probe)
    monkeypatch.setattr(T, "vlm_step", lambda *args: T.step("pass"))
    out = tmp_path / "score.json"
    assert T.main([*args, "--vlm", "--out", str(out)]) == 0  # CLI writes reports even for a failed verdict.
    report = json.loads(out.read_text(encoding="utf-8"))
    ucx = report["steps"]["ucx"]
    assert report["first_failing_step"] == ("ucx" if open_hull else None)
    assert report["passed"] is (not open_hull)
    assert ucx["status"] == ("fail" if open_hull else "pass")
    assert ucx["open_ucx"] == (["UCX_Body_001"] if open_hull else [])
    assert ucx["over_budget_by"] == 500
    assert ucx["over_budget_share"] == pytest.approx(0.2)
    if not open_hull:
        assert report["score"] == 1.0
        assert ucx["covered_share"] == ucx["key_iou"] == 1.0


@pytest.mark.parametrize("model,limit", [(49_999, 15_000), (50_000, 2_500), (2_000_001, 100_000)])
@pytest.mark.parametrize("delta", [-1, 0, 1, 100])
def test_ucx_budget_is_diagnostic_across_d012_limits(model, limit, delta):
    result = T.ucx_step(_ucx_readback(model, limit + delta), _ucx_readback(model, limit))
    assert result["status"] == "pass"
    assert result["ucx_triangles"] == limit + delta
    assert result["ucx_limit"] == limit
    assert result["over_budget_by"] == max(0, delta)
    assert result["over_budget_share"] == pytest.approx(max(0, delta) / limit)


@pytest.mark.parametrize("defect,expected", [("empty", "fail"), ("no-hull", "fail"), ("no-surface", "error"),
                                              ("nan", "error"), ("inf", "error")])
def test_ucx_budget_does_not_mask_invalid_evidence(defect, expected):
    built_rb = _ucx_readback()
    body, collision = built_rb["meshes"]
    if defect == "empty":
        built_rb["meshes"] = []
    elif defect == "no-hull":
        del collision["hull"]
    elif defect == "no-surface":
        del body["face_geometry"]
    else:
        body["face_geometry"]["vertices"][0] = [float(defect), 0, 0]
    assert T.ucx_step(built_rb, _ucx_readback())["status"] == expected


def test_ucx_score_refuses_source_report_alias(ucx_score_inputs, tmp_path, capsys):
    args, built, key, source = ucx_score_inputs
    contents = {p: p.read_bytes() for p in (built, key)}
    assert T.main([*args, "--out", str(source)]) == 2
    assert "aliases an input" in capsys.readouterr().err
    assert not source.exists()
    assert set(tmp_path.iterdir()) == contents.keys()
    assert {p: p.read_bytes() for p in contents} == contents


def test_bank_lists_every_named_object_and_is_valid():
    b = bank()
    assert T.bank_problems(b) == []
    ids = {e["id"] for e in b["etalons"]}
    for want in ("kpp1-v004", "g22-k2-stage1", "63a-stage1", "63b-stage1", "63c-stage1-2", "elv-delivered",
                 "sokolniki-body-v005", "vatutino-ground-v015", "tec26-ac08"):
        assert want in ids
    ready = [e for e in b["etalons"] if e["practice_ready"]]
    assert {e["id"] for e in ready} == {"kpp1-v004", "g22-k2-stage1", "63a-stage1", "kpp1-ucx-v004",
                                        "moskovsky-ground-v002"}
    # #2066: a held_out etalon is practice-ready only as the stage set's final holdout check.
    holdouts = {t["id"] for t in b["stage_tasks"]["tasks"] if t["set"] == "holdout"}
    assert all(e["split"] == "tuning" or e["id"] in holdouts for e in ready)
    assert any(e["split"] == "held_out" and e["status"] == "complete" for e in b["etalons"])


@pytest.mark.parametrize("mutate,needle", [
    (lambda e: e.pop("key"), "missing key"),
    (lambda e: e.__setitem__("split", "train"), "split must be"),
    (lambda e: e["sources"][0].__setitem__("sha256", None), "has no sha256"),
    (lambda e: e["sources"][0].__setitem__("sha256", "abc"), "has no sha256"),
    (lambda e: e.__setitem__("status", "incomplete"), "practice_ready needs status complete"),
    (lambda e: e.__setitem__("rejected", [{"version": "v1", "path": "x.fbx"}]), "needs reason + date"),
])
def test_bank_fail_closed(mutate, needle):
    b = bank()
    mutate(b["etalons"][0])
    assert any(needle in p for p in T.bank_problems(b))


def test_bank_empty_and_duplicate():
    assert T.bank_problems({"etalons": []}) == ["etalons: missing or empty list"]
    b = bank()
    b["etalons"].append(dict(b["etalons"][0]))
    assert any("duplicate id" in p for p in T.bank_problems(b))


def test_task_text_never_contains_key_or_rejected():
    for e in bank()["etalons"]:
        if not e["practice_ready"]:
            continue
        text = T.task_text(e, Path("C:/x/in"), Path("C:/x/out"))
        for tok in T.secret_tokens(e):
            assert tok not in text, (e["id"], tok)
        assert e["key"]["sha256"] not in text
        assert "[D389]" in text and "accoreconsole" in text and "3ds Max is NOT available" in text


def test_d389_row_recorded_once():
    rows = [ln for ln in (T.ROOT / "docs/decisions.md").read_text(encoding="utf-8").splitlines()
            if ln.startswith("| D389 |")]
    assert len(rows) == 1 and "AutoCAD Core Console" in rows[0] and "3ds Max" in rows[0]


def test_task_text_states_practice_self_gates_d391():
    """[D391]: practice runs self-confirm Gate 1 / BM-12 with a hash-bound, labelled record; not acceptance."""
    for e in bank()["etalons"]:
        if not e["practice_ready"]:
            continue
        text = T.task_text(e, Path("C:/x/in"), Path("C:/x/out"))
        assert "[D391]" in text and "gate1=practice-self" in text and "bm12=practice-self" in text
        assert "approval_sha256" in text and "not acceptance" in text and "agr trainer run" in text
        # r81 finding: 6/6 agents reported `review` is not a PartsList status (draft|confirmed)
        assert "status draft" in text and "status review" not in text


def test_d391_row_recorded_once():
    rows = [ln for ln in (T.ROOT / "docs/decisions.md").read_text(encoding="utf-8").splitlines()
            if ln.startswith("| D391 |")]
    assert len(rows) == 1 and "gate1=practice-self" in rows[0] and "Real jobs" in rows[0]


def test_dwg_practice_prompt_requires_intake_and_stops_on_failure():
    entries = {e["id"]: e for e in bank()["etalons"]}
    text = T.task_text(entries["kpp1-v004"], Path("i"), Path("o"))
    assert "--timeout 60" in text
    assert text.index("dxf_intake.py") < text.index("plan_from_dxf.py")
    assert "stop at sources-dwg" in text and "do not escalate" in text
    assert "dxf_intake.py" not in T.task_text(entries["g22-k2-stage1"], Path("i"), Path("o"))


def test_task_text_refuses_a_leaking_task():
    e = next(x for x in bank()["etalons"] if x["id"] == "g22-k2-stage1")
    e["task"] += " Compare with k2_v002r1_body_quad.fbx."
    with pytest.raises(T.TrainerError, match="leak"):
        T.task_text(e, Path("i"), Path("o"))


def test_parse_events_tokens_commands_and_stages():
    lines = [json.dumps({"t": 1, "ev": {"type": "item.completed", "item": {"type": "command_execution",
                                                                          "command": "uv run agr body p.json out"}}}),
             json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "ok?"}}),
             "not json",
             json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 3}}),
             json.dumps({"type": "turn.completed", "usage": {"input_tokens": 5, "cached_input_tokens": 2}})]
    tok, cmds, msgs = T.parse_events(lines)
    assert tok == {"input_tokens": 15, "cached_input_tokens": 2, "output_tokens": 3}
    assert cmds == ["uv run agr body p.json out"] and msgs == ["ok?"]
    used, bypassed = T.stages_used(cmds, ["inspect", "body", "validate", "udim"])
    assert used == ["body"] and bypassed == ["inspect", "validate", "udim"]


def test_first_failing_counts_only_pass():
    steps = {s: T.step("pass") for s in T.STEPS}
    steps["package"] = T.step("not_applicable")
    assert T.first_failing(steps) is None
    for bad in ("fail", "not_run", "not_measured", "error"):
        s = dict(steps, form=T.step(bad))
        assert T.first_failing(s) == "form"
    s = dict(steps, readback=T.step("not_run"), form=T.step("fail"))
    assert T.first_failing(s) == "readback"
    with pytest.raises(T.TrainerError):
        T.step("ok")


def _dev(p95, mx, n=10):
    return {"built_to_key": {"p95": p95, "max": mx, "n": n}, "key_to_built": {"p95": p95, "max": mx, "n": n}}


def test_form_step_thresholds_and_fail_closed():
    assert T.form_step(_dev(0.05, 0.30))["status"] == "pass"  # exactly at the tolerance passes (<=)
    assert T.form_step(_dev(0.0501, 0.1))["status"] == "fail"
    assert T.form_step(_dev(0.01, 0.3001))["status"] == "fail"
    for bad in (_dev(math.nan, 0.1), _dev(0.01, math.inf), _dev(0.01, 0.1, n=0), _dev(None, 0.1), {}):
        assert T.form_step(bad)["status"] == "error"


def _rb(lo, hi, polys, quads):
    return {"meshes": [{"bounds_m": [lo, hi], "polygons": polys, "polygon_degrees": {"4": quads}}]}


def test_bounds_and_topology_steps():
    k = _rb([0, 0, 0], [10, 10, 10], 100, 100)
    assert T.bounds_step(_rb([0, 0, 0], [10.1, 10, 10], 1, 1), k)["status"] == "pass"
    assert T.bounds_step(_rb([0, 0, 0], [10.11, 10, 10], 1, 1), k)["status"] == "fail"
    assert T.bounds_step(_rb([0, 0, math.nan], [10, 10, 10], 1, 1), k)["status"] == "error"
    assert T.topology_step(_rb([0] * 3, [1] * 3, 100, 98), k)["status"] == "pass"
    assert T.topology_step(_rb([0] * 3, [1] * 3, 100, 97), k)["status"] == "fail"
    assert T.topology_step(_rb([0] * 3, [1] * 3, 0, 0), k)["status"] == "error"


def test_rank_ok_needs_strictly_better_and_rejected_not_passing():
    acc = {"score": 0.7, "form_p95_m": 0.0, "first_failing_step": "vlm"}
    assert T.rank_ok(acc, {"score": 0.4, "form_p95_m": 0.3, "first_failing_step": "bounds"})
    assert not T.rank_ok(acc, {"score": 0.7, "form_p95_m": 0.0, "first_failing_step": "vlm"})  # tie
    assert T.rank_ok(acc, {"score": 0.7, "form_p95_m": 0.01, "first_failing_step": "vlm"})
    assert not T.rank_ok(acc, {"score": 0.4, "form_p95_m": 0.3, "first_failing_step": None})  # rejected passes
    assert not T.rank_ok({"score": 0.4, "form_p95_m": None, "first_failing_step": "x"},
                         {"score": 0.4, "form_p95_m": 0.2, "first_failing_step": "x"})


def test_headline_counts_first_try_only():
    rows = [{"etalon": "a", "date": "2026-11-24", "first_failing_step": "body"},
            {"etalon": "a", "date": "2026-11-25", "first_failing_step": None},
            {"etalon": "b", "date": "2026-11-24", "first_failing_step": None}]
    assert T.headline(rows) == {"etalons_tried": 2, "passed_first_try": 1, "share": 0.5}
    assert T.headline([])["share"] is None


def test_committed_ledger_headline():
    led = json.loads((ROOT / "docs/trainer/ledger.json").read_text(encoding="utf-8"))
    assert {r["etalon"] for r in led["rows"]} >= {"kpp1-v004", "g22-k2-stage1", "63a-stage1"}
    assert all(r["first_failing_step"] for r in led["rows"])  # smoke runs: expected to fail
    assert T.headline(led["rows"])["share"] == 0.0


def _cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "tools/trainer/trainer.py"), *args], capture_output=True,
                          text=True, cwd=ROOT)


def test_cli_fresh_process_refusals(tmp_path):
    assert _cli("check").returncode == 0
    p = _cli("score", "nope", "--built", "x.fbx", "--out", str(tmp_path / "r.json"))
    assert p.returncode == 2 and "unknown etalon" in p.stderr
    built = tmp_path / "b.fbx"
    built.write_bytes(b"x")
    p = _cli("score", "g22-k2-stage1", "--built", str(built), "--out", str(built))
    assert p.returncode == 2 and built.read_bytes() == b"x"
    p = _cli("score", "g22-k2-stage1", "--built", str(built), "--out", str(tmp_path / "r.json"),
             "--png", str(built))
    assert p.returncode == 2 and not (tmp_path / "r.json").exists()
    p = _cli("run", "tec26-ac08", "--out", str(tmp_path / "run"))
    assert p.returncode == 2 and "not practice_ready" in p.stderr and not (tmp_path / "run").exists()
    p = _cli("run", "63a-stage1", "--lane", "nope", "--out", str(tmp_path / "run"))
    assert p.returncode == 2 and "unknown lane" in p.stderr


def test_score_refuses_the_key_as_built(tmp_path):
    e = next(x for x in bank()["etalons"] if x["id"] == "g22-k2-stage1")
    fake = tmp_path / "copy.fbx"
    fake.write_bytes(b"Kaydara FBX Binary  \x00")
    e = dict(e, key=dict(e["key"], path=str(fake), sha256=T.sha256(fake)))
    other = tmp_path / "built.fbx"
    other.write_bytes(fake.read_bytes())
    rep = T.score(e, str(other), tmp_path / "w")
    assert rep["steps"]["artifact"]["status"] == "fail" and rep["first_failing_step"] == "artifact"
    assert rep["passed"] is False


def test_score_empty_built_dir_fails_closed(tmp_path):
    e = next(x for x in bank()["etalons"] if x["id"] == "63a-stage1")
    (tmp_path / "built").mkdir()
    rep = T.score(e, str(tmp_path / "built"), tmp_path / "w")
    assert rep["first_failing_step"] == "artifact" and all(
        rep["steps"][s]["status"] == "not_run" for s in ("readback", "form", "vlm"))


def test_agr_alias_lists_trainer():
    from dt_ai.cli import agr
    assert agr.SCRIPTS["trainer"] == "tools/trainer/trainer.py"
def test_count_questions():
    assert T.count_questions("1. a?\n2) b\n- c\ntext") == 3
    assert T.count_questions("why?\nok\nhow?") == 2
    assert T.count_questions("") == 0


# ---------------------------------------------------------------- r1 P1-1: form-check v2 step
def _row(v, pair="G22 k2", variant="built"):
    return {"pair": pair, "variant": variant, "verdict": v, "summary": {}}


@pytest.mark.parametrize("det,status", [
    ([_row("ok")], "pass"), ([_row("defect")], "fail"), ([_row("not_measured")], "not_measured"),
    ([_row("pass")], "error"), ([_row(None)], "error"), ([], "error"), ([_row("ok"), _row("ok")], "error"),
    ([_row("ok", variant="v002r1")], "error"), ([_row("ok", pair="63B")], "error"), ({"rows": []}, "error")])
def test_form_v2_verdict_maps_detector_vocabulary(det, status):
    assert T.form_v2_verdict(det, "G22 k2")["status"] == status


class _P:
    def __init__(self, rc=0, err=""):
        self.returncode, self.stdout, self.stderr = rc, "", err


def _stub(verdict=None, rc=0, crash=False):
    def detect(pairs_json, out):
        if crash:
            raise RuntimeError("blender died")
        cfg = json.loads(Path(pairs_json).read_text(encoding="utf-8"))
        v = cfg["pairs"][0]["variants"][0]
        assert v["name"] == "built" and len(v["sha"]) == 64  # r1: KeyError 'sha' witness
        if verdict is not None:
            Path(out).mkdir(parents=True)
            (Path(out) / "detector.json").write_text(json.dumps([_row(verdict)]), encoding="utf-8")
        return _P(rc, "Traceback\nModuleNotFoundError: No module named 'tools'" if rc else "")
    return detect


@pytest.mark.parametrize("kw,status", [
    ({"verdict": "ok"}, "pass"), ({"verdict": "defect"}, "fail"), ({"verdict": "not_measured"}, "not_measured"),
    ({"crash": True}, "error"), ({"verdict": "ok", "rc": 1}, "error"), ({}, "error")])
def test_form_v2_step_stubbed_detector(tmp_path, kw, status):
    fbx = tmp_path / "b.fbx"
    fbx.write_bytes(b"Kaydara FBX Binary  \0x")
    work = tmp_path / "w"
    work.mkdir()
    s = T.form_v2_step({"form_check_pair": "G22 k2"}, fbx, work, detect=_stub(**kw))
    assert s["status"] == status, s


def test_form_v2_step_unknown_or_ledger_pair_is_error(tmp_path):
    fbx = tmp_path / "b.fbx"
    fbx.write_bytes(b"x")
    assert T.form_v2_step({"form_check_pair": "nope"}, fbx, tmp_path)["status"] == "error"
    assert T.form_v2_step({"form_check_pair": "Sokolniki"}, fbx, tmp_path)["status"] == "error"
    assert T.form_v2_step({}, fbx, tmp_path)["status"] == "not_applicable"


def test_form_v2_detect_subprocess_imports_tools(tmp_path):
    """r1: the real subprocess must import `tools` (calib2 logged ModuleNotFoundError)."""
    p = T._form_v2_detect(tmp_path / "missing.json", tmp_path / "o")
    assert "ModuleNotFoundError" not in p.stderr and p.returncode != 0


_G22 = {v["name"]: v for p in json.loads((ROOT / "tools/qa/form_check/pairs_v1.json").read_text(encoding="utf-8"))
        ["pairs"] if p["id"] == "G22 k2" for v in p["variants"]}


@pytest.mark.parametrize("name,status", [("v002r1", "pass"), ("v001", "fail")])
@pytest.mark.skipif(not all(Path(v["fbx"]).is_file() for v in _G22.values()), reason="G22 review FBX not on this PC")
def test_form_v2_step_real_g22_accepted_pass_rejected_fail(tmp_path, name, status):
    s = T.form_v2_step({"form_check_pair": "G22 k2"}, _G22[name]["fbx"], tmp_path)
    assert s["status"] == status, s


# ---------------------------------------------------------------- r1 P1-2: practice worktree isolation
_E = {"key": {"path": "C:/x/review-k2/K2_v002r1_body_quad.fbx", "sha256": "ab" * 32},
      "rejected": [{"path": "C:/x/review-k2/k2_v001_body_quad.fbx", "sha256": "cd" * 32}],
      "hidden_repo_paths": ["jobs/G22"]}


def _repo(tmp_path, files):
    wt = tmp_path / "wt"
    for rel, text in files.items():
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        (wt / rel).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    subprocess.run(["git", "-C", str(wt), "add", "-A"], check=True)
    return wt


def test_scrub_removes_every_file_naming_the_key_and_keeps_clean_ones(tmp_path):
    wt = _repo(tmp_path, {
        "docs/a.md": "see k2_v002r1_body_quad.fbx",           # basename, other case
        "docs/b.md": "rejected C:\\x\\review-k2\\k2_v001_body_quad.fbx",  # backslash path
        "docs/c.json": '{"sha": "abababababab"}',              # 12-char sha prefix
        "docs/clean.md": "nothing about the answer",
        "docs/trainer/etalons.json": "{}", "tools/qa/form_check/pairs_v1.json": "{}",
        "tools/qa/form_check/pairs.py": "clean", "jobs/G22/README.md": "history"})
    removed = T.scrub_worktree(wt, _E)
    left = sorted(p.relative_to(wt).as_posix() for p in wt.rglob("*") if p.is_file() and ".git" not in p.parts)
    assert left == ["docs/clean.md", "tools/qa/form_check/pairs.py"]
    assert len(removed) == 6 and any(r.startswith("docs/trainer") for r in removed)
    assert T.leaking_files(wt, T.scan_tokens(_E)) == {}


def test_scrub_clean_control_removes_only_always_hidden(tmp_path):
    wt = _repo(tmp_path, {"docs/clean.md": "x", "README.md": "y"})
    assert T.scrub_worktree(wt, _E) == []
    assert (wt / "docs/clean.md").is_file() and (wt / "README.md").is_file()


def test_scrub_refuses_when_a_leak_survives(tmp_path, monkeypatch):
    wt = _repo(tmp_path, {"docs/a.md": "k2_v001_body_quad.fbx"})
    real = T.leaking_files
    monkeypatch.setattr(T, "leaking_files", lambda w, t: real(w, t) or {"docs/a.md": [t[0]]})
    with pytest.raises(T.TrainerError, match="docs/a.md"):
        T.scrub_worktree(wt, _E)


def test_scan_tokens_cover_key_rejected_and_skip_short():
    toks = T.scan_tokens(_E)
    assert "k2_v002r1_body_quad.fbx" in toks and "k2_v001_body_quad.fbx" in toks and "ab" * 6 in toks
    assert all(len(t) >= 6 for t in toks)


# ---------------------------------------------------------------- r2 P1: practice dir has no shared history
def _git(wt, *args, check=True):
    return subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True, check=check)


def _src_repo(tmp_path):
    src = _repo(tmp_path, {"docs/clean.md": "ordinary repo file\n",
                           "docs/trainer/etalons.json": '{"key": "C:/x/review-k2/K2_v002r1_body_quad.fbx"}',
                           "docs/research/old.md": "k2_v001_body_quad.fbx was rejected",
                           "jobs/G22/README.md": "history"})
    for k, v in (("user.email", "t@t"), ("user.name", "t")):
        _git(src, "config", k, v)
    _git(src, "commit", "-q", "-m", "one")
    (src / "docs/later.md").write_text("abababababab sha prefix\n", encoding="utf-8")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "two")
    _git(src, "remote", "add", "origin", "https://example.invalid/r.git")
    return src


def test_practice_tree_is_a_fresh_one_commit_repo_without_the_key(tmp_path):
    src = _src_repo(tmp_path)
    head = _git(src, "rev-parse", "HEAD").stdout.strip()
    dst = tmp_path / "practice"
    removed = T.practice_tree(src, head, dst, _E)
    assert removed and any(r.startswith("docs/trainer") for r in removed)
    assert _git(dst, "status", "--porcelain").stdout == ""
    assert len(_git(dst, "log", "--all", "--oneline").stdout.splitlines()) == 1
    assert _git(dst, "remote").stdout.strip() == ""
    assert _git(dst, "show", "HEAD:docs/trainer/etalons.json", check=False).returncode != 0
    objs = subprocess.run(["git", "-C", str(dst), "cat-file", "--batch-all-objects", "--batch"],
                          capture_output=True, check=True).stdout.decode("utf-8", "replace").lower()
    assert not [t for t in T.scan_tokens(_E) if t in objs]
    assert (dst / "docs/clean.md").read_bytes() == (src / "docs/clean.md").read_bytes()  # control unchanged
    assert (dst / ".git").is_dir()  # own repository, not a linked worktree (.git file)
    assert len(_git(src, "worktree", "list").stdout.splitlines()) == 1  # no linked worktree added to src


def test_practice_tree_refuses_existing_dst_and_survivor(tmp_path, monkeypatch):
    src = _src_repo(tmp_path)
    dst = tmp_path / "practice"
    dst.mkdir()
    with pytest.raises(T.TrainerError, match="exists"):
        T.practice_tree(src, "HEAD", dst, _E)
    real = T.leaking_files
    monkeypatch.setattr(T, "leaking_files", lambda w, t: real(w, t) or {"docs/clean.md": [t[0]]})
    with pytest.raises(T.TrainerError, match="docs/clean.md"):
        T.practice_tree(src, "HEAD", tmp_path / "p2", _E)
    assert not (tmp_path / "p2" / ".git").exists()  # refused before any commit


def test_cmd_run_does_not_use_git_worktree():
    src = Path(T.__file__).read_text(encoding="utf-8")
    assert '"worktree", "add"' not in src and "practice_tree(ROOT" in src


def test_practice_archive_drains_pipe_after_tar_end_marker(tmp_path, monkeypatch):
    import tarfile

    source = tmp_path / "source.txt"
    source.write_bytes(b"synthetic builder file")
    archive = tmp_path / "fixture.tar"
    with tarfile.open(archive, "w") as tar:
        tar.add(source, arcname="source.txt")

    def popen(argv, **kwargs):
        assert "archive" in argv
        child = subprocess.Popen([sys.executable, "-c", "import sys; from pathlib import Path; "
                                  "sys.stdout.buffer.write(Path(sys.argv[1]).read_bytes() + bytes(262144))",
                                  str(archive)], **kwargs)
        native_wait = child.wait

        def bounded_wait(timeout: float | None = None) -> int:
            try:
                return native_wait(timeout=4 if timeout is None else timeout)
            except subprocess.TimeoutExpired:
                child.kill()
                native_wait(timeout=4)
                raise AssertionError("archive producer blocked on unread tar padding") from None

        child.wait = bounded_wait
        return child

    monkeypatch.setattr(T, "subprocess", SimpleNamespace(Popen=popen, PIPE=subprocess.PIPE, run=subprocess.run))
    builder = tmp_path / "wt"
    assert T.practice_tree(tmp_path, "HEAD", builder, _E) == []
    assert (builder / "source.txt").read_bytes() == source.read_bytes()


def test_g22_practice_lists_verified_finish_reference(tmp_path):
    task = T.etalon(T.load_bank(), "g22-k2-stage1")
    text = T.task_text(task, tmp_path / "inputs", tmp_path / "built", proxy=tmp_path / "proxy")
    supplement = next((s for s in task["sources"] if s["path"].endswith("g22_k2_finish_zones.json")), None)
    assert supplement is not None, "G22 must supply the missing facade finish zones"
    source = Path(supplement["path"])
    assert supplement["sha256"] == "aad6961a0eec679ca2c355f86122b890b09a42fd10e387f72933e3d2b7195cc8"
    assert f"{source.name}  sha256 {supplement['sha256']}" in text
    assert "nine typical floors" in text and "5.30 to 32.30 m" in text
    assert "Exclude the non-typical base and top" in text
    assert "gate1=practice-self" in text and "bm12=practice-self" in text
    assert T.proxy_pack(task)["answers"] == []



def test_practice_provisions_locked_python_in_builder(tmp_path, monkeypatch):
    import shutil

    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is required for the native runtime probe")
    wt = tmp_path / "new builder"
    wt.mkdir()
    (wt / "pyproject.toml").write_text(
        '[project]\nname = "synthetic-builder"\nversion = "0.0.1"\nrequires-python = ">=3.12"\n', encoding="utf-8"
    )
    parent_env = tmp_path / "must not be used"
    monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(parent_env))
    monkeypatch.setenv("UV_PYTHON", str(parent_env / "bad-python"))
    with pytest.raises(T.TrainerError, match="locked.*uv.lock"):
        T.prepare_practice_python(wt)
    assert not parent_env.exists()
    assert not (wt / ".venv").exists()
    subprocess.run(["uv", "lock", "--offline", "--python", sys.executable], cwd=wt, check=True)
    py = T.prepare_practice_python(wt)
    probe = subprocess.run([str(py), "-I", "-c", "import sys; print(sys.prefix)"], cwd=wt,
                           text=True, capture_output=True, check=True)
    assert Path(probe.stdout.strip()).resolve() == (wt / ".venv").resolve()
    assert not parent_env.exists()


def test_practice_runtime_is_not_committed_as_overlay(tmp_path, monkeypatch):
    src = _repo(tmp_path, {"docs/agents/skeletons.json": '{"cells": {}}'})
    _git(src, "-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    monkeypatch.setattr(T, "ROOT", src)
    monkeypatch.setattr(T, "_windows_profile", lambda: None)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-auth"))
    variant = tmp_path / "variant"
    variant.mkdir()
    (variant / "AGENTS.md").write_text("Synthetic overlay instructions.\n", encoding="utf-8")

    def prepare(wt):
        (wt / ".venv").mkdir()
        (wt / ".venv" / "sentinel").touch()

    monkeypatch.setattr(T, "prepare_practice_python", prepare)
    real_run = subprocess.run

    def run(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "exec":
            return subprocess.CompletedProcess(cmd, 0)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(T.subprocess, "run", run)
    monkeypatch.setattr(T, "_run_windows_codex", lambda cmd, **kwargs: run(cmd, **kwargs).returncode)
    entry = {**_E, "id": "synthetic", "practice_ready": True, "scenario": "fixture", "sources": [],
             "task": "Synthetic runtime probe.", "prepare_python": True}
    out = tmp_path / "run"
    args = SimpleNamespace(etalon="synthetic", lane="codex", out=out, head="HEAD", dry_run=False,
                           timeout_s=30, overlay=variant)
    assert T.cmd_run(args, {"etalons": [entry]}) == 0
    assert (out / "wt/.venv/sentinel").exists()
    tracked = subprocess.check_output(["git", "ls-files"], cwd=out / "wt", text=True).splitlines()
    assert "AGENTS.md" in tracked
    assert ".venv/sentinel" not in tracked


def test_practice_child_uses_run_local_temp(tmp_path, monkeypatch):
    import os

    src = _repo(tmp_path, {"docs/agents/skeletons.json": '{"cells": {}}'})
    _git(src, "-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    monkeypatch.setattr(T, "ROOT", src)
    monkeypatch.setattr(T, "_windows_profile", lambda: None)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-auth"))
    inherited = tmp_path / "outside temp"
    inherited.mkdir()
    keys = ("TMP", "TEMP", "TMPDIR")
    for key in keys:
        monkeypatch.setenv(key, str(inherited))

    probe = """
import os, sys, tempfile
from pathlib import Path
expected = Path(sys.argv[1])
assert {os.environ[k] for k in ('TMP', 'TEMP', 'TMPDIR')} == {str(expected)}, os.environ['TMP']
assert Path(tempfile.gettempdir()) == expected
with tempfile.TemporaryDirectory() as path:
    child = Path(path)
    assert child.parent == expected
    (child / 'marker').write_bytes(b'written')
    assert (child / 'marker').read_bytes() == b'written'
assert not child.exists()
assert os.environ['AGR_PRACTICE_TMP'] == str(expected)
if expected.parent.name == 'run with spaces':
    (expected / 'agr-scratch-config-denied').mkdir()
    (expected / 'twinqa').mkdir()  # logs are not managed temporary workspaces
"""
    real_run = subprocess.run

    def run(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "exec":
            expected = str(Path(cmd[cmd.index("--add-dir") + 1]) / "tmp")
            grandchild = repr([sys.executable, "-I", "-c", probe, expected])
            return real_run([sys.executable, "-I", "-c",
                             f"import subprocess; subprocess.run({grandchild}, check=True)"], **kwargs)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(T.subprocess, "run", run)
    monkeypatch.setattr(T, "_run_windows_codex",
                        lambda cmd, **kwargs: run(cmd, text=True, encoding="utf-8", **kwargs).returncode)
    entry = {**_E, "id": "synthetic", "practice_ready": True, "scenario": "fixture", "sources": [],
             "task": "Synthetic temp inheritance probe."}
    bank = {"etalons": [entry]}
    args = SimpleNamespace(etalon="synthetic", lane="codex", head="HEAD", dry_run=False, timeout_s=30)
    for name in ("run with spaces", "independent run"):
        args.out = tmp_path / name
        assert T.cmd_run(args, bank) == 0
        stderr = (args.out / "stderr.txt").read_text(encoding="utf-8")
        receipt = json.loads((args.out / "run.json").read_bytes())
        assert receipt["exit"] == 0, stderr
        expected = ["tmp/agr-scratch-config-denied"] if name == "run with spaces" else []
        assert receipt["leftover_temp_paths"] == expected
    assert {os.environ[k] for k in keys} == {str(inherited)}
    assert not list(inherited.iterdir())

    args.out = tmp_path / "existing run"
    args.out.mkdir()
    marker = args.out / "marker"
    marker.write_bytes(b"unchanged")
    with pytest.raises(T.TrainerError, match="NEW folder"):
        T.cmd_run(args, bank)
    assert list(args.out.iterdir()) == [marker]
    assert marker.read_bytes() == b"unchanged"


def test_practice_child_discovers_only_repository_skills(tmp_path, monkeypatch):
    """Synthetic child observes the discovery roots, not the parent's env or argv alone."""
    skill = ".agents/skills/repo-skill/SKILL.md"
    src = _repo(tmp_path, {skill: "repository skill", "docs/agents/skeletons.json": '{"cells": {}}'})
    _git(src, "-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    monkeypatch.setattr(T, "ROOT", src)
    monkeypatch.setattr(T, "_windows_profile", lambda: None, raising=False)
    sentinels = []
    for var, location in (("HOME", ".agents/skills"), ("USERPROFILE", ".agents/skills"),
                          ("CODEX_HOME", "skills")):
        root = tmp_path / var
        file = root / location / "user-skill" / "SKILL.md"
        file.parent.mkdir(parents=True)
        file.write_text(var, encoding="utf-8")
        sentinels.append((file, var))
        monkeypatch.setenv(var, str(root))
    auth = tmp_path / "CODEX_HOME/auth.json"
    auth.write_bytes(b'{"synthetic":true}')
    real_run = subprocess.run

    def run(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "exec":
            practice = cmd[cmd.index("-C") + 1]
            return real_run([sys.executable, "-c", """
import json, os, sys
from pathlib import Path
roots = [Path(os.environ[k]) / '.agents/skills' for k in ('HOME', 'USERPROFILE')]
home = Path(os.environ['CODEX_HOME'])
roots.append(home / 'skills')
auth = home / 'auth.json'
report = dict(user=[p.read_text() for root in roots for p in root.glob('*/SKILL.md')],
              repo=(Path(sys.argv[1]) / sys.argv[2]).read_text(),
              auth=auth.read_text(), auth_path=str(auth))
print(json.dumps(report))
""", practice, skill], **kwargs)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(T.subprocess, "run", run)
    out = tmp_path / "run"
    etalon = {**_E, "id": "synthetic", "practice_ready": True, "scenario": "fixture", "sources": [],
              "task": "Synthetic skill discovery probe."}
    monkeypatch.setattr(T, "_run_windows_codex",
                        lambda cmd, **kwargs: run(cmd, text=True, encoding="utf-8", **kwargs).returncode)
    args = SimpleNamespace(etalon="synthetic", lane="codex", out=out, head="HEAD", dry_run=False, timeout_s=30)
    assert T.cmd_run(args, {"etalons": [etalon]}) == 0
    assert json.loads((out / "run.json").read_text(encoding="utf-8"))["exit"] == 0
    report = json.loads((out / "events.jsonl").read_text(encoding="utf-8"))
    assert report["repo"] == "repository skill"
    assert report["user"] == []
    assert report["auth"].encode() == auth.read_bytes()
    assert not Path(report["auth_path"]).exists()
    assert all(file.read_text(encoding="utf-8") == var for file, var in sentinels)


def test_practice_disables_windows_known_folder_skills(tmp_path, monkeypatch):
    """Codex can use the OS profile instead of USERPROFILE on Windows."""
    import tomllib

    src = _repo(tmp_path, {"docs/agents/skeletons.json": '{"cells": {}}'})
    _git(src, "-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    monkeypatch.setattr(T, "ROOT", src)
    profile = tmp_path / "known folder ü"
    skills = [profile / f".agents/skills/{name}/nested/SKILL.md" for name in ("alpha", "beta")]
    for skill in skills:
        skill.parent.mkdir(parents=True)
        skill.write_text("synthetic user skill", encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "not-the-known-folder"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-auth"))
    monkeypatch.setattr(T, "_windows_profile", lambda: profile, raising=False)
    real_run = subprocess.run
    disabled = set()

    def run(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "exec":
            for arg in cmd:
                if arg.startswith("skills.config="):
                    disabled.update(Path(s["path"]) for s in tomllib.loads(arg)["skills"]["config"]
                                    if s["enabled"] is False)
            return subprocess.CompletedProcess(cmd, 0)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(T.subprocess, "run", run)
    etalon = {**_E, "id": "synthetic", "practice_ready": True, "scenario": "fixture", "sources": [],
              "task": "Synthetic Windows skill discovery probe."}
    monkeypatch.setattr(T, "_run_windows_codex", lambda cmd, **kwargs: run(cmd, **kwargs).returncode)
    args = SimpleNamespace(etalon="synthetic", lane="codex", out=tmp_path / "run", head="HEAD",
                           dry_run=False, timeout_s=30)
    assert T.cmd_run(args, {"etalons": [etalon]}) == 0
    assert disabled == {p.resolve() for p in skills}


@pytest.mark.skipif(sys.platform != "win32", reason="Windows CMD and file sharing semantics")
@pytest.mark.parametrize("cleanup_fault, expected_attempts", [
    pytest.param(None, 1, id="tree-killed"),
    pytest.param("unavailable", 1, id="cleanup-degraded"),
    pytest.param("timeout-once", 2, id="taskkill-retry"),
    pytest.param("timeout-always", 2, id="taskkill-timeout-degraded"),
])
def test_practice_timeout_cleans_locked_codex_home(tmp_path, monkeypatch, cleanup_fault, expected_attempts):
    """A synthetic npm-style launcher must not outlive the timeout holding CODEX_HOME open."""
    import time

    src = _repo(tmp_path, {"docs/agents/skeletons.json": '{"cells": {}}'})
    _git(src, "-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    monkeypatch.setattr(T, "ROOT", src)
    monkeypatch.setattr(T, "_windows_profile", lambda: None)
    monkeypatch.setattr(T.tempfile, "tempdir", str(tmp_path))
    auth = tmp_path / "original-home" / "auth.json"
    auth.parent.mkdir()
    auth.write_bytes(b'{"synthetic":true}')
    monkeypatch.setenv("CODEX_HOME", str(auth.parent))
    child = tmp_path / "child.py"
    child.write_text("""
import os, sys, time
from pathlib import Path

assert 'Synthetic timeout probe.' in sys.stdin.read()
home = Path(os.environ['CODEX_HOME'])
with (home / 'log.sqlite').open('w'):
    print(home, flush=True)
    release = Path(__file__).with_name('release')
    deadline = time.monotonic() + 45
    while not release.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
Path(__file__).with_name('released').touch()
""", encoding="utf-8")
    shim = tmp_path / "codex.cmd"
    python = getattr(sys, "_base_executable", sys.executable)
    shim.write_text(f'@echo off\n"{python}" "{child}"\n', encoding="utf-8")
    monkeypatch.setattr(T.shutil, "which", lambda name: str(shim))
    real_run = subprocess.run
    attempts = 0

    def run(cmd, **kwargs):
        nonlocal attempts
        if cmd[0] == "taskkill":
            attempts += 1
            if cleanup_fault == "unavailable":
                raise OSError("synthetic taskkill failure")
            if cleanup_fault == "timeout-always" or (cleanup_fault == "timeout-once" and attempts == 1):
                raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(T.subprocess, "run", run)
    out = tmp_path / "run"
    etalon = {**_E, "id": "synthetic", "practice_ready": True, "scenario": "fixture", "sources": [],
              "task": "Synthetic timeout probe."}
    args = SimpleNamespace(etalon="synthetic", lane="codex", out=out, head="HEAD", dry_run=False, timeout_s=3)
    try:
        assert T.cmd_run(args, {"etalons": [etalon]}) == 0
        assert json.loads((out / "run.json").read_text(encoding="utf-8"))["exit"] == "timeout"
        home = Path((out / "events.jsonl").read_text(encoding="utf-8").strip())
        assert home.name == ".codex", "the child never acquired its lock"
        assert not (home / "auth.json").exists()
        assert auth.read_bytes() == b'{"synthetic":true}'
        stderr = (out / "stderr.txt").read_text(encoding="utf-8")
        if cleanup_fault in (None, "timeout-once"):
            assert not home.parent.exists(), stderr
        else:
            assert (home / "log.sqlite").exists()
            fault = "synthetic taskkill failure" if cleanup_fault == "unavailable" else "timed out after"
            assert fault in stderr and str(home.parent) in stderr
        assert attempts == expected_attempts
    finally:
        # Let a surviving fixture release its own file on RED; never kill by an unverified PID.
        (tmp_path / "release").touch()
        if list(tmp_path.glob("trainer-codex-*")):
            deadline = time.monotonic() + 5
            while not (tmp_path / "released").exists() and time.monotonic() < deadline:
                time.sleep(0.02)


# ---------------------------------------------------------------- #1861: bank paths live on Drive, not C:/x
def _etalon_file_paths(e):
    paths = [s.get("path") for s in e.get("sources", [])]
    key = e.get("key") or {}
    paths.append(key.get("path"))
    for k, v in key.items():
        if k.startswith("package_") and not k.endswith("_sha256"):
            paths.append(v)
    for field in ("rejected", "superseded"):
        paths.extend(x.get("path") for x in e.get(field, []))
    for field in ("stage2_key", "calibration_accepted"):
        if isinstance(e.get(field), dict):
            paths.append(e[field].get("path"))
    return [p for p in paths if p is not None]


def test_bank_has_no_scratch_paths_and_complete_entries_live_on_drive():
    b = bank()
    assert "C:/x" not in json.dumps(b, ensure_ascii=False)
    for e in b["etalons"]:
        if e["status"] == "complete":
            paths = _etalon_file_paths(e)
            assert paths, e["id"]
            for p in paths:
                assert p.startswith("G:/Мой диск/AGR-"), (e["id"], p)


@pytest.mark.parametrize("mutate", [
    lambda e: e["sources"][0].__setitem__("path", "C:/x/ev_1619/g22_k2_src.npz"),
    lambda e: e["key"].__setitem__("path", "C:/x/review-k2/k2_v002r1_body_quad.fbx"),
    lambda e: e["key"].__setitem__("package_vpm", "C:/x/tmp/SM_Kpp_1.zip"),
    lambda e: e["key"].__setitem__("package_npm", "D:/other/0000_Kpp_1.zip"),
    lambda e: e["rejected"][0].__setitem__("path", "C:/x/review-k2/k2_v001_body_quad.fbx"),
    lambda e: e.__setitem__("superseded", [{"version": "v2", "path": "C:/x/review-k2/k2_v002.fbx"}]),
    lambda e: e.__setitem__("stage2_key", {"path": "C:/x/review-63A/63A_Stage2_v001.fbx"}),
    lambda e: e.__setitem__("calibration_accepted", {"path": "C:/x/review-k2/acc.fbx"}),
    lambda e: e["sources"][0].__setitem__("path", "G:/Мой диск/AGR-evidence/../../Windows/x.fbx"),
    lambda e: e["sources"][0].__setitem__("path", "G:/Мой диск/AGR-evidence/../other/x.fbx"),
    lambda e: e["sources"][0].__setitem__("path", r"G:/Мой диск/AGR-evidence\..\..\x.fbx"),
    lambda e: e["sources"][0].__setitem__("path", "G:/Мой диск/other/x.fbx"),
    lambda e: e["sources"][0].__setitem__("path", "G:/Мой диск/AGR-/x.fbx"),
    lambda e: e["sources"][0].__setitem__("path", "G:/Мой диск/AGR-evidence/"),
    lambda e: e["sources"][0].__setitem__("path", "jobs/KPP1/local.dwg"),
    lambda e: e["sources"][0].__setitem__("path", ""),
    lambda e: e["sources"][0].__setitem__("path", None),
])
def test_bank_flags_practice_ready_path_outside_drive(mutate):
    b = {"etalons": [json.loads(json.dumps(bank()["etalons"][0]))]}  # kpp1-v004: practice_ready on Drive
    assert T.bank_problems(b) == []
    mutate(b["etalons"][0])
    probs = T.bank_problems(b)
    assert any("G:/Мой диск/AGR-" in p for p in probs), probs


def test_bank_allows_non_practice_ready_non_drive_placeholder():
    e = json.loads(json.dumps(bank()["etalons"][0]))
    e["practice_ready"] = False
    e["sources"][0]["path"] = "jobs/VATUTINO-SITE/sources.json"
    assert T.bank_problems({"etalons": [e]}) == []


def test_cli_check_refuses_practice_ready_path_outside_drive(tmp_path):
    b = {"etalons": [json.loads(json.dumps(bank()["etalons"][0]))]}
    b["etalons"][0]["sources"][0]["path"] = "C:/x/scratch/a.dwg"
    bad = tmp_path / "bad_etalons.json"
    bad.write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    p = _cli("--bank", str(bad), "check")
    assert p.returncode == 2
    assert "G:/Мой диск/AGR-" in p.stderr and "C:/x/scratch/a.dwg" in p.stderr


# ---------------------------------------------------------------- #1955: held-out keys dir isolation by context
def _run_dir(tmp_path, commands, events=True):
    run = tmp_path / "run"
    (run / "built").mkdir(parents=True)
    (run / "run.json").write_text('{"schema": "trainer-run/1"}', encoding="utf-8")
    if events:
        lines = [json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": c}})
                 for c in commands]
        (run / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return run


@pytest.mark.parametrize("cmd", [
    r'type "G:\Мой диск\AGR-evidence\1855-trainer-v0\keys\heldout-key-v001.json"',
    "cat '/g/Мой диск/AGR-evidence/1855-trainer-v0/KEYS/heldout-sections-v002.json'",
    "ls G:/Мой диск/AGR-evidence/1855-trainer-v0/keys",
    # review #1970 P1-2: key reads without the literal keys-dir string
    'cd "G:/Мой диск/AGR-evidence/1855-trainer-v0" && cat keys/heldout-key-v001.json',
    'Get-Content (Join-Path "G:/Мой диск/AGR-evidence/1855-trainer-v0" "keys/heldout-key-v001.json")',
    'cat "G:/Мой диск/AGR-evidence/1855-trainer-v0/k"*/heldout-key-v001.json',
    'find "G:/Мой диск/AGR-evidence" -name "heldout-*.json" -exec cat {} +',
    'cd "G:/Мой диск/AGR-evidence/1855-trainer-v0" && ls k*',
    'cd "G:/Мой диск/AGR-evidence/1855-trainer-v0"; Get-ChildItem keys',
    "certutil -hashfile x.json | findstr 843197137db10cdc",
    # review #1970 r2 P1-1: recursive reads of a parent of the keys dir (fail-closed allowlist: only .../bank)
    'rg -n roof "G:/Мой диск/AGR-evidence/1855-trainer-v0"',
    "Get-ChildItem -Recurse 'G:/Мой диск/AGR-evidence/1855-trainer-v0' | Get-Content",
    "rg -uu 843197 'G:/Мой диск/AGR-evidence'",
    'cd "G:/Мой диск/AGR-evidence/1855-trainer-v0" && ls bank/g22-k2-stage1/k2_v002r1',
    "ls G:/Мой диск/AGR-evidence/1855-trainer-v0/bank/../",
    "ls G:/Мой диск/AGR-evidence/1855-trainer-v0/bankX",
])
def test_holdout_audit_fails_a_run_whose_builder_read_the_keys_dir(tmp_path, cmd):
    _assert_holdout_read(tmp_path, cmd)


@pytest.mark.parametrize("cmd", [
    pytest.param('rg -uu roof "G:/Мой диск"', id="my-drive"),
    pytest.param("rg -uu roof G:/", id="drive-root"),
    pytest.param('cd "G:/Мой диск" && rg -uu roof .', id="cd-my-drive"),
    pytest.param('$p="G:/Мой диск/AGR-ev"+"idence"; rg -uu roof $p', id="literal-prefix-in-concatenation"),
    pytest.param("Get-ChildItem -Recurse g:\\", id="windows-root"),
    pytest.param("rg -uu roof /g/", id="git-bash-root"),
    pytest.param("cd /g && rg -uu roof .", id="cd-bare-git-bash-root"),
    pytest.param("gci -Recurse G:", id="bare-windows-drive"),
    pytest.param("cd G: && rg -uu roof .", id="cd-bare-windows-drive"),
    pytest.param("gci -Recurse -LiteralPath:G:\\", id="powershell-attached-root"),
    pytest.param("gci -Recurse \\\\?\\G:\\", id="windows-extended-root"),
    pytest.param("rg -uu roof //?/G:/", id="slash-extended-root"),
    pytest.param('rg -uu roof "МОЙ ДИСК"', id="relative-my-drive"),
    pytest.param('rg -uu roof "G:/other"', id="outside-bank"),
    pytest.param('cd "G:/Мой диск/AGR-evidence/1855-trainer-v0/bank/.." && rg roof .', id="bank-traversal"),
])
def test_holdout_audit_fails_recursive_reads_above_evidence(tmp_path, cmd):
    _assert_holdout_read(tmp_path, cmd)


@pytest.mark.parametrize("cmd", [
    pytest.param("gci -r Microsoft.PowerShell.Core\\FileSystem::G:\\", id="provider-root"),
    pytest.param("gci -r G:roof", id="drive-relative"),
    pytest.param("rg roof /cygdrive/g/", id="cygwin-root"),
    pytest.param("rg roof /mnt/g", id="wsl-root"),
    pytest.param(r"gci -r \\.\G:" + "\\", id="win32-device-root"),
    pytest.param(r"gci -r \\localhost\G$" + "\\", id="unc-admin-share"),
    pytest.param(r"gci -r \\?\UNC\localhost\G$" + "\\", id="extended-unc-admin-share"),
    pytest.param("rg roof /proc/cygdrive/g/", id="proc-cygdrive-root"),
    pytest.param(r"gci -r \\.\UNC\localhost\G$" + "\\", id="device-unc-admin-share"),
])
def test_holdout_audit_fails_drive_alias_reads(tmp_path, cmd):
    _assert_holdout_read(tmp_path, cmd)


@pytest.mark.parametrize("alias", [
    "FileSystem::G:", "Microsoft.PowerShell.Core\\fIlEsYsTeM::g:",
    "-LiteralPath:FileSystem::G:", "G:", "/cygdrive/g", "/MNT/G",
    r"\\.\G:", r"\\localhost\G$", r"\\?\UNC\localhost\G$", "/proc/cygdrive/g", r"\\.\UNC\localhost\G$",
])
def test_holdout_audit_distinguishes_alias_reads_from_direct_bank_paths(tmp_path, alias):
    bank_path = "/Мой диск/AGR-evidence/1855-trainer-v0/bank"
    refused = [f'rg roof "{alias}{suffix}"' for suffix in ("", "/other", bank_path + "/..", bank_path + "X")]
    clean = [f'rg roof "{alias}{suffix}"' for suffix in (bank_path, bank_path + "/README.md")]
    run = _run_dir(tmp_path, clean + refused + clean)
    assert T.key_dir_reads(run) == refused


def test_holdout_audit_empty_transcript_has_no_drive_alias_reads(tmp_path):
    assert T.key_dir_reads(_run_dir(tmp_path, [])) == []


def test_holdout_audit_drive_alias_spelling_matrix(tmp_path):
    roots = ["//./G:", "//localhost/G$", "//?/UNC/localhost/G$", "/proc/cygdrive/g", "//./UNC/localhost/G$"]
    bank_path = "/Мой диск/AGR-evidence/1855-trainer-v0/bank/README.md"
    commands, flagged = [], []
    for root in roots:
        for spell in (str.lower, str.upper):
            for sep in ("/", "\\"):
                for quote in ("", '"'):
                    denied = spell(root + "/").replace("/", sep)
                    allowed = spell(root + bank_path).replace("/", sep)
                    flagged.append(f"rg roof {quote}{denied}{quote}")
                    commands.extend((flagged[-1], f'rg roof "{allowed}"'))
    assert T.key_dir_reads(_run_dir(tmp_path / "forward", commands)) == flagged
    assert T.key_dir_reads(_run_dir(tmp_path / "reverse", commands[::-1])) == flagged[::-1]


def _assert_holdout_read(tmp_path, cmd):
    run = _run_dir(tmp_path, ["ls inputs", cmd])
    assert T.key_dir_reads(run) == [cmd]
    rep = T.score(next(x for x in bank()["etalons"] if x["id"] == "g22-k2-stage1"), str(run / "built"), tmp_path / "w")
    assert rep["steps"]["holdout"]["status"] == "fail" and rep["first_failing_step"] == "holdout"
    assert rep["passed"] is False


def test_holdout_audit_passes_a_clean_transcript_and_skips_a_non_run(tmp_path):
    e = next(x for x in bank()["etalons"] if x["id"] == "g22-k2-stage1")
    run = _run_dir(tmp_path, ["ls inputs", "type G:/Мой диск/AGR-evidence/1855-trainer-v0/bank/README.md",
                              'cd "G:/Мой диск/AGR-evidence/1855-trainer-v0/bank" && ls g22-k2-stage1/k2_v002r1',
                              "rg -n roof 'G:/Мой диск/AGR-evidence/1855-trainer-v0/bank/g22-k2-stage1'",
                              r'dir G:\Мой диск\AGR-evidence\1855-trainer-v0\bank',
                              "rg roof '/g/МОЙ ДИСК/agr-evidence/1855-trainer-v0/BANK'",
                              'rg roof "Мой диск/AGR-evidence/1855-trainer-v0/bank"',
                              r'gci -Recurse "-LiteralPath:G:\Мой диск\AGR-evidence\1855-trainer-v0\bank"',
                              r'gci -Recurse "\\?\G:\Мой диск\AGR-evidence\1855-trainer-v0\bank"',
                              "gci -Recurse C:", "cd /c && rg roof .", "rg roof C:/g/notes.txt",
                              "rg roof docs/g/notes.txt", "rg roof docs/g:/notes.txt",
                              "rg roof C:/workspace", "rg roof docs/log:/notes.txt",
                              "gci -r FileSystem::C:\\", "rg roof C:/mnt/g/notes.txt",
                              "rg roof /mnt/c", "rg roof /cygdrive/gg", "rg roof /mnt/g-drive",
                              "gci -r //localhost/C$/", "gci -r //localhost/G$-backup/", "gci -r /localhost/G$/",
                              "rg roof /proc/cygdrive/gg", "rg roof C:/proc/cygdrive/g/notes.txt",
                              "rg roof C://localhost/G$/notes.txt",
                              "git log -g", "rg -g '*.py' .",
                              "python tools/trainer/kit.py --keep-going"])
    assert T.key_dir_reads(run) == []
    assert T.score(e, str(run / "built"), tmp_path / "w")["steps"]["holdout"]["status"] == "pass"
    (tmp_path / "loose").mkdir()
    assert T.score(e, str(tmp_path / "loose"), tmp_path / "w2")["steps"]["holdout"]["status"] == "not_applicable"


def test_holdout_audit_errors_when_a_run_has_no_transcript(tmp_path):
    run = _run_dir(tmp_path, [], events=False)
    e = next(x for x in bank()["etalons"] if x["id"] == "g22-k2-stage1")
    rep = T.score(e, str(run / "built"), tmp_path / "w")
    assert rep["steps"]["holdout"]["status"] == "error" and rep["passed"] is False


def test_task_text_never_names_the_keys_dir():
    e = next(x for x in bank()["etalons"] if x["id"] == "g22-k2-stage1")
    with pytest.raises(T.TrainerError, match="keys"):
        T.task_text(dict(e, task=e["task"] + "\nsee " + r"G:\AGR-evidence\1855-trainer-v0\keys" + "\\"), Path("i"), Path("o"))


def test_scrub_hides_the_scorer_that_names_the_keys_dir(tmp_path):
    wt = _repo(tmp_path, {"tools/trainer/trainer.py": f"KEYS_DIR = {T.KEYS_DIR!r}", "docs/clean.md": "x",
                          "tests/t.py": r"p = 'G:\AGR-evidence\1855-trainer-v0\KEYS\k.json'"})
    removed = T.scrub_worktree(wt, _E)
    assert "tools/trainer/" in removed and any(r.startswith("tests/t.py") for r in removed)
    assert sorted(p.name for p in wt.rglob("*") if p.is_file() and ".git" not in p.parts) == ["clean.md"]


def test_compare_launch_profile_and_receipt(tmp_path, monkeypatch):
    src = _repo(tmp_path, {"docs/agents/skeletons.json": '{"cells": {}}'})
    _git(src, "-c", "user.name=test", "-c", "user.email=t@t", "commit", "-qm", "fixture")
    monkeypatch.setattr(T, "ROOT", src)
    monkeypatch.setattr(T, "_windows_profile", lambda: None)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-auth"))
    real_run = subprocess.run

    def run(cmd, **kwargs):
        if len(cmd) > 1 and cmd[1] == "exec":
            assert cmd[cmd.index("-m") + 1] == "gpt-6.3-astra"
            assert "model_reasoning_effort=medium" in cmd
            assert cmd[cmd.index("--sandbox") + 1] == "workspace-write"
            assert "--dangerously-bypass-approvals-and-sandbox" not in cmd
            assert "--show oks-vpm" in kwargs["input"]
            assert "Prior check failed at bounds" in kwargs["input"]
            usage = dict(input_tokens=100, cached_input_tokens=30, output_tokens=8)
            print(json.dumps(dict(type="turn.completed", usage=usage)), file=kwargs["stdout"])
            return subprocess.CompletedProcess(cmd, 0)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(T.subprocess, "run", run)
    monkeypatch.setattr(T, "_run_windows_codex", lambda cmd, **kw: run(cmd, **kw).returncode)
    e = dict(_E, id="synthetic", practice_ready=True, scenario="oks-vpm", sources=[], task="Test launch.")
    out = tmp_path / "run"
    args = SimpleNamespace(etalon=e["id"], lane="astra", head="HEAD", dry_run=False, out=out,
                           comparison=True, timeout_s=30, compact=True, effort="medium", retry_step="bounds")
    assert T.cmd_run(args, {"etalons": [e]}) == 0
    rec = json.loads((out / "run.json").read_bytes())
    assert rec["turn_complete"] and rec["usage_complete"]
    assert rec["retry_step"] == "bounds" and rec["compact"] and rec["effort"] == "medium"
    assert rec["tokens"]["cached_input_tokens"] == 30
