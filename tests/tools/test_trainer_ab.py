"""Trainer A/B probe of harness edits [D415] (#1924): variant check, overlay, contrast report, CLI refusals.

Pattern: n/a | new-case: tests of the trainer A/B contrast of two harness variants on one etalon.
"""
import hashlib
import itertools
import json
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/trainer"))
import trainer as T  # noqa: E402
import trainer_ab as AB  # noqa: E402

E = {"id": "g22-k2-stage1", "scenario": "oks-vpm", "key": {"path": "C:/x/review-k2/K2_v002r1_body_quad.fbx",
                                                           "sha256": "ab" * 32},
     "rejected": [], "hidden_repo_paths": ["jobs/G22"]}


def _w(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _variants(tmp_path, old=None, new=None):
    o, n = tmp_path / "old", tmp_path / "new"
    o.mkdir()
    n.mkdir()
    for rel, text in (old or {}).items():
        _w(o / rel, text)
    for rel, text in (new or {}).items():
        _w(n / rel, text)
    return o, n


# ---------------------------------------------------------------- variants: fail closed
def test_check_variants_lists_the_edit_and_scope(tmp_path):
    o, n = _variants(tmp_path, {}, {"docs/agents/SKELETONS.md": "edited\n"})
    v = AB.check_variants(o, n, tmp_path / "out", "INVARIANT", E)
    assert v["edits"] == ["docs/agents/SKELETONS.md"] and v["scope"] == "INVARIANT"
    assert v["old_files"] == {} and list(v["new_files"]) == ["docs/agents/SKELETONS.md"]
    assert v["scope_warnings"] == []


@pytest.mark.parametrize("old,new,needle", [
    ({}, {}, "identical"),                                            # empty input: nothing to probe
    ({"a.md": "x"}, {"a.md": "x"}, "identical"),                     # same bytes in both arms
    ({}, {"docs/trainer/etalons.json": "{}"}, "hidden"),             # would re-add the hidden bank
    ({}, {"jobs/G22/README.md": "x"}, "hidden"),                     # etalon hidden_repo_paths
    ({}, {".git/config": "x"}, ".git"),                              # repository internals
])
def test_check_variants_refuses(tmp_path, old, new, needle):
    o, n = _variants(tmp_path, old, new)
    with pytest.raises(AB.AbError, match=needle):
        AB.check_variants(o, n, tmp_path / "out", "INVARIANT", E)


def test_check_variants_refuses_unknown_scope_alias_and_bad_out(tmp_path):
    o, n = _variants(tmp_path, {}, {"a.md": "x"})
    with pytest.raises(AB.AbError, match="BOTH"):
        AB.check_variants(o, n, tmp_path / "out", "BOTH", E)
    with pytest.raises(AB.AbError, match="same folder"):
        AB.check_variants(o, tmp_path / "old" / ".", tmp_path / "out", "INVARIANT", E)
    with pytest.raises(AB.AbError, match="not a folder"):
        AB.check_variants(o, tmp_path / "missing", tmp_path / "out", "INVARIANT", E)
    (tmp_path / "exists").mkdir()
    with pytest.raises(AB.AbError, match="exists"):
        AB.check_variants(o, n, tmp_path / "exists", "INVARIANT", E)
    with pytest.raises(AB.AbError, match="inside"):
        AB.check_variants(o, n, n / "out", "INVARIANT", E)
    with pytest.raises(AB.AbError, match="inside"):
        AB.check_variants(tmp_path / "old", n, tmp_path, "INVARIANT", E)


def test_scope_warning_when_paths_disagree_with_the_tag(tmp_path):
    o, n = _variants(tmp_path, {}, {"docs/scenarios/oks-vpm.md": "x", "AGENTS.md": "y"})
    inv = AB.check_variants(o, n, tmp_path / "o1", "INVARIANT", E)["scope_warnings"]
    dom = AB.check_variants(o, n, tmp_path / "o2", "DOMAIN", E)["scope_warnings"]
    assert inv == ["docs/scenarios/oks-vpm.md"] and dom == ["AGENTS.md"]


# ---------------------------------------------------------------- overlay into the practice tree
def _src(tmp_path):
    src = tmp_path / "src"
    _w(src / "docs/agents/SKELETONS.md", "original\n")
    _w(src / "tools/x.py", "a = 1\n")
    subprocess.run(["git", "init", "-q", str(src)], check=True)
    for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c"]):
        subprocess.run(["git", "-C", str(src), *args], check=True)
    return src


def test_overlay_is_committed_and_not_counted_as_agent_code(tmp_path):
    src = _src(tmp_path)
    wt = tmp_path / "wt"
    T.practice_tree(src, "HEAD", wt, E)
    _, n = _variants(tmp_path, {}, {"docs/agents/SKELETONS.md": "edited\n", "tools/x.py": "a = 2\nb = 3\n"})
    files = T.apply_overlay(wt, n, E)
    assert sorted(files) == ["docs/agents/SKELETONS.md", "tools/x.py"]
    assert (wt / "docs/agents/SKELETONS.md").read_text(encoding="utf-8") == "edited\n"
    log = subprocess.run(["git", "-C", str(wt), "log", "--oneline"], capture_output=True, text=True).stdout
    assert len(log.splitlines()) == 2
    assert subprocess.run(["git", "-C", str(wt), "status", "--porcelain"], capture_output=True,
                          text=True).stdout == ""
    assert T.new_code_lines(wt) == (0, [])


def test_overlay_naming_the_key_is_refused(tmp_path):
    src = _src(tmp_path)
    wt = tmp_path / "wt"
    T.practice_tree(src, "HEAD", wt, E)
    _, n = _variants(tmp_path, {}, {"docs/hint.md": "use K2_v002r1_body_quad.fbx\n"})
    with pytest.raises(T.TrainerError, match="docs/hint.md"):
        T.apply_overlay(wt, n, E)


def test_empty_overlay_is_a_noop_baseline(tmp_path):
    src = _src(tmp_path)
    wt = tmp_path / "wt"
    T.practice_tree(src, "HEAD", wt, E)
    o, _ = _variants(tmp_path)
    assert T.apply_overlay(wt, o, E) == {}
    log = subprocess.run(["git", "-C", str(wt), "log", "--oneline"], capture_output=True, text=True).stdout
    assert len(log.splitlines()) == 1


def test_overlay_refuses_bytes_changed_after_inventory(tmp_path, monkeypatch):
    src = _src(tmp_path)
    wt = tmp_path / "wt"
    T.practice_tree(src, "HEAD", wt, E)
    _, n = _variants(tmp_path, {}, {"tools/x.py": "measured\n"})

    def change_after_inventory(e):
        (n / "tools/x.py").write_bytes(b"different\n")
        return []

    monkeypatch.setattr(T, "scan_tokens", change_after_inventory)
    with pytest.raises(T.TrainerError, match="changed after inventory"):
        T.apply_overlay(wt, n, E)


# ---------------------------------------------------------------- arm records and the contrast report
def _ev(cmd, code):
    return json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": cmd,
                                                         "exit_code": code, "status": "completed"}})


def _arm(tmp_path, name, cmds, used, bypassed, built=None, exit_=0, tokens=100, head="abc", overlay=None):
    d = tmp_path / name
    (d / "built").mkdir(parents=True)
    for fn, text in (built or {}).items():
        _w(d / "built" / fn, text)
    lines = [_ev(c, rc) for c, rc in cmds]
    lines.append(json.dumps({"type": "turn.completed", "usage": {"input_tokens": tokens, "output_tokens": 5}}))
    _w(d / "events.jsonl", "\n".join(lines) + "\n")
    _w(d / "run.json", json.dumps({"schema": "trainer-run/1", "etalon": E["id"], "lane": "codex",
                                   "model": "m", "origin_main": head, "exit": exit_, "stages_used": used,
                                   "stages_bypassed": bypassed, "tokens": {"input_tokens": tokens},
                                   "questions": 0, "harness_variant": {"files": overlay} if overlay is not None else None}))
    return d


def _score(**st):
    steps = {s: {"status": "not_run"} for s in T.STEPS}
    for k, v in st.items():
        steps[k] = {"status": v}
    return {"schema": "trainer-score/1", "steps": steps, "first_failing_step": T.first_failing(steps),
            "score": sum(v["status"] == "pass" for v in steps.values())}


def test_arm_record_first_command_wrong_turns_and_deliverable(tmp_path):
    d = _arm(tmp_path, "a", [('"C:\\\\WINDOWS\\\\powershell.exe" -Command \'Get-Content -Raw AGENTS.md | x\'', 0),
                             ("python bad.py", 1), ("agr inspect x", "0"), ("rg y", 2)],
             ["inspect"], ["body"], built={"m.fbx": "fbx", "QUESTIONS.md": "q"})
    r = AB.arm_record(d, _score(artifact="fail"))
    assert r["first_command_tokens"] == ["Get-Content", "-Raw", "AGENTS.md", "|"]
    assert r["wrong_turns"] == 2 and r["commands"] == 4 and r["tokens_in"] == 100
    assert sorted(r["deliverable"]) == ["QUESTIONS.md", "m.fbx"]


def test_arm_record_fail_closed(tmp_path):
    with pytest.raises(AB.AbError, match="run.json"):
        AB.arm_record(tmp_path / "none", _score())
    d = _arm(tmp_path, "a", [], [], [])
    _w(d / "run.json", "{not json")
    with pytest.raises(AB.AbError, match="run.json"):
        AB.arm_record(d, _score())


def _pair(tmp_path, old_score, new_score, old_used=("inspect",), new_used=("inspect",), new_exit=0,
          old_built=None, new_built=None, scen=("inspect", "body")):
    o = _arm(tmp_path, "o", [("agr inspect", 0), ("x", 1)], list(old_used),
             [s for s in scen if s not in old_used], built=old_built)
    n = _arm(tmp_path, "n", [("agr inspect", 0)], list(new_used), [s for s in scen if s not in new_used],
             built=new_built, exit_=new_exit, tokens=60)
    var = {"scope": "INVARIANT", "edits": ["AGENTS.md"], "old_files": {}, "new_files": {"AGENTS.md": "h"},
           "scope_warnings": []}
    return AB.contrast(AB.arm_record(o, old_score), AB.arm_record(n, new_score), var)


def test_contrast_fixed_unchanged_regressed(tmp_path):
    rep = _pair(tmp_path / "1", _score(artifact="fail"), _score(artifact="pass", readback="pass"))
    assert rep["verdict"] == "fixed" and rep["steps"]["artifact"]["verdict"] == "fixed"
    assert rep["wrong_turns"] == {"old": 1, "new": 0, "delta": -1}
    assert rep["tokens_in"] == {"old": 100, "new": 60, "delta": -40}
    rep = _pair(tmp_path / "2", _score(artifact="fail"), _score(artifact="fail"))
    assert rep["verdict"] == "unchanged"
    rep = _pair(tmp_path / "3", _score(artifact="pass"), _score(artifact="fail"))
    assert rep["verdict"] == "regressed" and rep["steps"]["artifact"]["verdict"] == "regressed"


def test_contrast_skeleton_stage_verdicts(tmp_path):
    rep = _pair(tmp_path / "1", _score(), _score(), old_used=("inspect",), new_used=("inspect", "body"))
    assert rep["stages"]["body"] == {"old": "bypassed", "new": "used", "verdict": "fixed"}
    assert rep["verdict"] == "fixed"
    rep = _pair(tmp_path / "2", _score(), _score(), old_used=("inspect", "body"), new_used=("inspect",))
    assert rep["verdict"] == "regressed"


def test_mixed_fix_and_regression_is_regressed(tmp_path):
    rep = _pair(tmp_path, _score(artifact="pass"), _score(artifact="fail"), old_used=("inspect",),
                new_used=("inspect", "body"))
    assert rep["verdict"] == "regressed"


def test_deliverable_diff(tmp_path):
    rep = _pair(tmp_path, _score(), _score(), old_built={"a.fbx": "1", "b.md": "x", "gone.txt": "g"},
                new_built={"a.fbx": "2", "b.md": "x", "new.json": "{}"})
    assert rep["deliverable"] == {"added": ["new.json"], "removed": ["gone.txt"], "changed": ["a.fbx"],
                                  "same": ["b.md"]}


@pytest.mark.parametrize("new_exit", ["timeout", 1])
def test_incomplete_arm_is_inconclusive_never_unchanged(tmp_path, new_exit):
    rep = _pair(tmp_path, _score(artifact="fail"), _score(artifact="fail"), new_exit=new_exit)
    assert rep["verdict"] == "inconclusive" and "new" in rep["inconclusive_reason"]


def test_score_error_arm_is_inconclusive(tmp_path):
    rep = _pair(tmp_path, _score(artifact="fail"), {"error": "several FBX"})
    assert rep["verdict"] == "inconclusive" and "several FBX" in rep["inconclusive_reason"]


def test_step_verdict_brute_force_over_all_status_pairs():
    """Invariant: fixed iff non-pass -> pass, regressed iff pass -> non-pass; never fixed/regressed otherwise."""
    n = 0
    for o, nw in itertools.product(sorted(T.STATUSES), repeat=2):
        v = AB.step_verdict(o, nw)
        want = "fixed" if o != "pass" and nw == "pass" else "regressed" if o == "pass" and nw != "pass" \
            else "unchanged"
        assert v == want, (o, nw)
        n += 1
    assert n == len(T.STATUSES) ** 2
    with pytest.raises(AB.AbError, match="bogus"):
        AB.step_verdict("bogus", "pass")


def test_markdown_report_names_verdict_and_every_step(tmp_path):
    rep = _pair(tmp_path, _score(artifact="fail"), _score(artifact="pass"))
    md = AB.render_md(rep)
    assert "Verdict: **fixed**" in md and all(f"| {s} |" in md for s in T.STEPS)


# ---------------------------------------------------------------- cmd_ab orchestration (stubbed run / score)
@pytest.mark.parametrize("drift", [None, "old", "new"])
def test_cmd_ab_runs_both_arms_on_one_head_and_writes_one_report(tmp_path, drift):
    o, n = _variants(tmp_path, {}, {"AGENTS.md": "edited\n"})
    src = _src(tmp_path)
    out = tmp_path / "ab"
    calls = []

    def run_fn(a, bank):
        calls.append((a.etalon, a.lane, a.head, Path(a.overlay).name, Path(a.out).name))
        name = Path(a.out).name
        if name == drift:
            (Path(a.overlay) / "AGENTS.md").write_bytes(b"different\n")
        wt = tmp_path / f"practice-{name}"
        T.practice_tree(src, "HEAD", wt, E)
        _arm(Path(a.out).parent, name, [("agr inspect", 0)], ["inspect"], ["body"], head=a.head,
             overlay=T.apply_overlay(wt, a.overlay, E))
        return 0

    def score_fn(e, built, work):
        return _score(artifact="fail")

    a = Namespace(etalon="g22-k2-stage1", lane="codex", old=str(o), new=str(n), out=str(out), scope="INVARIANT",
                  timeout_s=10, dry_run=False)
    bank = {"etalons": [dict(E, practice_ready=True)]}
    assert AB.cmd_ab(a, bank, run_fn=run_fn, score_fn=score_fn, head_fn=lambda: "deadbeef") == 0
    assert calls == [("g22-k2-stage1", "codex", "deadbeef", "old", "old"),
                     ("g22-k2-stage1", "codex", "deadbeef", "new", "new")]
    rep = json.loads((out / "ab.json").read_text(encoding="utf-8"))
    assert rep["schema"] == "trainer-ab/1" and rep["origin_main"] == "deadbeef"
    if drift:
        assert rep["verdict"] == "inconclusive" and drift in rep["inconclusive_reason"]
        assert "new_sha256" not in rep["edit"]
    else:
        assert rep["verdict"] == "unchanged"
        assert rep["edit"]["new_sha256"] == {"AGENTS.md": hashlib.sha256((n / "AGENTS.md").read_bytes()).hexdigest()}
    assert (out / "ab.md").is_file() and (out / "old" / "score.json").is_file()


def test_cmd_ab_refusal_writes_nothing(tmp_path):
    o, n = _variants(tmp_path, {"a.md": "x"}, {"a.md": "x"})
    a = Namespace(etalon="g22-k2-stage1", lane="codex", old=str(o), new=str(n), out=str(tmp_path / "ab"),
                  scope="INVARIANT", timeout_s=10, dry_run=False)
    with pytest.raises(AB.AbError):
        AB.cmd_ab(a, {"etalons": [dict(E, practice_ready=True)]}, run_fn=None, score_fn=None, head_fn=None)
    assert not (tmp_path / "ab").exists()


def test_variant_naming_the_key_is_refused_before_any_run(tmp_path):
    o, n = _variants(tmp_path, {}, {"docs/hint.md": "see k2_v002r1_body_quad.fbx"})
    with pytest.raises(AB.AbError, match="names the key"):
        AB.check_variants(o, n, tmp_path / "out", "INVARIANT", E)


def test_cmd_ab_arm_failure_is_inconclusive_exit_1(tmp_path):
    o, n = _variants(tmp_path, {}, {"AGENTS.md": "edited\n"})

    def run_fn(a, bank):
        if Path(a.out).name == "new":
            raise T.TrainerError("source missing: X.dwg")
        _arm(Path(a.out).parent, Path(a.out).name, [], [], [], head=a.head)

    a = Namespace(etalon="g22-k2-stage1", lane="codex", old=str(o), new=str(n), out=str(tmp_path / "ab"),
                  scope="INVARIANT", timeout_s=10, dry_run=False)
    rc = AB.cmd_ab(a, {"etalons": [dict(E, practice_ready=True)]}, run_fn=run_fn,
                   score_fn=lambda e, b, w: _score(), head_fn=lambda: "h")
    rep = json.loads((tmp_path / "ab" / "ab.json").read_text(encoding="utf-8"))
    assert rc == 1 and rep["verdict"] == "inconclusive" and "X.dwg" in rep["inconclusive_reason"]


def test_cmd_ab_head_drift_is_inconclusive(tmp_path):
    o, n = _variants(tmp_path, {}, {"AGENTS.md": "edited\n"})

    def run_fn(a, bank):
        _arm(Path(a.out).parent, Path(a.out).name, [], [], [], head="other" if a.out.endswith("new") else a.head,
             overlay=AB.variant_files(a.overlay))

    a = Namespace(etalon="g22-k2-stage1", lane="codex", old=str(o), new=str(n), out=str(tmp_path / "ab"),
                  scope="INVARIANT", timeout_s=10, dry_run=False)
    AB.cmd_ab(a, {"etalons": [dict(E, practice_ready=True)]}, run_fn=run_fn, score_fn=lambda e, b, w: _score(),
              head_fn=lambda: "h")
    rep = json.loads((tmp_path / "ab" / "ab.json").read_text(encoding="utf-8"))
    assert rep["verdict"] == "inconclusive" and "other" in rep["inconclusive_reason"]


def test_cli_ab_fresh_process_refusal(tmp_path):
    o, n = _variants(tmp_path, {}, {})
    p = subprocess.run([sys.executable, str(ROOT / "tools/trainer/trainer.py"), "ab", "g22-k2-stage1",
                        "--ab", str(o), str(n), "--scope", "INVARIANT", "--out", str(tmp_path / "ab")],
                       capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 2 and "identical" in p.stderr and not (tmp_path / "ab").exists()


def test_d415_row_recorded_once():
    rows = [ln for ln in (ROOT / "docs/decisions.md").read_text(encoding="utf-8").splitlines()
            if ln.startswith("| D415 |")]
    assert len(rows) == 1 and "A/B" in rows[0] and "LESSONS" in rows[0]


def test_collision_step_precedes_visual_and_package_checks(tmp_path):
    report = _pair(tmp_path / "steps", _score(ucx="fail"), _score(ucx="pass"))
    order = list(report["steps"])
    assert order.index("form_v2") < order.index("ucx") < order.index("vlm") < order.index("package")
    assert report["steps"]["ucx"]["verdict"] == "fixed"


def test_compare_dry_run_needs_no_private_sources(tmp_path, capsys):
    out = tmp_path / "dry"
    cli = ["compare", "63a-stage1", "--out", str(out), "--dry-run"]
    assert T.main(cli) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["arms"]["base"]["model"] == "gpt-6.1-terra"
    assert plan["arms"]["candidate"]["model"] == "gpt-6.3-astra"
    assert plan["ready"] is False or plan["missing"] == []
    assert not out.exists()
    assert T.main(cli + ["--candidate", "astra:low:compact"]) == 2
    assert T.main(cli + ["--repairs", "5"]) == 2
    cli[1] = "moskovsky-ground-v002"
    assert T.main(cli) == 2


def test_compact_preserves_gates_and_bounds_context():
    for e in T.load_bank()["etalons"]:
        if not e["practice_ready"]:
            continue
        plain = T.task_text(e, Path("in"), Path("out"))
        compact = T.task_text(e, Path("in"), Path("out"), compact=True)
        assert len(compact) < len(plain)
        assert e["task"].strip() in compact
        assert all(s["sha256"] in compact for s in e["sources"])
        assert "gate1=practice-self" in compact and "bm12=practice-self" in compact
        assert all(t not in compact for t in T.secret_tokens(e))


def test_cache_prices_and_incomplete_usage(tmp_path):
    for tok, expected in [({"input_tokens": 1000, "cached_input_tokens": 200, "output_tokens": 50}, 0.00848),
                          ({"input_tokens": 10, "cached_input_tokens": 11, "output_tokens": 1}, None),
                          ({}, None)]:
        (tmp_path / "run.json").write_text(json.dumps({"tokens": tok}))
        assert T.stage_metrics(tmp_path, usd_per_mtok=(8, .4, 40))["cost_usd"] == expected


def _dev_bank(tmp_path):
    reference = tmp_path / "reference.fbx"
    reference.write_bytes(b"synthetic reference")
    task = dict(E, practice_ready=True, split="tuning", sources=[], task="Build the sample.",
                key={"path": str(reference), "sha256": T.sha256(reference)})
    return {"etalons": [task], "stage_tasks": {"tasks": [
        dict(id=E["id"], set="dev", metrics=["holdout", "artifact", "bounds"])]}}


@pytest.mark.parametrize("stop", ["fail", "error", "leak", "timeout", "no_usage"])
def test_compare_runs_fresh_attempts_and_accounts_for_failures(tmp_path, monkeypatch, stop):
    bank = _dev_bank(tmp_path)
    monkeypatch.setattr(T, "load_bank", lambda path: bank)
    monkeypatch.setattr(T, "origin_main_head", lambda: "fixed")
    calls = []
    out = tmp_path / "comparison"

    def run(a, bank):
        calls.append((a.lane, a.retry_step))
        assert a.head == "fixed" and a.comparison
        (a.out / "built").mkdir(parents=True, exist_ok=False)
        record = dict(model=T.LANES[a.lane]["model"], origin_main=a.head, effort=a.effort, turn_complete=True, retry_step=a.retry_step,
                      etalon=a.etalon, compact=a.compact, lane=a.lane,
                      exit="timeout" if stop == "timeout" else 0, usage_complete=stop != "no_usage",
                      tokens=dict(input_tokens=1000, cached_input_tokens=200, output_tokens=50), wall_s=2)
        _w(a.out / "run.json", json.dumps(record))
        _w(a.out / "events.jsonl", json.dumps({"type": "turn.completed", "usage": record["tokens"]}))
        return 0

    def score(entry, built, work, vlm, builder):
        assert builder == T.LANES[calls[-1][0]]["model"]
        return _score(holdout="fail" if stop == "leak" else "pass", artifact="pass",
                      bounds="error" if stop == "error" else "fail" if len(calls) == 1 else "pass")

    monkeypatch.setattr(T, "cmd_run", run)
    monkeypatch.setattr(T, "score", score)
    rc = T.main(["compare", E["id"], "--out", str(out), "--repairs", "1", "--repeats", "2",
                 "--base-rates", "8", ".4", "40"])
    report = json.loads((out / "comparison.json").read_bytes())
    if stop in ("fail", "no_usage"):
        assert rc == 0 and report["status"] == "complete"
        assert calls == [("codex", None), ("codex", "bounds"), ("astra", None), ("astra", None), ("codex", None)]
        base = report["summary"]["base"]
        assert base["attempts"] == 3 and base["first_pass"] == 1 and base["stage_pass"] == 2
        assert base["builder_seconds"] == 6
        if stop == "no_usage":
            assert base["usd_per_stage_pass"] is None
        else:
            assert base["usd_per_stage_pass"] == pytest.approx(.00848 * 3 / 2)
    else:
        assert rc == 1 and len(calls) == 1 and report["status"] == "inconclusive"


@pytest.mark.parametrize("broken", [
    [], ["truncated"], ['{"ev": null}'], ['{"type":"turn.failed"}'],
    ['{"type":"turn.completed","usage":{"input_tokens":"unknown"}}'],
    ['{"type":"turn.completed","usage":{"input_tokens":7,"output_tokens":4,"cached_input_tokens":9}}'],
])
def test_missing_turn_telemetry_is_not_free(broken):
    assert not T.usage_complete(broken)
    T.parse_events(broken)


def test_compare_incomplete_inputs_never_calls_agent(tmp_path, monkeypatch):
    bank = _dev_bank(tmp_path)
    monkeypatch.setattr(T, "load_bank", lambda path: bank)
    (tmp_path / "reference.fbx").write_bytes(b"changed")
    out = tmp_path / "bad"
    assert T.main(["compare", E["id"], "--out", str(out)]) == 2
    assert not out.exists()


def test_partial_last_turn_is_not_a_completed_build():
    usage = dict(input_tokens=3, output_tokens=1, cached_input_tokens=0)
    events = [json.dumps(dict(type="turn.completed", usage=usage)), '{"type":"turn.started"}']
    assert not T.usage_complete(events)


@pytest.mark.parametrize("fault", ["started", "copy", "unmeasured", "receipt"])
def test_invalid_evidence_stops_before_another_attempt(tmp_path, monkeypatch, fault):
    bank = _dev_bank(tmp_path)
    monkeypatch.setattr(T, "load_bank", lambda path: bank)
    monkeypatch.setattr(T, "origin_main_head", lambda: "fixed")
    out = tmp_path / "trial"
    calls = []

    def run(a, bank):
        calls.append(a.lane)
        (a.out / "built").mkdir(parents=True)
        record = dict(model=T.LANES[a.lane]["model"], origin_main=a.head, effort=a.effort,
                      turn_complete=True, etalon=a.etalon, compact=a.compact, lane=a.lane,
                      exit=0, usage_complete=False, retry_step="artifact" if fault == "receipt" else None)
        _w(a.out / "run.json", json.dumps(record))
        events = [dict(type="turn.completed")]
        if fault == "started":
            events.insert(0, dict(type="item.started", item=dict(type="command_execution",
                             command="cat 1855-trainer-v0/keys/heldout-x")))
        _w(a.out / "events.jsonl", "\n".join(map(json.dumps, events)))
        if fault == "copy":
            (a.out / "built" / "output.fbx").write_bytes((tmp_path / "reference.fbx").read_bytes())
        return 0

    def score(*args, **kwargs):
        assert fault == "unmeasured", "do not run the judge with invalid evidence"
        return _score(holdout="pass", artifact="pass", bounds="fail", vlm="not_measured")

    monkeypatch.setattr(T, "cmd_run", run)
    if fault != "copy":
        monkeypatch.setattr(T, "score", score)
    assert T.main(["compare", E["id"], "--out", str(out), "--vlm", "--repairs", "1"]) == 1
    assert calls == ["codex"]
    assert json.loads((out / "comparison.json").read_bytes())["status"] == "inconclusive"
