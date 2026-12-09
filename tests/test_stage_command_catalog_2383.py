"""new-case: exercise the generated scenario command inventory as a consumer."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'tools/state/stage_command_catalog.py'
CATALOG = ROOT / 'docs/scenarios/stage-command-catalog.json'
REGISTRY = CATALOG.with_name('scenarios.json')


def run_generator(*args, cwd=ROOT):
    return subprocess.run([sys.executable, str(TOOL), *args], cwd=cwd, capture_output=True, timeout=30)


def test_checked_catalog(tmp_path):
    first = run_generator(cwd=tmp_path)
    assert first.returncode == 0, first.stderr.decode()
    assert first.stdout == run_generator().stdout == CATALOG.read_bytes()
    assert run_generator('--check').returncode == 0
    registry = json.loads(REGISTRY.read_bytes())['scenarios']
    catalog = json.loads(first.stdout)
    assert catalog['version'] == 1
    assert [s['id'] for s in catalog['scenarios']] == [s['id'] for s in registry]
    for entry, source in zip(catalog['scenarios'], registry, strict=True):
        assert [s['id'] for s in entry['stages']] == [s['id'] for s in source.get('stage_contracts', [])]
        if entry['stages']:
            assert entry['status'] == 'contracted'
        else:
            assert entry['status'] == ('frozen' if entry['id'] == 'oks-npm-lite' else 'uncovered')

