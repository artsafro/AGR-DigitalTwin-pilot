from pathlib import Path
import runpy
import subprocess

import pytest

api = runpy.run_path(str(Path(__file__).with_name('run.py')))


def test_r188_runner_is_hash_pinned_and_exposes_unchanged_measure():
    r188 = api['load_r188']()
    assert api['digest'](api['R188']) == api['R188_SHA']
    assert {'measure', 'summarize', 'require', 'cases'} <= set(r188)


def test_timed_subprocess_passes_through_and_records_even_on_failure():
    sink = []
    proxy = api['TimedSubprocess'](subprocess, sink)
    assert proxy.STDOUT == subprocess.STDOUT
    with pytest.raises(subprocess.CalledProcessError):
        proxy.run(['git', 'no-such-subcommand-r189'], check=True, capture_output=True)
    assert len(sink) == 1 and sink[0] >= 0


def test_forecast_rule_is_frozen_at_one_and_a_half_times_pair_one():
    fits = api['fits']
    assert fits(300, 300, 2)  # 300 + 2*450 = 1200
    assert fits(1200, 800, 2)  # 1200 + 2400 = 3600
    assert not fits(1201, 800, 2)


def _rows(b_answers, a_answers=(None,) * 4, injected=None):
    truths = (270, 180, 0, 90)
    rows = [dict(kind='clean', truth=t, A=a, B=b, ink=5 if i == 0 else 1, changed=None,
                 scores_B={'270': .5}) for i, (t, a, b) in enumerate(zip(truths, a_answers, b_answers))]
    rows += [dict(kind='mirror', truth=270, A=None, B=injected, ink=5, changed=3, scores_B={'270': .5})]
    return rows


def _decide(rows, status='finished'):
    r188 = api['load_r188']()
    pairs = [dict(rows=rows)]
    summary = [{arm: r188['summarize'](rows, arm) for arm in ('A', 'B')}]
    return api['decide'](pairs, summary, status)


def test_decision_matches_r188_bounds():
    assert _decide(_rows((270, 180, None, None))) == ('confirmed', 'finished')
    assert _decide(_rows((270, None, None, None))) == ('refuted', 'finished')
    assert _decide(_rows((270, 180, 90, None)))[0] == 'refuted'  # one wrong
    assert _decide(_rows((270, 180, None, None), injected=270))[0] == 'refuted'
    assert _decide(_rows((270, 180, None, None), a_answers=(270, 180, None, None)))[0] == 'refuted'
    assert _decide(_rows((270, 180, None, None)), 'pair_timeout') == ('inconclusive', 'pair_timeout')
