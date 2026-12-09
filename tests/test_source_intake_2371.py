"""new-case: exact drawing selection, evidence binding and public intake transport parity."""

import hashlib
import json
import os
import re
import shlex
import subprocess

from pathlib import Path
from types import SimpleNamespace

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
    monkeypatch.setenv('AGR_MCP_INLINE_MAX', '100000')
    source, dxf, receipt = (tmp_path / n for n in ('source.dwg', 'derived.dxf', 'receipt.json'))
    source.write_bytes(b'AC1032 synthetic source identity (not an AutoCAD conversion)')
    doc = ezdxf.new('R2018', units=4)
    doc.layouts.new('L03').add_text('Selected')
    doc.layouts.new('L99').add_text('Not selected')
    space = doc.modelspace()
    handles = [space.add_lwpolyline([(x, 0), (x+2000, 0), (x+2000, 1000), (x, 1000)],
                                     close=True).dxf.handle for x in (0, 3000)]
    doc.saveas(dxf)
    source_hash = sha(source)
    size = dxf.stat().st_size
    receipt.write_text(json.dumps({'receipt': 'dwg-to-dxf/1', 'status': 'pass', 'returncode': 0,
                                   'console_outcome': 'exited', 'source_sha256_after': source_hash,
                                   'source': {'sha256': source_hash},
                                   'copy': {'sha256': source_hash, 'sha256_after': source_hash},
                                   'dxf_bytes_observed': size, 'dxf': {'sha256': sha(dxf), 'bytes': size}}))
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
            assert {'agr_oks_source_intake', 'agr_source_intake'} <= {tool.name for tool in tools.tools}
            return await client.call_tool('agr_oks_source_intake', args)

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
    assert not result['derivative']['autodesk_launched'] and not result['passed']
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
                                         ('edited', 'sha256'), ('failed', 'not pass'),
                                         ('truncated', 'JSON'), ('duplicate', 'duplicate input'),
                                         ('mixed status', 'duplicate'), ('boolean exit', 'not pass')])
def test_refused_evidence(tmp_path, drawing, mode, reason, capsys):
    receipt_path = tmp_path / drawing['provenance']
    if mode == 'missing':
        receipt_path.unlink()
    if mode in ('stale', 'failed'):
        receipt = json.loads(receipt_path.read_text())
        if mode == 'stale':
            old_sha = '0' * 64
            receipt['source']['sha256'] = receipt['source_sha256_after'] = old_sha
            receipt['copy'] = {'sha256': old_sha, 'sha256_after': old_sha}
        else:
            receipt['status'] = 'fail'
        receipt_path.write_text(json.dumps(receipt))
    if mode == 'pending':
        drawing['approval_status'] = 'pending'
    if mode == 'truncated':
        receipt_path.write_text('{"status": "pass",')
    if mode == 'mixed status':
        receipt_path.write_text('{"status": "fail", ' + receipt_path.read_text()[1:])
    if mode == 'boolean exit':
        receipt_path.write_text(receipt_path.read_text().replace('"returncode": 0', '"returncode": false'))
    if mode == 'duplicate':
        drawing['provenance'] = drawing['dxf']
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


@pytest.mark.parametrize('case,reason', [('unmapped', 'unmapped layer'), ('extra_layer', 'not in the selected'),
                                        ('threshold', 'no plan contour'), ('unsupported', 'unsupported ARC')])
def test_bad_plan(tmp_path, drawing, case, reason, capsys):
    dxf = tmp_path / drawing['dxf']
    doc = ezdxf.readfile(dxf)
    space = doc.modelspace()
    if case == 'threshold':
        space[0].set_points([(0, 0), (1000, 0), (1000, 500), (0, 500)])  # exactly 0.5 m²
    if case == 'unsupported':
        drawing['handles'].append(space.add_arc((0, 0), 100, 0, 90).dxf.handle)
    doc.saveas(dxf)
    bind_dxf(tmp_path, drawing)
    layers = {'absent': 'wall'} if case == 'unmapped' else {'0': 'wall'}
    if case == 'extra_layer':
        layers['absent'] = 'wall'
    args = request(tmp_path, dict(drawing, route='plan', levels_m=[0, 3], origin_mm=[0, 0],
                                  frame_shift_m=[0, 0], contour_source='lines', layers=layers))
    rc, result = cli(args, capsys)
    assert rc != 0 and result['status'] == 'fail' and reason in result['reason']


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


def bind_dxf(tmp_path, drawing):
    dxf = tmp_path / drawing['dxf']
    drawing['dxf_sha256'] = sha(dxf)
    path = tmp_path / drawing['provenance']
    receipt = json.loads(path.read_text())
    receipt['dxf']['sha256'] = drawing['dxf_sha256']
    receipt['dxf']['bytes'] = receipt['dxf_bytes_observed'] = dxf.stat().st_size
    path.write_text(json.dumps(receipt))


def plan_request(tmp_path, drawing, **changes):
    data = dict(drawing, route='plan', levels_m=[0, 3], origin_mm=[0, 0], frame_shift_m=[0, 0],
                contour_source='lines', layers={'0': 'wall'})
    return request(tmp_path, dict(data, **changes))


def assert_refused_without_output(args, capsys, *reasons):
    out = Path(args['out'])
    scope = Path(args['request'])
    selection = json.loads(scope.read_text(encoding='utf-8'))
    inputs = [scope, *(scope.parent / selection[key] for key in ('source', 'dxf', 'provenance'))]
    before = {p: sha(p) for p in inputs}
    rc, failure = cli(args, capsys)
    assert rc != 0 and failure['status'] == 'fail', failure
    assert all(reason in failure['reason'] for reason in reasons), failure
    assert 'evidence' not in failure
    assert not out.exists()
    assert mcp(args) == failure
    assert not out.exists()
    assert {p: sha(p) for p in before} == before


@pytest.mark.parametrize('mode,reason', [('bulge', 'bulge'), ('tiny_bulge', 'bulge'),
                                         ('mirrored', 'extrusion'), ('tilted', 'extrusion')])
def test_unsupported_plan_frame(tmp_path, drawing, mode, reason, capsys):
    dxf = tmp_path / drawing['dxf']
    doc = ezdxf.readfile(dxf)
    bad, valid = doc.modelspace()
    if reason == 'bulge':
        bad.set_points([(1000, 0, 1 if mode == 'bulge' else -1e-12), (3000, 0, 0),
                        (3000, 1000, 0), (1000, 1000, 0)], format='xyb')
    else:
        bad.dxf.extrusion = (0, 0, -1) if mode == 'mirrored' else (0, 1, 1)
    # Separate the contours so the valid shape cannot hide an unsupported entity.
    valid.translate(3000, 0, 0)
    doc.saveas(dxf)
    bind_dxf(tmp_path, drawing)
    control = plan_request(tmp_path, drawing, handles=[valid.dxf.handle])
    rc, result = cli(control, capsys)
    assert rc == 0 and result['status'] == 'pass' and mcp(control) == result
    args = plan_request(tmp_path, drawing, handles=[valid.dxf.handle, bad.dxf.handle])
    assert_refused_without_output(dict(args, out=str(tmp_path / 'new.json')), capsys,
                                  f'handle {bad.dxf.handle}', reason)


@pytest.mark.parametrize('mode', ['transient', 'persistent'])
def test_dxf_snapshot(tmp_path, drawing, monkeypatch, mode, capsys):
    dxf = tmp_path / drawing['dxf']
    original = dxf.read_bytes()
    doc = ezdxf.readfile(dxf)
    # No handle, sheet, units or topology changes: only position differs.
    doc.modelspace()[0].translate(12000, 0, 0)
    variant = tmp_path / 'translated.dxf'
    doc.saveas(variant)
    replacement = variant.read_bytes()
    args = plan_request(tmp_path, drawing)
    rc, expected = cli(args, capsys)
    assert rc == 0 and mcp(args) == expected
    readfile, read = ezdxf.readfile, ezdxf.read
    swaps = []

    def swap(parse, *args, **kwargs):
        dxf.write_bytes(replacement)
        swaps.append(True)
        try:
            return parse(*args, **kwargs)
        finally:
            if mode == 'transient':
                dxf.write_bytes(original)

    monkeypatch.setattr(ezdxf, 'readfile', lambda *a, **kw: swap(readfile, *a, **kw))
    monkeypatch.setattr(ezdxf, 'read', lambda *a, **kw: swap(read, *a, **kw))
    for transport in ('cli', 'mcp'):
        out = tmp_path / f'{transport}.json'
        call = dict(args, out=str(out))
        if transport == 'cli':
            rc, result = cli(call, capsys)
            assert (rc == 0) == (result['status'] == 'pass')
        else:
            result = mcp(call)
        if mode == 'persistent':
            assert result['status'] == 'fail' and 'changed' in result['reason'] and not out.exists()
            assert dxf.read_bytes() == replacement
            dxf.write_bytes(original)  # reset fixture for the other transport
        elif result['status'] == 'pass':
            assert result == expected  # includes the contours, not just matching digests
            assert json.loads(out.read_text(encoding='utf-8')) == expected
        else:
            assert not out.exists()
    assert len(swaps) >= 2 and dxf.read_bytes() == original


def test_fresh_process(tmp_path, drawing):
    args = request(tmp_path, drawing)
    contract = (ROOT / 'docs/scenarios/oks-vpm/sources-dwg/CONTEXT.md').read_text(encoding='utf-8')
    command = re.search(r'`(uv run agr source-intake [^`]+)`', contract)
    assert command is not None
    out = tmp_path / 'intake.json'
    bindings = {'$INTAKE_REQUEST': args['request'], '$APPROVED_SHA': args['sha256'], '$NEW_INTAKE_JSON': str(out)}
    flags = [bindings.get(arg, arg) for arg in shlex.split(command[1])]
    proc = subprocess.run(flags, cwd=ROOT, capture_output=True,
                          text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    evidence = json.loads(proc.stdout)
    assert json.loads(out.read_text(encoding='utf-8')) == evidence
    assert evidence['evidence']['model_entities'] == 1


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
    refused = mcp(args)
    assert refused['status'] == 'fail' and 'disabled over MCP' in refused['reason']
    assert not Path(args['out']).exists()


@pytest.mark.parametrize('mode', [
    'producer', 'timeout', 'missing_after', 'missing_outcome', 'legacy',
    'copy_before', 'copy_after', 'legacy_copy_after', 'missing_copy',
    'observed_zero', 'observed_missing', 'observed_bool', 'observed_float',
    'observed_nan', 'observed_inf', 'observed_mismatch', 'wrong_sizes', 'float_recorded_size',
])
def test_conversion_handoff(tmp_path, drawing, monkeypatch, mode, capsys):
    from tools.methods.body import dwg_to_dxf

    console = tmp_path / 'synthetic.exe'
    console.touch()
    out = tmp_path / 'conversion'
    original = tmp_path / drawing['source']
    before = sha(original)

    def console_fixture(command, timeout, workdir):
        assert Path(command[2]).parent == workdir and Path(command[2]) != original
        assert sha(Path(command[2])) == before
        (workdir / 'derivative.dxf').write_bytes((tmp_path / drawing['dxf']).read_bytes())
        return SimpleNamespace(returncode=0, stdout=b'', stderr=b'')

    monkeypatch.setattr(dwg_to_dxf, 'DEFAULT_ACCORECONSOLE', console)
    monkeypatch.setattr(dwg_to_dxf, '_run_console', console_fixture)
    fields = ('source', 'source_sha256', 'approval_ref', 'approval_status')
    data = {key: drawing[key] for key in fields}
    args = dict(request(tmp_path, dict(data, route='convert')), out=str(out))
    rc, result = cli(args, capsys)
    assert rc == 0 and result['status'] == 'pass' and not result['passed']
    receipt = Path(result['provenance_path'])
    receipt_before = sha(receipt)
    assert cli(args, capsys)[0] != 0  # no replacement of accepted conversion output
    drawing.update(dxf=str(out / 'derivative.dxf'), provenance=str(receipt))
    if mode != 'producer':
        changed = json.loads(receipt.read_text(encoding='utf-8'))
        reason = 'console_outcome'
        if mode == 'timeout':
            changed['console_outcome'] = 'timeout'
        elif mode == 'missing_after':
            del changed['source_sha256_after']
            reason = 'source_sha256_after'
        elif mode in ('missing_outcome', 'legacy', 'legacy_copy_after'):
            del changed['console_outcome']
        if mode in ('legacy', 'legacy_copy_after'):
            for key in ('timeout_s', 'console_elapsed_s', 'dxf_bytes_observed'):
                del changed[key]
        if mode in ('copy_before', 'copy_after', 'legacy_copy_after'):
            field = 'sha256' if mode == 'copy_before' else 'sha256_after'
            changed['copy'][field] = '0' * 64
            reason = f'copy.{field}'
        elif mode == 'missing_copy':
            del changed['copy']
            reason = 'copy'
        elif mode.startswith('observed_'):
            reason = 'dxf_bytes_observed'
            size = changed[reason]
            if mode == 'observed_missing':
                del changed[reason]
            else:
                changed[reason] = {
                    'observed_zero': 0, 'observed_bool': True, 'observed_float': float(size),
                    'observed_nan': float('nan'), 'observed_inf': float('inf'), 'observed_mismatch': size + 1,
                }[mode]
        elif mode == 'wrong_sizes':
            changed['dxf']['bytes'] = changed['dxf_bytes_observed'] = changed['dxf']['bytes'] + 1
            reason = 'dxf_bytes_observed'
        elif mode == 'float_recorded_size':
            changed['dxf']['bytes'] = float(changed['dxf']['bytes'])
            reason = 'dxf.bytes'
        changed_path = tmp_path / 'version.json'
        changed_path.write_text(json.dumps(changed), encoding='utf-8')
        drawing['provenance'] = str(changed_path)
        if mode != 'legacy':
            assert_refused_without_output(dict(request(tmp_path, drawing), out=str(tmp_path / 'new.json')),
                                          capsys, reason)
            assert sha(original) == before and sha(receipt) == receipt_before
            return
    rc, evidence = cli(request(tmp_path, drawing), capsys)
    assert rc == 0 and evidence['evidence']['model_entities'] == 1
    assert evidence['derivative']['provenance']['format'] == (
        'legacy-pre-console-metadata' if mode == 'legacy' else 'console-outcome')
    assert mcp(request(tmp_path, drawing)) == evidence
    assert sha(original) == before and sha(receipt) == receipt_before
