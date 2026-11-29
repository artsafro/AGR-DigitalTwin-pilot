"""#191: native datum gate — Theil-Sen slope, injection transforms, abstain on missing datum."""

from pathlib import Path
import runpy


def module():
    return runpy.run_path(str(Path(__file__).with_name('run.py')))


MARKS = [(0., -334.2, 10.), (56.2, -278.0, 12.), (13.06, -321.14, 11.), (42.16, -292.04, 30.)]


def test_level_text_parses_signed_comma_levels_and_rejects_other_text():
    parse = module()['level_value']
    assert parse('+32,200') == 32.2
    assert parse('-0,150') == -0.15
    assert parse('0.000') == 0.0
    assert parse('1-9') is None and parse('+32,2') is None and parse('Ф1') is None


def test_gate_passes_clean_and_mirror_but_refuses_flip():
    m = module()
    gate = m['datum_gate']
    clean = gate(MARKS, 'clean', 0, 40)
    assert clean['passed'] and abs(clean['slope'] - 1) < 0.05 and clean['distinct'] == 4
    assert gate(MARKS, 'mirror', 0, 40)['passed']
    flip = gate(MARKS, 'flip', 0, 40)
    assert not flip['passed'] and flip['slope'] < -0.9


def test_gate_abstains_with_fewer_than_three_distinct_levels():
    gate = module()['datum_gate']
    assert not gate(MARKS[:2] + [(0., -334.2, 20.)], 'clean', 0, 40)['passed']
    assert gate([], 'clean', 0, 40) == dict(passed=False, slope=None, distinct=0, marks=0)
