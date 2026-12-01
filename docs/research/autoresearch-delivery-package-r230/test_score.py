"""Local scoring regression; synthetic reports, not package measurements."""

from pathlib import Path
from runpy import run_path

RUN = run_path(str(Path(__file__).with_name('run.py')))


def _case(original, separated, count='fail'):
    def row(observed):
        findings = [{'name': 'FBX count', 'status': count, 'observed': '1'}]
        if observed:
            findings.append({'name': 'foreign files', 'status': 'fail', 'observed': observed})
        return RUN['report_facts']({'stages': [{'id': 'V001', 'status': 'fail' if observed else count,
                                              'findings': findings}]})
    return {'original': [row(original)] * 3, 'separated': [row(separated)] * 3}


def test_residual_non_manifest_foreign_files_do_not_abort_natural_score():
    result = RUN['summarize']({'archive': {
        'Tn': _case('a.png, b.png', 'a.png, b.png'),
        'Tv': _case('manifest.json', ''),
    }})
    assert result['hypothesis'] == 'refuted'
    assert result['metrics']['archive']['Tn']['foreign_cleared'] is False
    assert result['metrics']['archive']['Tv']['foreign_cleared'] is True


def test_natural_v001_change_is_counted_when_no_other_failure_survives():
    result = RUN['summarize']({'archive': {
        'Tn': _case('a.png, b.png', 'a.png, b.png'),
        'Tv': _case('manifest.json', '', 'pass'),
    }})
    assert result['hypothesis'] == 'confirmed'
    assert result['metrics']['archive']['Tv']['delta'] == [-1] * 3
