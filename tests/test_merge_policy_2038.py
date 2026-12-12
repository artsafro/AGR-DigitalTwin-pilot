"""#2038: team merge policy file + read-only observe classifier (tools/merge_policy.py).

new-case: tests/test_merge_policy_2038.py - tests of the merge-policy classifier.
"""
import hashlib
import json
import subprocess
from pathlib import Path, PureWindowsPath

import pytest

from tools import merge_policy as mp
from tools.trainer.trainer_ab import contrast  # pyright: ignore[reportMissingImports]

ROOT = Path(__file__).resolve().parents[1]
HEAD = "5b7a5a7fd00dfeedd00dfeedd00dfeedd00dfeed"


def review(verdict="CLEAN", head=None, extra="", reviewer: str | None = "dt-reviewer"):
    head = head or HEAD
    who = f"\nReviewer: {reviewer} (card t_x)." if reviewer else ""
    return {"body": f"## Review r1 — PR #1 (card t_x) — **{verdict}**\n\nHead `{head[:8]}`, base `187a0be3`. "
                    f"P1/P2/P3 = {'0' if verdict == 'CLEAN' else '1'}/0/0.{who}{extra}\n"}


TRACE = "## Agent trace\n- Written by: Hermes / Claude (dt-worker, t_x)\n"
TRAINER_LABEL = "Trainer A/B"
BUG_LABEL = "Regression test only (bug fix)"
NODE_ID = "tests/test_merge_policy_2038.py::test_clean_small_pr_would_merge_auto"
BUG_FIX = f"{BUG_LABEL}: {NODE_ID}\n"


def pr(**kw):
    base = {"number": 1, "title": "fix: something", "body": TRACE + BUG_FIX,
            "baseRefName": "main", "headRefName": "fix/issue-1-x", "headRefOid": HEAD, "isDraft": False,
            "mergeable": "MERGEABLE", "additions": 10, "deletions": 2, "files": [{"path": "tools/x.py"}],
            "comments": [review()], "closingIssuesReferences": []}
    base.update(kw)
    return base


def run(p, **kw):
    kw.setdefault("stop_present", False)
    kw.setdefault("hygiene_issues", set())
    kw.setdefault("card_text", "")
    return mp.classify(p, policy=mp.load_policy(), **kw)


def failed(res):
    return {f["id"] for f in res["failed_preconditions"]}


def test_clean_small_pr_would_merge_auto():
    r = run(pr())
    assert r["bucket"] == "auto" and r["rule"] == "small_pr"
    assert failed(r) == set() and r["would_merge"] is True
    assert r["mode"] == "observe"


def test_stacked_pr_refused_with_base_named():
    r = run(pr(baseRefName="feat/issue-9-parent"))
    assert "base_is_main" in failed(r) and r["would_merge"] is False
    msg = next(f["reason"] for f in r["failed_preconditions"] if f["id"] == "base_is_main")
    assert "feat/issue-9-parent" in msg


def test_red_main_refused_but_waived_for_red_main_fix():
    r = run(pr(), stop_present=True)
    assert "main_green" in failed(r) and r["would_merge"] is False
    fix = run(pr(headRefName="fix/red-main-1a7c71ef"), stop_present=True)
    assert fix["rule"] == "red_main_fix" and fix["bucket"] == "auto"
    assert "main_green" not in failed(fix)


def test_author_equals_reviewer_refused():
    r = run(pr(comments=[review(reviewer="dt-worker")]))
    assert "reviewer_not_author" in failed(r) and r["would_merge"] is False
    ok = run(pr(comments=[review(reviewer="dt-reviewer")]))
    assert "reviewer_not_author" not in failed(ok)


def test_review_on_old_head_or_not_clean_refused():
    assert "review_clean_on_head" in failed(run(pr(comments=[review(head="0ad76097aaaa")])))
    assert "review_clean_on_head" in failed(run(pr(comments=[review(verdict="CHANGES NEEDED")])))
    assert "review_clean_on_head" in failed(run(pr(comments=[])))


def test_model_output_path_goes_to_artem():
    r = run(pr(files=[{"path": "jobs/kpp1/output/kpp1_npm_v004.fbx"}]))
    assert r["bucket"] == "artem" and r["rule"] == "delivered_model"
    assert any("jobs/kpp1/output/kpp1_npm_v004.fbx" in e for x in r["reasons"] for e in x["evidence"])


def test_model_text_classifier_quotes_evidence_and_ignores_negation():
    r = run(pr(body="This PR changes the delivered model of KPP1 (new UV)."))
    assert r["rule"] == "delivered_model"
    assert any("changes the delivered model" in e.lower() for x in r["reasons"] for e in x["evidence"])
    neg = run(pr(body="Scorer only. No accepted file changed; it never changes the delivered model.\n" + BUG_FIX))
    assert neg["rule"] == "small_pr"
    quoted = run(pr(body='Adds classifiers "changes a delivered model" / "changes how agents work".\n' + BUG_FIX))
    assert quoted["rule"] == "small_pr"


def test_hygiene_batch_goes_auto():
    p = pr(files=[{"path": "docs/ARCHIVE.md"}, {"path": ".agents/skills/x/SKILL.md"}], additions=300,
           body="Closes #2017", title="Normalize agent skill triggers (#2017)")
    r = run(p, hygiene_issues={2017})
    assert r["bucket"] == "auto" and r["rule"] == "hygiene_queue"


def test_hygiene_batch_touching_model_output_stays_artem():
    p = pr(files=[{"path": "library/maf/bench.json"}], body="Closes #2017")
    assert run(p, hygiene_issues={2017})["bucket"] == "artem"


def test_protected_path_goes_never():
    r = run(pr(files=[{"path": "data/sources/kpp1/plan.dwg"}, {"path": "docs/research/x.md"}]))
    assert r["bucket"] == "never" and r["rule"] == "protected_path"
    assert r["would_merge"] is False
    assert run(pr(files=[{"path": "standards/npm.yaml"}]))["bucket"] == "never"


def test_agent_working_order_goes_artem():
    r = run(pr(files=[{"path": "docs/agents/WORKFLOW.md"}]))
    assert r["bucket"] == "artem" and r["rule"] == "agent_working_order"
    r = run(pr(files=[{"path": ".claude/hooks/guard.py"}]))
    assert r["bucket"] == "artem" and r["rule"] == "agent_hooks"


def test_user_decision_on_card_goes_artem():
    r = run(pr(), card_text="blocked kind=needs_input: Artem must choose A or B")
    assert r["bucket"] == "artem" and r["rule"] == "user_decision_on_card"


def test_research_docs_auto_and_large_code_artem():
    assert run(pr(files=[{"path": "docs/research/a.md"}], additions=900))["rule"] == "research_decision_docs"
    big = run(pr(additions=500))
    assert big["bucket"] == "artem" and big["rule"] == "production_code"


# ---- review r1 (PR #2041) P1-2..P1-5: each was fail-open (auto / would_merge True) ----

@pytest.mark.parametrize("path", [
    "src/dt_ai/geometry/foo.py", "src/dt_ai/materials/foo.py", "jobs/KPP1/hooks/stage2_build.py",
    "jobs/KPP1/build_facade.py", "jobs/KPP1/task-a/hooks/stage3.py", "tools/export/fbx_export.py",
    "jobs/KPP1/textures/wall.png", "jobs/KPP1/passport.json"])
def test_r1_p1_2_model_building_code_goes_artem(path):
    r = run(pr(files=[{"path": path}], additions=50, deletions=10))
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", "delivered_model", False)


@pytest.mark.parametrize("comments", [
    [{"body": "## Review r1: not clean, P1 later\nhead deadbeef1\nReviewer: dt-reviewer\nP1/P2/P3 = 0/0/0"}],
    [{"body": "## Review r1 — PR #1 at deadbeef1: changes needed, P1/P2/P3 = 1/0/0\nReviewer: dt-reviewer"},
     {"body": "## Review fixes: clean up done on head deadbeef1\nWritten by dt-worker"}],
    [{"body": "## Review r1 — PR #1 — CLEAN at deadbeef1\nReviewer: dt-reviewer"}],  # no P1/P2/P3 count
])
def test_r1_p1_3_review_must_be_a_clean_verdict(comments):
    r = run(pr(headRefOid="deadbeef1" + "0" * 31, comments=comments))
    assert "review_clean_on_head" in failed(r) and r["would_merge"] is False


def test_r1_p1_3_real_verdict_shapes_are_read():
    for first in ("## Review r1 (dt-reviewer, card t_7772b586): CLEAN at 5bff6c3a",
                  "## Review r2 — PR #2007 @ 5bff6c3a: **CLEAN**",
                  "## Review r1 — PR #2010 @ `5bff6c3a` — **CLEAN** (P1/P2/P3 = 0/1/2)"):
        r = run(pr(headRefOid="5bff6c3a" + "0" * 32, comments=[{"body": first + "\nP1/P2/P3 = 0/1/2\nReviewer: dt-reviewer"}]))
        assert failed(r) == set(), (first, r["failed_preconditions"])


def test_r1_p1_4_unknown_author_or_reviewer_fails_closed():
    r = run(pr(body="No trace here."))
    assert "reviewer_not_author" in failed(r) and r["would_merge"] is False
    r = run(pr(comments=[review(reviewer=None)]))
    assert "reviewer_not_author" in failed(r) and r["would_merge"] is False


def test_r1_p1_5_hygiene_queue_with_large_production_code_goes_artem():
    p = pr(files=[{"path": "src/dt_ai/cli/agr.py"}], additions=900, body="Closes #2017\n" + BUG_FIX)
    r = run(p, hygiene_issues={2017})
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", "production_code", False)


# ---- review r2 (PR #2041) P1-A / P1-B: each was fail-open (auto / would_merge True) ----

@pytest.mark.parametrize("path", [".claude/hooks/pretool.py", "tools/hooks/pre_tool.py", "tools/git-hooks/pre-commit"])
def test_r2_p1_a_hygiene_queue_touching_agent_hooks_goes_artem(path):
    r = run(pr(files=[{"path": path}], additions=50, body="Closes #2017"), hygiene_issues={2017})
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", "agent_hooks", False)


@pytest.mark.parametrize("path,rule", [
    ("tools/review/maf_colour_apply_max.py", "delivered_model"), ("tools/review/max_job.py", "delivered_model"),
    ("tools/review/publish.py", "delivered_model"), ("src/dt_ai/publish/bundle.py", "delivered_model"),
    ("tools/merge_policy.py", "agent_hooks"), ("docs/agents/MERGE_POLICY.yaml", "agent_hooks"),
    ("tests/test_merge_policy_2038.py", "agent_hooks")])
def test_r2_p1_b_small_publish_and_policy_code_goes_artem(path, rule):
    r = run(pr(files=[{"path": path}], additions=8, deletions=2))
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", rule, False)


def test_r2_p3_review_head_compared_on_full_shorter_length():
    # same 7-char prefix, different sha -> not the current head
    r = run(pr(headRefOid="abcdef1" + "1" * 33, comments=[review(head="abcdef12222")]))
    assert "review_clean_on_head" in failed(r)
    ok = run(pr(headRefOid="abcdef1" + "1" * 33, comments=[review(head="abcdef1111")]))
    assert "review_clean_on_head" not in failed(ok)


def test_gh_wrapper_is_read_only():
    for bad in (("pr", "merge", "1"), ("api", "-X", "DELETE", "x"), ("pr", "edit", "1"), ("pr", "review", "1")):
        with pytest.raises(PermissionError):
            mp.gh_json(*bad)
    src = (ROOT / "tools" / "merge_policy.py").read_text(encoding="utf-8")
    assert '"merge",' not in src and "'merge'," not in src


@pytest.mark.parametrize(
    "cards, card_output, expected",
    [
        pytest.param(None, None, (False, "artem", False), id="list-unavailable"),
        pytest.param({"fix/issue-1-x": {"id": "t_x"}}, None, (False, "artem", False), id="show-unavailable"),
        pytest.param({}, None, (True, "auto", True), id="no-matching-card"),
        pytest.param({"fix/issue-1-x": {"id": "t_x"}}, "Card: ready", (True, "auto", True), id="clean-card"),
        pytest.param({"fix/issue-1-x": {"id": "t_x"}}, "Card: needs_input", (True, "artem", False), id="user-decision"),
    ],
)
def test_observe_small_pr_checks_card_before_auto(tmp_path, monkeypatch, cards, card_output, expected):
    def show(*args, **kwargs):
        if card_output is None:
            raise OSError("Kanban card unavailable")
        return mp.subprocess.CompletedProcess(args[0], 0, stdout=card_output)

    monkeypatch.setattr(mp.subprocess, "run", show)
    log = tmp_path / "decisions.jsonl"
    mp.observe([pr()], log_path=log, policy=mp.load_policy(), stop_present=False,
               hygiene_issues=set(), cards=cards)
    row = json.loads(log.read_text(encoding="utf-8"))
    assert (row["card_checked"], row["bucket"], row["would_merge"]) == expected
    if not expected[0]:
        assert row["failed_preconditions"] == [{"id": "card_checked", "reason": "card not checked"}]


def test_classify_no_card_small_pr_goes_to_artem(monkeypatch, capsys):
    monkeypatch.setattr(mp, "gh_json", lambda *args: pr())
    monkeypatch.setattr(mp, "stop_present", lambda policy: False)
    monkeypatch.setattr(mp, "hygiene_issues", lambda policy: set())

    assert mp.main(["classify", "--pr", "1", "--no-card", "--json"]) == 0
    row = json.loads(capsys.readouterr().out)
    assert (row["card_checked"], row["bucket"], row["would_merge"]) == (False, "artem", False)
    assert row["failed_preconditions"] == [{"id": "card_checked", "reason": "card not checked"}]


def test_backtest_separates_card_unknown_from_lane_comparisons(tmp_path, monkeypatch, capsys):
    prs = [pr(number=n) for n in (1, 2, 3)]
    prs += [pr(number=n, headRefName=f"fix/red-main-{n}") for n in (4, 5, 6)]
    # Both historical lanes (and missing records), with and without the card gate.
    (tmp_path / "manual_merge_redfix_batch.json").write_text('{"merged": [2, 4]}', encoding="utf-8")
    (tmp_path / "manual_merge_human_batch.json").write_text('{"merged": [1, 5]}', encoding="utf-8")
    monkeypatch.setattr(mp, "KANBAN_KPI", tmp_path)
    monkeypatch.setattr(mp, "gh_json", lambda *args: prs)

    assert mp.main(["backtest", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert (report["agreement_pct"], report["known"]) == (50, 2)
    assert report["card_unknown"] == 3
    assert [
        (r["pr"], r["rule"], r["actual"], r["card_unknown"], r["agree"]) for r in report["rows"]
    ] == [
        (1, "small_pr", "artem", True, None),
        (2, "small_pr", "auto", True, None),
        (3, "small_pr", "unknown", True, None),
        (4, "red_main_fix", "auto", False, True),
        (5, "red_main_fix", "artem", False, False),
        (6, "red_main_fix", "unknown", False, None),
    ]

    assert mp.main(["backtest"]) == 0
    output = capsys.readouterr().out
    assert "agreement: 50% of 2 comparable PRs" in output
    assert "card-unknown: 3 PR(s) excluded from agreement" in output
    assert sum(line.endswith("| card-unknown |") for line in output.splitlines()) == 3


def test_backtest_reports_no_agreement_without_comparable_rows(tmp_path, monkeypatch, capsys):
    (tmp_path / "manual_merge_human_batch.json").write_text('{"merged": [1]}', encoding="utf-8")
    monkeypatch.setattr(mp, "KANBAN_KPI", tmp_path)
    monkeypatch.setattr(mp, "gh_json", lambda *args: [pr()])

    assert mp.main(["backtest"]) == 0
    assert "agreement: n/a (no comparable PRs)" in capsys.readouterr().out


def test_observe_appends_jsonl_outside_repo(tmp_path):
    log = tmp_path / "obs" / "decisions.jsonl"
    rows = mp.observe([pr(), pr(number=2, baseRefName="feat/x")], log_path=log, policy=mp.load_policy(),
                      stop_present=False, hygiene_issues=set(), cards={})
    assert len(rows) == 2
    lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [x["pr"] for x in lines] == [1, 2] and lines[1]["would_merge"] is False
    assert all(x["mode"] == "observe" and "ts" in x for x in lines)
    mp.observe([pr()], log_path=log, policy=mp.load_policy(), stop_present=False, hygiene_issues=set(), cards={})
    assert len(log.read_text(encoding="utf-8").splitlines()) == 3


def test_observe_refuses_log_inside_repo():
    with pytest.raises(ValueError):
        mp.observe([pr()], log_path=ROOT / "decisions.jsonl", policy=mp.load_policy(), stop_present=False,
                   hygiene_issues=set(), cards={})


def test_policy_file_cites_consents_and_buckets():
    pol = mp.load_policy()
    for c in pol["consents"].values():
        assert c["date"] and c["quote"] and c["quote_kind"]
    assert pol["consents"]["small_prs"]["date"] == "2026-11-14"
    assert pol["consents"]["hygiene_queue"]["date"] == "2026-11-25"
    for rule in pol["rules"]:
        assert rule["bucket"] in {"auto", "artem", "never"}
        if rule["bucket"] == "auto":
            assert rule["consent"] in pol["consents"]
    assert {p["id"] for p in pol["preconditions"]} >= {"main_green", "base_is_main", "mergeable",
                                                       "review_clean_on_head", "reviewer_not_author"}
    log = PureWindowsPath(pol["observe_log"])
    assert log.is_absolute() and ".." not in log.parts
    assert not log.is_relative_to(PureWindowsPath(ROOT))


# ---- #2071 (review r1 of PR #2070): D432 'unmeasured process change -> artem' must be classified ----

@pytest.mark.parametrize("path", ["tools/trainer/trainer.py", "tools/state/project_state.py",
                                  "src/dt_ai/cli/agr.py", "scripts/hygiene.sh"])
def test_2071_small_unmeasured_tool_change_goes_artem(path):
    r = run(pr(title="feat: new tool flag", body=TRACE, files=[{"path": path}], additions=20, deletions=0))
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", "unmeasured_process_change", False)


def test_2071_negated_marker_does_not_exempt():
    r = run(pr(body=TRACE + "No trainer A/B was run.\n"))
    assert r["rule"] == "unmeasured_process_change"


# review r2 P1-1: only a labelled receipt line with a real value lifts the rule
@pytest.mark.parametrize("body", [
    "Trainer A/B: none",
    "Trainer A/B: not run",
    "Trainer A/B: n/a",
    "Trainer A/B: -",
    "Trainer A/B: skipped (no time)",
    "Trainer A/B:",
    "Regression test only (bug fix):",
    "Regression test only (bug fix): no",
    "We should run agr trainer ab later.",
    "Per D432 obvious fixes need a regression test only.",
    "See the Trainer A/B: section below."])
def test_2071_empty_negated_or_free_mention_does_not_exempt(body):
    r = run(pr(body=TRACE + body + "\n"))
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", "unmeasured_process_change", False)


def assert_unmeasured(body):
    r = run(pr(body=body))
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("artem", "unmeasured_process_change", False)


@pytest.mark.parametrize("label", [TRAINER_LABEL, BUG_LABEL])
@pytest.mark.parametrize("value", ["нет", "«нет»", "<none>", "{none}", "~~none~~", "−", "‐", "…", "?", "\u200bnone", "0"])
def test_2130_void_values_do_not_exempt(label, value):
    assert_unmeasured(f"{label}: {value}")


@pytest.mark.parametrize("value", ["none", "нет", "0", "NaN", "inf"])
@pytest.mark.parametrize("wrapper", ["`{}`", "({})", "[{}]", "~~{}~~", "**{}**"])
def test_2130_wrapped_non_receipts(value, wrapper):
    assert_unmeasured(f"{TRAINER_LABEL}: {wrapper.format(value)}")


@pytest.mark.parametrize("line", [
    "Trainer A/B: —", "Trainer A/B: –", "Trainer A/B: `none`", "Trainer A/B: (none)",
    "Trainer A/B: nothing", "Trainer A/B: TBD", "Trainer A/B: pending", "Trainer A/B: todo",
    "", "Trainer A/B: []", "Trainer A/B: (", "Trainer A: tmp/trainer/ab/report.json",
    "Trainer A/B: NaN", "Trainer A/B: inf",
])
def test_2130_keeps_2088_placeholders_unmeasured(line):
    assert_unmeasured(line)


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def commit(root, msg):
    git(root, "commit", "-q", "--allow-empty", "-m", msg)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def trainer_report(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    monkeypatch.setattr(mp, "ROOT", root)
    path = root / "evidence/run 1/ab.json"
    path.parent.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "core.autocrlf", "false")
    sha = commit(root, "report base")
    git(root, "update-ref", "refs/remotes/origin/main", sha)
    (root / "tools").mkdir()
    (root / "tools/x.py").write_bytes(b"x = 1\n# \xff\n")
    (root / "tools/y.py").write_bytes(b"y = 1\n")
    git(root, "add", "tools")
    monkeypatch.setitem(globals(), "HEAD", commit(root, "measured PR"))
    git(root, "checkout", "-q", "--detach", sha)

    def arm():
        return {"exit": 0, "score": {"steps": {"artifact": {"status": "pass"}}},
                "stages_used": [], "stages_bypassed": [], "deliverable": {}, "wrong_turns": 0,
                "tokens_in": 0, "commands": 0, "first_command_tokens": [], "first_command": ""}

    hashes = {"tools/x.py": hashlib.sha256(b"x = 1\n# \xff\n").hexdigest()}
    report = contrast(arm(), arm(), {"scope": "INVARIANT", "edits": ["tools/x.py"], "scope_warnings": [],
                                    "new_files": hashes})
    report["etalon"] = "synthetic"
    report["origin_main"] = sha
    return path, report


def test_2130_report_readback_and_reset(trainer_report, monkeypatch, tmp_path):
    path, report = trainer_report
    monkeypatch.chdir(tmp_path)
    body = '- **Trainer A/B:** `evidence/run 1/ab.json`'
    assert_unmeasured(body)
    path.write_text(json.dumps(report), encoding="utf-8")
    assert run(pr(body=body))["rule"] == "small_pr"
    path.write_text('{"schema":', encoding="utf-8")
    assert_unmeasured(body)
    path.write_text(json.dumps(report), encoding="utf-8")
    assert run(pr(body=body))["rule"] == "small_pr"
    assert run(pr(body=f"{TRAINER_LABEL}: `{path.as_posix()}`"))["rule"] == "small_pr"
    path.unlink()
    assert_unmeasured(body)


@pytest.mark.parametrize("case", ["schema", "inconclusive", "regressed", "missing-arm", "failed-arm",
                                  "NaN", "Infinity", "empty", "directory", "no-score"])
def test_2130_invalid_report(trainer_report, case):
    path, report = trainer_report
    if case == "schema":
        report["schema"] = "trainer-ab/2"
    elif case in {"inconclusive", "regressed"}:
        report["verdict"] = case
    elif case == "missing-arm":
        del report["new"]
    elif case == "failed-arm":
        report["new"]["exit"] = 1
    elif case == "no-score":
        report["new"]["score"] = {"steps": {}}
    elif case == "empty":
        report = {}
    elif case == "directory":
        path.mkdir()
    else:
        report["new"]["exit"] = float(case)
    if case != "directory":
        path.write_text(json.dumps(report), encoding="utf-8")
    assert_unmeasured(f"{TRAINER_LABEL}: evidence/run 1/ab.json")


def test_2130_unbound_report_reference(trainer_report, tmp_path):
    path, report = trainer_report
    encoded = json.dumps(report).encode()
    path.write_bytes(encoded)
    partial = path.with_suffix(".json.partial")
    partial.write_bytes(encoded)
    outside = tmp_path / "ab.json"
    outside.write_bytes(encoded)
    for value in ["evidence/../evidence/run 1/ab.json", outside.as_posix(), "//host/share/ab.json",
                  "evidence/run 1/ab.json.partial", "agr trainer ab KPP1 --ab OLD NEW", "trainer-ab-2130"]:
        assert_unmeasured(f"{TRAINER_LABEL}: {value}")
    assert {p: p.read_bytes() for p in (path, partial, outside)} == dict.fromkeys((path, partial, outside), encoded)


@pytest.mark.parametrize(("value", "exempt"), [
    (NODE_ID, True), ("tests/tools/test_trainer_ab.py::TestAB::test_probe[before-after]", True),
    ("tests/test_merge_policy_2038.py", False), ("tests/test_merge_policy_2038.py::", False),
    (f"{NODE_ID} fails before, passes after", False), ("tests/../test_x.py::test_x", False),
])
def test_2130_bug_fix_node_id(value, exempt):
    body = f"| {BUG_LABEL}: `{value}` |"
    if exempt:
        assert run(pr(body=body))["rule"] == "small_pr"
    else:
        assert_unmeasured(body)


def test_2130_mixed_receipts(trainer_report):
    path, report = trainer_report
    valid = f"{BUG_LABEL}: {NODE_ID}"
    stale = f"{TRAINER_LABEL}: missing/ab.json"
    assert_unmeasured(stale)
    for lines in [(valid, stale), (stale, valid), (stale, valid, valid)]:
        body = "\n".join(lines)
        assert run(pr(body=body))["rule"] == "small_pr"
        assert mp._receipt_lines([TRAINER_LABEL, BUG_LABEL], body, files=["tools/x.py"], pr=pr()) == [valid]
    path.write_text(json.dumps(report), encoding="utf-8")
    trainer = f"{TRAINER_LABEL}: evidence/run 1/ab.json"
    for lines in [(stale, trainer), (trainer, stale), (stale, trainer, stale)]:
        body = "\n".join(lines)
        assert run(pr(body=body))["rule"] == "small_pr"
        assert mp._receipt_lines([TRAINER_LABEL], body, files=["tools/x.py"], pr=pr()) == [trainer]


# ---- #2155 (review r1 of PR #2154): the report must be about THIS PR's process files and base ----

REAL_REPORTS = [Path("G:/Мой диск/AGR-evidence/1924-trainer-ab/ab.json"),
                Path("G:/Мой диск/AGR-evidence/121-trainer-63b-ab/ab.json")]
BODY = f"{TRAINER_LABEL}: evidence/run 1/ab.json"


def write(path, report):
    path.write_text(json.dumps(report), encoding="utf-8")


def no_receipt(**kw):
    kw.setdefault("files", ["tools/x.py"])
    kw.setdefault("pr", pr())
    return mp._receipt_lines([TRAINER_LABEL], kw.pop("body", BODY), **kw) == []


@pytest.mark.parametrize("report", REAL_REPORTS, ids=["1924", "121"])
def test_2155_issue_rows_report_about_another_edit(report):
    if not report.is_file():
        pytest.skip(f"evidence not mounted: {report}")
    assert json.loads(report.read_text(encoding="utf-8"))["edit"]["files"] == ["AGENTS.md"]
    for value in (report.as_posix(), f"`{report.as_posix()}`"):
        assert_unmeasured(f"{TRAINER_LABEL}: {value}")
        assert no_receipt(body=f"{TRAINER_LABEL}: {value}")


def test_2155_matching_report_control(trainer_report):
    path, report = trainer_report
    write(path, report)
    assert run(pr(body=BODY))["rule"] == "small_pr"
    # files outside the rule's paths need no coverage; a superset of the process files is fine
    assert run(pr(body=BODY, files=[{"path": "tools/x.py"}, {"path": "docs/x.md"}]))["rule"] == "small_pr"
    report["edit"]["files"] = ["AGENTS.md", "tools/x.py", "tools/y.py"]
    write(path, report)
    assert run(pr(body=BODY, files=[{"path": "tools/x.py"}, {"path": "tools/y.py"}]))["rule"] == (
        "unmeasured_process_change"
    )
    report["edit"]["new_sha256"]["tools/y.py"] = hashlib.sha256(b"y = 1\n").hexdigest()
    write(path, report)
    assert run(pr(body=BODY, files=[{"path": "tools/x.py"}, {"path": "tools/y.py"}]))["rule"] == "small_pr"


@pytest.mark.parametrize("files", [
    ["AGENTS.md"], [], ["tools/y.py"], ["./tools/x.py"], ["tools\\x.py"], ["TOOLS/x.py"], ["tools/x.py "],
    "tools/x.py", [["tools/x.py"]], [None], None, "missing"])
def test_2155_report_files_must_cover_pr_process_files(trainer_report, files):
    path, report = trainer_report
    if files == "missing":
        del report["edit"]["files"]
    else:
        report["edit"]["files"] = files
    write(path, report)
    assert_unmeasured(BODY)


def test_2155_partial_coverage_missing_edit_and_no_process_files(trainer_report):
    path, report = trainer_report
    write(path, report)
    r = run(pr(body=BODY, files=[{"path": "tools/x.py"}, {"path": "tools/y.py"}]))
    assert (r["bucket"], r["rule"]) == ("artem", "unmeasured_process_change")
    assert no_receipt(files=[])  # nothing to bind to -> no exemption
    assert no_receipt(files=None)
    for edit in (None, [], "tools/x.py"):
        report["edit"] = edit
        write(path, report)
        assert_unmeasured(BODY)


@pytest.mark.parametrize("origin", ["side", "unknown", "short", "upper", "none", "missing", "int", "nan", "head-ref"])
def test_2155_origin_main_must_be_ancestor_of_base(trainer_report, origin):
    path, report = trainer_report
    root, sha = mp.ROOT, report["origin_main"]
    if origin == "side":  # a report built on a commit the PR base never contained
        git(root, "checkout", "-q", "-b", "side")
        report["origin_main"] = commit(root, "side")
        git(root, "checkout", "-q", "main")
    else:
        report["origin_main"] = {"unknown": "0" * 40, "short": sha[:8], "upper": sha.upper(), "none": None,
                                 "missing": None, "int": 7, "nan": "NaN", "head-ref": "HEAD"}[origin]
        if origin == "missing":
            del report["origin_main"]
    write(path, report)
    assert_unmeasured(BODY)


def test_2155_report_newer_than_base_and_base_resolution(trainer_report):
    path, report = trainer_report
    base = report["origin_main"]
    newer = commit(mp.ROOT, "main moved after the PR base")
    report["origin_main"] = newer
    write(path, report)
    assert_unmeasured(BODY)  # origin/main still points at the older PR base
    assert run(pr(body=BODY, baseRefOid=newer))["rule"] == "small_pr"
    report["origin_main"] = base
    write(path, report)
    assert run(pr(body=BODY, baseRefOid=newer))["rule"] == "small_pr"  # an older ancestor is fine
    for bad in ({"baseRefName": "nope"}, {"baseRefName": None}, {"baseRefName": "-main"},
                {"baseRefName": "main", "baseRefOid": "0" * 40}, {"baseRefName": "main", "baseRefOid": "HEAD"}):
        assert no_receipt(pr=pr(body=BODY, **bad)), bad
    assert path.read_text(encoding="utf-8") == json.dumps(report)  # the check never rewrites the report


@pytest.mark.parametrize("line", [
    "- Trainer A/B: `evidence/run 1/ab.json`",
    f"| {BUG_LABEL}: {NODE_ID} |",
])
def test_2071_receipt_line_in_list_or_table_still_exempts(line, trainer_report):
    path, report = trainer_report
    path.write_text(json.dumps(report), encoding="utf-8")
    r = run(pr(body=TRACE + line + "\n"))
    assert (r["bucket"], r["rule"]) == ("auto", "small_pr")


def test_2088_mixed_receipts_do_not_mask_valid_evidence_or_leak_to_next_pr(trainer_report):
    path, report = trainer_report
    path.write_text(json.dumps(report), encoding="utf-8")
    invalid = "Trainer A/B: **(PENDING)**"
    valid = "Trainer A/B: `evidence/run 1/ab.json`"
    for first, second in ((invalid, valid), (valid, invalid), (invalid, invalid)):
        body = f"{TRACE}{first}\n{second}\n"
        assert mp._receipt_lines([TRAINER_LABEL], body, files=["tools/x.py"], pr=pr()) == (
            [valid] if valid in (first, second) else []
        )
        if valid in (first, second):
            assert run(pr(body=body))["rule"] == "small_pr"
        else:
            assert_unmeasured(body)


@pytest.mark.parametrize("label", ["tRaInEr A/B", BUG_LABEL])
@pytest.mark.parametrize("wrapper", ["{}", "`{}`", "( {} )", "[{}]", "*{}*", "_{}_", '"{}"', "** ( `{} ` ) **"])
@pytest.mark.parametrize("value", ["n/a", "–", "TBD (awaiting run)", "pending_report.json"])
def test_2088_receipt_wrapper_matrix(label, wrapper, value):
    assert_unmeasured(TRACE + f"| **{label}:**\t {wrapper.format(value)}  |")


@pytest.mark.parametrize(("label", "value"), [("tRaInEr A/B", "evidence/run 1/ab.json"), (BUG_LABEL, NODE_ID)])
@pytest.mark.parametrize("wrapper", ["{}", "`{}`"])
def test_2088_bound_receipt_controls(label, value, wrapper, trainer_report):
    path, report = trainer_report
    path.write_text(json.dumps(report), encoding="utf-8")
    line = f"| **{label}:**\t {wrapper.format(value)}  |"
    r = run(pr(body=TRACE + line))
    assert (r["bucket"], r["rule"], r["would_merge"]) == ("auto", "small_pr", True)


def test_2155_mixed_decorated_receipts_require_allowlist_and_binding(trainer_report):
    path, report = trainer_report
    write(path, report)
    unrelated = path.with_name("unrelated") / "ab.json"
    unrelated.parent.mkdir()
    write(unrelated, {**report, "edit": {**report["edit"], "files": ["tools/y.py"]}})
    placeholder_line = "Trainer A/B: **(PENDING)**"
    unrelated_line = "- Trainer A/B: `evidence/run 1/unrelated/ab.json`"
    valid_line = "| **Trainer A/B:** `evidence/run 1/ab.json` |"

    assert_unmeasured(f"{TRACE}{placeholder_line}\n{unrelated_line}\n")
    for lines in ((placeholder_line, unrelated_line, valid_line), (valid_line, unrelated_line, placeholder_line)):
        verdict = run(pr(body=TRACE + "\n".join(lines)))
        assert (verdict["bucket"], verdict["rule"]) == ("auto", "small_pr")
    assert_unmeasured(f"{TRACE}{unrelated_line}\n{placeholder_line}\n")


def test_2159_same_path_different_head_bytes(trainer_report):
    path, report = trainer_report
    write(path, report)
    git(mp.ROOT, "checkout", "-q", "--detach", HEAD)
    (mp.ROOT / "tools/x.py").write_bytes(b"x = 2\n# \xff\n")
    git(mp.ROOT, "add", "tools/x.py")
    different = commit(mp.ROOT, "same path, different content")
    assert run(pr(body=BODY))["rule"] == "small_pr"  # checkout now differs from the PR
    assert run(pr(body=BODY, headRefOid=different))["rule"] == "unmeasured_process_change"
    assert run(pr(body=BODY))["rule"] == "small_pr"


@pytest.mark.parametrize("mode", ["deleted", "symlink"])
def test_2159_head_requires_regular_file_blob(trainer_report, mode):
    path, report = trainer_report
    write(path, report)
    git(mp.ROOT, "checkout", "-q", "--detach", HEAD)
    if mode == "deleted":
        git(mp.ROOT, "rm", "tools/x.py")
    else:
        blob = git(mp.ROOT, "rev-parse", f"{HEAD}:tools/x.py")
        git(mp.ROOT, "update-index", "--cacheinfo", f"120000,{blob},tools/x.py")
    head = commit(mp.ROOT, mode)
    assert run(pr(body=BODY, headRefOid=head))["rule"] == "unmeasured_process_change"


@pytest.mark.parametrize("hashes", [None, {}, {"tools/x.py": "a" * 40}, {"tools/x.py": None},
                                     {"tools/y.py": "a" * 64}, {"tools/x.py": "A" * 64}])
def test_2159_missing_or_invalid_hashes(trainer_report, hashes):
    path, report = trainer_report
    if hashes is None:
        del report["edit"]["new_sha256"]
    else:
        report["edit"]["new_sha256"] = hashes
    write(path, report)
    assert_unmeasured(BODY)


@pytest.mark.parametrize("head", [None, "HEAD", "0" * 40])
def test_2159_unknown_or_unpinned_pr_head(trainer_report, head):
    path, report = trainer_report
    write(path, report)
    assert run(pr(body=BODY, headRefOid=head))["rule"] == "unmeasured_process_change"


@pytest.mark.parametrize(("seconds", "expected"), [(-1, "unmeasured_process_change"), (0, "small_pr"),
    (30 * 86400 - 1, "small_pr"), (30 * 86400, "small_pr"), (30 * 86400 + 1, "unmeasured_process_change")])
def test_2159_base_age_limit(trainer_report, monkeypatch, seconds, expected):
    path, report = trainer_report
    write(path, report)
    origin_time = int(git(mp.ROOT, "show", "-s", "--format=%ct", report["origin_main"]))
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"@{origin_time + seconds} +0000")
    base = commit(mp.ROOT, "advanced base")
    assert run(pr(body=BODY, baseRefOid=base))["rule"] == expected
