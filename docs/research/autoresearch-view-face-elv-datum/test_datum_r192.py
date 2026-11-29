from pathlib import Path
import runpy


def driver():
    return runpy.run_path(str(Path(__file__).with_name('run.py')))


def test_pdf_vertical_direction_mirror_and_erasure():
    gate = driver()['states']
    states = gate([(3, 20, 34), (7, 40, 26), (11, 60, 18)], [0, 0, 100, 100], 2)
    assert states['clean']['passed'] and states['clean']['slope'] == 1
    assert states['mirror']['passed'] and states['mirror']['changed'] == 3
    assert not states['flip']['passed'] and states['flip']['slope'] == -1
    assert states['flip']['changed'] == 3
    assert not states['erase']['passed'] and states['erase']['changed'] == 3


def test_same_level_repeats_and_missing_scale_refuse():
    gate = driver()['states']
    for marks, scale in [([(0, 1, 1), (0, 2, 2), (1, 3, 3)], 1),
                         ([(0, 1, 3), (1, 2, 2), (2, 3, 1)], None)]:
        assert not gate(marks, [0, 0, 100, 100], scale)['clean']['passed']
    assert gate([], [0, 0, 100, 100], 1)['flip']['changed'] == 0


def test_tip_must_belong_to_one_view_only():
    owner = driver()['tip_owner']
    boxes = {'a': [100, 100, 200, 200], 'b': [270, 100, 350, 200]}
    assert owner(boxes, 66, 145) == 'a'
    assert owner(boxes, 235, 145) is None
    assert owner(boxes, 150, 87) is None
