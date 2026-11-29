from pathlib import Path
import runpy

import pytest

restore = runpy.run_path(str(Path(__file__).with_name('run.py')))['restore']


@pytest.mark.parametrize('damaged', [{'body': b'wrong'}, {}, {'body': b'oks', 'extra': b'x'}])
def test_refuses_drifted_survivor(damaged):
    with pytest.raises(ValueError):
        restore(damaged, {'body': b'oks', 'ground': b'approved'}, 'ground')


def test_refuses_wrong_donor_member():
    with pytest.raises(ValueError):
        restore({'body': b'oks'}, {'body': b'oks', 'foreign': b'other'}, 'ground')


def test_restores_only_the_pinned_missing_member():
    complete = {'ground': b'approved', 'body': b'oks'}
    partial = {'body': b'oks'}
    assert restore(partial, complete, 'ground') == complete
    assert partial == {'body': b'oks'}
