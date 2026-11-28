"""Unit tests for the frozen #177 token rule, attribution and injection (no pinned inputs needed)."""
import importlib.util
from pathlib import Path

import pymupdf

spec = importlib.util.spec_from_file_location("run177", Path(__file__).with_name("run.py"))
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def test_token_rule_axis_pair_and_homoglyphs():
    t = run.face_token("Фасад в осях A-K")  # Latin A, K
    assert t["view_name"] and t["axes"] == ["А-К"]
    assert run.face_token("Фрагмент 1")["axes"] == []
    assert not run.face_token("A-WALL-____-OTLN")["view_name"]


def test_score_correct_wrong_abstain():
    v = {"axes": "8-9", "gt_az": 270}
    assert run.score(v, [run.face_token("Фасад 8-9")])[0] == "correct"
    assert run.score(v, [run.face_token("Фасад 9-8")]) == ("wrong", "axis_pair_mismatch")
    assert run.score(v, [run.face_token("Фрагмент2")]) == ("abstain", "name_without_face_token")
    assert run.score({"axes": None, "gt_az": 0}, [run.face_token("Фасад 1-2")])[1] == "unverifiable_key"
    assert run.score(v, [])[1] == "no_view_name_record"


def test_injected_bookmark_attribution(tmp_path):
    doc = pymupdf.open()
    doc.new_page(width=800, height=600)
    fx = {"views": [{"pdf": "X", "id": "a", "page": 1, "box": [0, 0, 800, 300], "gt_az": 0, "kind": "fragment", "axes": "D-G"},
                    {"pdf": "X", "id": "b", "page": 1, "box": [0, 300, 800, 600], "gt_az": 90, "kind": "full", "axes": "1-2"}]}
    clean = run.evaluate(fx, {"X": doc})
    assert [r["outcome"] for r in clean] == ["abstain", "abstain"]
    run.inject(doc, fx, [{"title": "Фасад в осях D-G", "page": 1, "at": "centre:a"},
                         {"title": "Фасад 1-2", "page": 1, "at": [700, 40]}])  # top-left y: lands in a, not b
    rows = run.evaluate(fx, {"X": doc})
    assert rows[0]["attributed"] == 2
    assert (rows[0]["outcome"], rows[0]["reason"]) == ("abstain", "conflicting_axis_tokens")  # key among conflicting
    assert rows[1]["attributed"] == 0
