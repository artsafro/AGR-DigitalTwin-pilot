"""new-case: answers bind only to actual, reached stops (#2428)."""
from test_dry_pass_2385 import A, B, OK, SHEET, _walk


def test_surplus_answer_stops_at_its_own_stage(tmp_path):
    fixture = {"calls": {"one": {}, "two": {}}, "answers": {"a": {"text": "yes"}}}
    walk, session = _walk(tmp_path, [A, B], {"one": "agent", "two": "agent"},
                          {"one": [], "two": []}, {"one": OK, "two": OK}, fixture)
    assert walk["failed_stage"] == "a"
    assert walk["missing"]["name"] == "answers.a"
    assert walk["stages"][0]["answer"] is None
    assert session.calls == [("one", {})]


def test_unanswered_sheet_precedes_later_surplus(tmp_path):
    fixture = {"calls": {"one": {}, "two": {}}, "answers": {"b": {"text": "yes"}}}
    walk, _ = _walk(tmp_path, [A, B], {"one": "agent", "two": "agent"},
                    {"one": [], "two": []}, {"one": SHEET, "two": OK}, fixture)
    assert walk["missing"]["name"] == "answer:a"
