"""#2143 de-biased reference judge: reference required, A/B order swap -> abstain, judge != builder, <= 2 images."""
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/qa/form_check"))
sys.path.insert(0, str(ROOT / "tools/trainer"))
import calibrate_reference as CR  # noqa: E402
import judge as J  # noqa: E402
import trainer as T  # noqa: E402


def _png(p, b=b"\x89PNG fake"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)
    return str(p)


@pytest.fixture
def imgs(tmp_path):
    return {k: _png(tmp_path / "in" / f"{k}.png", k.encode()) for k in ("ref", "acc", "rej", "rej2")}


# --- reference required --------------------------------------------------------------------------------------
@pytest.mark.parametrize("ref", [None, "", "missing.png"])
def test_reference_required(imgs, ref):
    with pytest.raises(J.JudgeError, match="reference image required"):
        J.reference_jobs([{"id": "a", "reference": ref, "candidate": imgs["acc"]}], "codex", "claude")


def test_reference_alias_of_candidate_refused(imgs, tmp_path):
    alias = str(tmp_path / "in" / "." / "acc.png")
    with pytest.raises(J.JudgeError, match="same file"):
        J.reference_jobs([{"id": "a", "reference": alias, "candidate": imgs["acc"]}], "codex", "claude")


def test_duplicate_item_id_refused(imgs):
    it = {"id": "a", "reference": imgs["ref"], "candidate": imgs["acc"]}
    with pytest.raises(J.JudgeError, match="duplicate"):
        J.reference_jobs([it, dict(it)], "codex", "claude")


# --- judge != builder ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("judge,builder", [("claude", "claude-opus-5-5"), ("codex", "gpt-6.1-sol"),
                                           ("claude", "sonnet"), ("codex", None), ("codex", ""),
                                           ("codex", "llama-3"), ("mystery", "claude")])
def test_judge_must_differ_from_builder(judge, builder):
    with pytest.raises(J.JudgeError):
        J.check_independent(judge, builder)


@pytest.mark.parametrize("judge,builder", [("codex", "claude-opus-5-5"), ("claude", "gpt-6.1-sol"),
                                           ("codex", "Opus"), ("claude", "gemini-3")])
def test_independent_judges_accepted(judge, builder):
    J.check_independent(judge, builder)


# --- review r1 P1-1: the CLI that runs is derived from the judge's family, not its label -------------------
def _cli_spy(monkeypatch, seen):
    def run(cmd, cwd=None, input=None, **kw):
        seen.append(cmd[0])
        return subprocess.CompletedProcess(cmd, 0, stdout='{"verdict":"Match","score":8}', stderr="")
    monkeypatch.setattr(J.shutil, "which", lambda n: n)
    monkeypatch.setattr(J.subprocess, "run", run)


@pytest.mark.parametrize("judge,builder,cli", [("claude-opus", "gpt-5", "claude"), ("sonnet", "o3", "claude"),
                                               ("gpt-6.1-sol", "claude-opus-5-5", "codex")])
def test_runner_follows_judge_family(imgs, tmp_path, monkeypatch, judge, builder, cli):
    seen = []
    _cli_spy(monkeypatch, seen)
    jl = J.reference_jobs([{"id": "a", "reference": imgs["ref"], "candidate": imgs["acc"]}], judge, builder)
    J.run(jl, tmp_path / "calls", tmp_path / "scratch", workers=1)
    assert seen == [cli, cli] and J.model_family(builder) != J.model_family(cli)


@pytest.mark.parametrize("judge,builder", [("gemini", "codex"), ("gemini-3", "claude-opus")])
def test_judge_without_runner_refused_before_any_call(imgs, tmp_path, monkeypatch, judge, builder):
    monkeypatch.setattr(J.subprocess, "run", lambda *a, **k: pytest.fail("judge called"))
    with pytest.raises(J.JudgeError, match="no runner.*google"):
        J.reference_jobs([{"id": "a", "reference": imgs["ref"], "candidate": imgs["acc"]}], judge, builder)
    job = {"id": "j1", "pair": "a", "judge": judge, "question": "reference", "order": "AB",
           "imgs": [imgs["ref"], imgs["acc"]]}
    with pytest.raises(J.JudgeError, match="no runner.*google"):
        J.run_call(job, tmp_path / "calls", tmp_path / "scratch")
    assert not (tmp_path / "calls").exists() or not any((tmp_path / "calls").iterdir())


# --- order swap and <= 2 images -----------------------------------------------------------------------------
def test_swap_jobs_have_two_images_in_both_orders(imgs):
    jl = J.reference_jobs([{"id": "a", "reference": imgs["ref"], "candidate": imgs["acc"]}], "codex", "claude")
    assert [(j["order"], j["imgs"]) for j in jl] == [("AB", [imgs["ref"], imgs["acc"]]),
                                                    ("BA", [imgs["acc"], imgs["ref"]])]
    assert all(len(j["imgs"]) <= J.MAX_IMAGES_PER_CALL == 2 for j in jl)


def _fake_run(answers, seen):
    def run(cmd, cwd=None, input=None, **kw):
        prompt = input if input is not None else cmd[cmd.index("-p") + 1]
        x = Path(cwd, "X.png").read_bytes()
        seen.append((prompt, x))
        return subprocess.CompletedProcess(cmd, 0, stdout=answers[x], stderr="tokens used\n14 800\n")
    return run


def test_swap_prompt_names_the_reference_file(imgs, tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(J.shutil, "which", lambda n: n)
    monkeypatch.setattr(J.subprocess, "run", _fake_run({b"ref": '{"verdict":"Match","score":8}',
                                                        b"acc": '{"verdict":"Match","score":9}'}, seen))
    jl = J.reference_jobs([{"id": "a", "reference": imgs["ref"], "candidate": imgs["acc"]}], "codex", "claude")
    recs = J.run(jl, tmp_path / "calls", tmp_path / "scratch", workers=1)
    by = {x: p for p, x in seen}
    assert "File X.png is the REFERENCE" in by[b"ref"] and "File Y.png is the REFERENCE" in by[b"acc"]
    assert J.aggregate_reference(recs) == {"a": {"verdict": "Match", "score": 8.5}}
    assert all(r["tokens"] == 14800 for r in recs)


def test_more_than_two_images_refused_before_any_call(imgs, tmp_path, monkeypatch):
    monkeypatch.setattr(J.subprocess, "run", lambda *a, **k: pytest.fail("judge called"))
    job = {"id": "j1", "pair": "a", "judge": "codex", "question": "reference", "order": "AB",
           "imgs": [imgs["ref"], imgs["acc"], imgs["rej"]]}
    with pytest.raises(J.JudgeError, match="3 images"):
        J.run_call(job, tmp_path / "calls", tmp_path / "scratch")
    assert not (tmp_path / "calls" / "j1.json").exists()


# --- abstain --------------------------------------------------------------------------------------------------
M8, M6, W3, U5 = ({"verdict": v, "score": s} for v, s in (("Match", 8), ("Match", 6), ("Wrong", 3), ("Unsure", 5)))


@pytest.mark.parametrize("ab,ba,want", [
    (M8, M6, {"verdict": "Match", "score": 7.0}), (W3, W3, {"verdict": "Wrong", "score": 3.0}),
    (M8, W3, "abstain"), (W3, M8, "abstain"), (U5, U5, "abstain"), (M8, U5, "abstain"),
    (None, M8, "not_measured"), (M8, None, "not_measured")])
def test_order_disagreement_abstains(ab, ba, want):
    assert J.cell_reference(ab, ba) == want


@pytest.mark.parametrize("parsed", [None, {}, {"verdict": "Match"}, {"verdict": "Same", "score": 5},
                                    {"verdict": "Match", "score": "8"}, {"verdict": "Match", "score": True},
                                    {"verdict": "Match", "score": math.nan}, {"verdict": "Match", "score": math.inf},
                                    {"verdict": "Match", "score": -0.001}, {"verdict": "Match", "score": 10.001}])
def test_unparseable_answer_is_not_measured(parsed):
    assert J.parse_reference(parsed) is None


@pytest.mark.parametrize("s", [0, 10, 10.0])
def test_score_bounds_inclusive(s):
    assert J.parse_reference({"verdict": "Wrong", "score": s}) == {"verdict": "Wrong", "score": float(s)}


def _rec(pair, order, ans, q="reference"):
    return {"pair": pair, "order": order, "answer": ans, "question": q}


def test_aggregate_refuses_duplicate_missing_and_foreign_records():
    with pytest.raises(J.JudgeError, match="duplicate"):
        J.aggregate_reference([_rec("a", "AB", M8), _rec("a", "AB", W3), _rec("a", "BA", M8)])
    with pytest.raises(J.JudgeError, match="both orders"):
        J.aggregate_reference([_rec("a", "AB", M8)])
    with pytest.raises(J.JudgeError, match="not a reference"):
        J.aggregate_reference([_rec("a", "AB", M8, q="equivalence")])


# --- ranking / calibration ------------------------------------------------------------------------------------
@pytest.mark.parametrize("acc,rej,want", [
    ({"verdict": "Match", "score": 2}, {"verdict": "Wrong", "score": 9}, "correct"),
    ({"verdict": "Wrong", "score": 7}, {"verdict": "Wrong", "score": 4}, "correct"),
    ({"verdict": "Wrong", "score": 7}, {"verdict": "Wrong", "score": 7}, "wrong"),     # tie is not 'below'
    ({"verdict": "Wrong", "score": 4}, {"verdict": "Match", "score": 1}, "wrong"),
    ("abstain", {"verdict": "Wrong", "score": 1}, "abstain"), ({"verdict": "Match", "score": 9}, "not_measured",
                                                                "abstain")])
def test_rank_pair(acc, rej, want):
    assert J.rank_pair(acc, rej) == want


def test_calibration_passes_only_when_every_pair_correct():
    assert J.calibration_summary(["correct"] * 4)["passed"] is True
    s = J.calibration_summary(["correct", "correct", "abstain"])
    assert s["passed"] is False and s["abstain_rate"] == pytest.approx(1 / 3) and s["accuracy_decided"] == 1.0
    assert J.calibration_summary([])["passed"] is False
    with pytest.raises(J.JudgeError):
        J.calibration_summary(["correct", "pass"])


# --- calibration driver ---------------------------------------------------------------------------------------
def _cfg(tmp_path, imgs, builder="claude-opus", **over):
    f = {"reference": imgs["ref"], "accepted": imgs["acc"], "rejected": {"v1": imgs["rej"], "v2": imgs["rej2"]}}
    f.update(over)
    p = tmp_path / "cfg.json"
    p.write_text(json.dumps({"judge": "codex", "objects": {"B": {"builder": builder, "facades": {"n": f}}}}),
                 encoding="utf-8")
    return p


@pytest.mark.parametrize("over,builder,msg", [({"reference": None}, "claude", "reference image required"),
                                              ({"rejected": {}}, "claude", "rejected"),
                                              ({}, "gpt-6.1", "same model family"),
                                              ({}, None, "builder model unknown")])
def test_calibration_config_fails_closed(tmp_path, imgs, over, builder, msg):
    with pytest.raises(J.JudgeError, match=msg):
        CR.load_config(_cfg(tmp_path, imgs, builder, **over))


def test_calibration_output_must_not_overlap_inputs(tmp_path, imgs):
    cfg = CR.load_config(_cfg(tmp_path, imgs))
    with pytest.raises(J.JudgeError, match="overlaps input"):
        CR.check_out(tmp_path / "in", cfg)
    with pytest.raises(J.JudgeError, match="overlaps input"):
        CR.check_out(imgs["ref"], cfg)


def test_calibration_end_to_end_ranks_and_counts(tmp_path, imgs, monkeypatch):
    score = {b"acc": 7, b"rej": 4, b"rej2": 7}
    seen = []

    def fake_run(jobs, calls, scratch, workers=4):
        out = []
        for j in jobs:
            seen.append(len(j["imgs"]))
            cand = j["imgs"][1] if j["order"] == "AB" else j["imgs"][0]
            out.append({**j, "answer": {"verdict": "Wrong", "score": score[Path(cand).read_bytes()]},
                        "wall_s": 10.0, "tokens": 100})
        return out
    monkeypatch.setattr(CR.judge, "run", fake_run)
    res = CR.run(_cfg(tmp_path, imgs), tmp_path / "out", workers=1)
    assert [p["outcome"] for p in res["pairs"]] == ["correct", "wrong"]
    assert res["summary_all"]["passed"] is False and res["calls"] == 6 and max(seen) == 2
    assert (tmp_path / "out" / "calibration.md").read_text(encoding="utf-8").count("| B | n |") == 2
    with pytest.raises(J.JudgeError, match="not empty"):
        CR.run(_cfg(tmp_path, imgs), tmp_path / "out", workers=1)


# --- trainer --vlm ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("builder", [None, "", "who-knows"])
def test_trainer_vlm_without_known_builder_is_error_not_pass(tmp_path, builder, monkeypatch):
    monkeypatch.setattr(T, "_bl", lambda *a, **k: pytest.fail("rendered before the builder check"))
    st = T.vlm_step({"id": "E"}, tmp_path / "b.fbx", tmp_path / "k.fbx", tmp_path, builder)
    assert st["status"] == "error" and "--builder" in st["reason"]
