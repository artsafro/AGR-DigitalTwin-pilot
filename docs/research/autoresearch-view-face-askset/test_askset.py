import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('askset171', Path(__file__).with_name('run.py'))
assert spec and spec.loader
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


def test_blank_scores_give_empty_question():
    assert run.ask_set({'W01': -1.0, 'W02': -1.0}, None) == []


def test_margin_set_keeps_walls_within_delta_above_floor():
    scores = {'W01': 0.62, 'W02': 0.55, 'W03': 0.51, 'W04': 0.29}
    assert run.ask_set(scores, None) == ['W01', 'W02']


def test_floor_excludes_near_best_below_floor():
    assert run.ask_set({'W01': 0.33, 'W02': 0.28}, None) == ['W01']


def test_conflicting_glass_answer_joins_the_question():
    assert run.ask_set({'W01': 0.70, 'W02': 0.20}, 'W02') == ['W01', 'W02']


def test_top_k_is_independent_of_thresholds():
    scores = {'W01': 0.1, 'W02': 0.05, 'W03': -1.0, 'W04': 0.2}
    assert run.top_k(scores, 3) == ['W04', 'W01', 'W02']


def test_grade_counts_side_recall_and_size():
    sides = {'W01': 90, 'W02': 270, 'W03': 270}
    assert run.grade_set(['W02', 'W03'], sides, 270) == dict(size=2, sides=1, hit=True)
    assert run.grade_set([], sides, 270) == dict(size=0, sides=0, hit=False)
