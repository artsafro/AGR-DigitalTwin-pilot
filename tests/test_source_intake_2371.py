"""new-case: exact drawing selection, evidence binding and public intake transport parity."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import anyio
import ezdxf
import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

from agr_mcp.server import build_server
from dt_ai.cli.agr import main

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def drawing(tmp_path, monkeypatch):
    for key in ('LOCK_DIR', 'DATA_DIR', 'AUDIT'):
        monkeypatch.setenv(f'AGR_MCP_{key}', str(tmp_path / key))
    monkeypatch.setenv('AGR_JOURNAL_DIR', str(tmp_path / 'journal'))
    monkeypatch.setenv('AGR_MCP_INLINE_LIMIT', '100000')
    source, dxf, receipt = (tmp_path / n for n in ('source.dwg', 'derived.dxf', 'receipt.json'))
    source.write_bytes(b'AC1032 synthetic source identity (not an AutoCAD conversion)')
    doc = ezdxf.new('R2018', units=4)
    doc.layouts.new('L03').add_text('Selected')
    doc.layouts.new('L99').add_text('Not selected')
    space = doc.modelspace()
    handles = [space.add_lwpolyline([(x, 0), (x+2000, 0), (x+2000, 1000), (x, 1000)],
                                     close=True).dxf.handle for x in (0, 3000)]
    doc.saveas(dxf)
    receipt.write_text(json.dumps({'receipt': 'dwg-to-dxf/1', 'status': 'pass', 'returncode': 0,
                                   'source': {'sha256': sha(source)}, 'dxf': {'sha256': sha(dxf)}}))
    return dict(route='census', approval_status='approved', approval_ref='synthetic review fixture',
                source=source.name, source_sha256=sha(source), dxf=dxf.name, dxf_sha256=sha(dxf),
                provenance=receipt.name, sheet='L03', region='West', handles=handles[:1], datum_m=0.0)


def request(tmp_path, data):
    path = tmp_path / 'scope.json'
    path.write_text(json.dumps(data), encoding='utf-8')
    return {'request': str(path), 'sha256': sha(path)}


def cli(args, capsys):
    argv = ['source-intake', args['request'], '--sha256', args['sha256']]
    if 'out' in args:
        argv += ['--out', args['out']]
    rc = main(argv)
    return rc, json.loads(capsys.readouterr().out)


def mcp(args):
    async def call():
        async with connect(build_server()) as client:
            tools = await client.list_tools()
            assert 'agr_source_intake' in {tool.name for tool in tools.tools}
            return await client.call_tool('agr_source_intake', args)

    result = anyio.run(call)
    assert not result.isError, result.content
    envelope = result.structuredContent
    assert envelope['status'] == envelope['result']['status']
    return envelope['result']


@pytest.mark.parametrize('route', ['census', 'plan', 'schedule'])
def test_scoped_intake(tmp_path, drawing, route, capsys):
    drawing['route'] = route
    if route == 'plan':
        drawing.update(levels_m=[0, 3], origin_mm=[0, 0], frame_shift_m=[0, 0],
                       contour_source='lines', layers={'0': 'wall'})
    elif route == 'schedule':
        drawing.update(mapping={'facades': {'west': {'origin_mm': [0, 0], 'direction': 1, 'datum_m': 0}},
                                'openings': [{'id': 'W1', 'kind': 'window', 'facade': 'west',
                                              'handles': drawing['handles']}], 'drop': {}})
    args = request(tmp_path, drawing)
    before = {p: sha(p) for p in tmp_path.iterdir() if p.is_file()}
    rc, result = cli(args, capsys)
    assert rc == 0 and result['status'] == 'pass'
    assert result == mcp(args)
    assert result['scope']['handles'] == drawing['handles']
    assert result['scope']['sheet'] == 'L03'
    assert len(result['excluded']) == 1 and result['excluded'][0]['reason'] == 'outside selected region'
    evidence = result['evidence']
    assert 'Not selected' not in json.dumps(result)
    if route == 'plan':
        assert len(evidence['bands'][0]['polygons']) == 1
        assert evidence['openings'] == []
    elif route == 'schedule':
        assert evidence['openings'][0]['width_m'] == 2
        assert not any('depth' in key for key in evidence['openings'][0])
    else:
        assert evidence['model_entities'] == 1 and evidence['layouts'] == ['L03']
    assert {p: sha(p) for p in before} == before


@pytest.mark.parametrize('mode,reason', [('missing', 'missing'), ('stale', 'stale'), ('pending', 'approved'),
                                         ('edited', 'sha256'), ('failed', 'not pass')])
def test_refused_evidence(tmp_path, drawing, mode, reason, capsys):
    receipt_path = tmp_path / drawing['provenance']
    if mode == 'missing':
        receipt_path.unlink()
    if mode in ('stale', 'failed'):
        receipt = json.loads(receipt_path.read_text())
        if mode == 'stale':
            receipt['source']['sha256'] = '0' * 64
        else:
            receipt['status'] = 'fail'
        receipt_path.write_text(json.dumps(receipt))
    if mode == 'pending':
        drawing['approval_status'] = 'pending'
    args = request(tmp_path, drawing)
    if mode == 'edited':
        Path(args['request']).write_text('{}')
    rc, result = cli(args, capsys)
    assert rc != 0 and result['status'] == 'fail' and reason in result['reason']
    assert result == mcp(args)
    assert 'evidence' not in result


@pytest.mark.parametrize('patch', [{'handles': []}, {'handles': ['AA', 'AA']}, {'handles': ['ABC']},
                                  {'sheet': 'l03'}, {'route': 'unknown'}, {'datum_m': float('nan')},
                                  {'datum_m': float('inf')}, {'route': 'plan'}, {}])
def test_bad_scope(tmp_path, drawing, patch, capsys):
    args = request(tmp_path, dict(drawing, **patch) if patch else {})
    rc, result = cli(args, capsys)
    assert rc != 0 and result['status'] == 'fail'


def test_output_preservation(tmp_path, drawing, capsys):
    args = request(tmp_path, drawing)
    alias = tmp_path / 'alias.json'
    os.link(tmp_path / drawing['provenance'], alias)
    out = tmp_path / 'result.json'
    partial = tmp_path / 'result.json.partial'
    partial.write_text('unrelated')
    before = {p: sha(p) for p in tmp_path.iterdir() if p.is_file()}
    for path in (Path(args['request']), tmp_path / drawing['source'], alias):
        rc, result = cli(dict(args, out=str(path)), capsys)
        assert rc != 0 and result['status'] == 'fail'
    call = dict(args, out=str(out))
    rc, result = cli(call, capsys)
    assert rc == 0 and json.loads(out.read_text(encoding='utf-8')) == result
    assert mcp(call)['status'] == 'fail'
    assert json.loads(out.read_text(encoding='utf-8')) == result
    assert {p: sha(p) for p in before} == before


def test_fresh_process(tmp_path, drawing):
    args = request(tmp_path, drawing)
    proc = subprocess.run([sys.executable, '-m', 'dt_ai.cli.agr', 'source-intake', args['request'],
                           '--sha256', args['sha256']], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)['evidence']['model_entities'] == 1


def test_changed_evidence(tmp_path, drawing, monkeypatch, capsys):
    from tools.methods.body import dxf_intake

    verify = dxf_intake.verify_dxf_derivative

    def mutate(*args, **kwargs):
        record = verify(*args, **kwargs)
        (tmp_path / drawing['provenance']).write_text('{}')
        return record

    monkeypatch.setattr(dxf_intake, 'verify_dxf_derivative', mutate)
    out = tmp_path / 'new.json'
    rc, result = cli(dict(request(tmp_path, drawing), out=str(out)), capsys)
    assert rc != 0 and 'changed' in result['reason'] and not out.exists()


def test_missing_autocad(tmp_path, drawing, monkeypatch, capsys):
    from tools.methods.body import dwg_to_dxf

    monkeypatch.setattr(dwg_to_dxf, 'DEFAULT_ACCORECONSOLE', tmp_path / 'missing.exe')
    fields = ('source', 'source_sha256', 'approval_ref', 'approval_status')
    data = {key: drawing[key] for key in fields}
    args = dict(request(tmp_path, dict(data, route='convert')), out=str(tmp_path / 'new'))
    rc, result = cli(args, capsys)
    assert rc != 0 and 'accoreconsole' in result['reason']
    assert mcp(args) == result and not Path(args['out']).exists()
