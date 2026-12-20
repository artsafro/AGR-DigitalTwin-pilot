"""new-case: public floor assembly transport, evidence and copy-only regression tests."""
import hashlib
import itertools
import json
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from dt_ai.core.blender_runner import blender_executable, run_blender
from test_agr_mcp import isolated, run_calls  # noqa: F401 - isolated audit, journal and locks

TOOL = 'agr_floor_assembly'
# #2276: these MCP calls are non-read-only, so the server admits them only with Gate 1 evidence.
pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")
ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


def stdio_call(scope):
    from list_tools_stdio import command

    async def call():
        params = StdioServerParameters(command=command(), env=os.environ.copy())
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                # In particular, the DCC subprocess must not read this live request pipe.
                with anyio.fail_after(30):
                    return await client.call_tool(TOOL, scope)

    return anyio.run(call)


def invoke(tmp_path, front, scope):
    scope = {k: str(v) if isinstance(v, Path) else v for k, v in scope.items()}
    if front == 'cli':
        scripts = Path(sysconfig.get_path('scripts'))
        cli = scripts / 'agr.exe' if (scripts / 'agr.exe').exists() else scripts / 'agr'
        request = write(tmp_path / 'request.json', scope)
        call = subprocess.run([str(cli), 'floor-assembly', str(request)], cwd=tmp_path,
                              capture_output=True, text=True, check=False)
        assert call.stdout, call.stderr
        result = json.loads(call.stdout)
        assert (call.returncode == 0) is (result['status'] == 'pass')
    else:
        if front == 'stdio':
            call = stdio_call(scope)
        else:
            listed, (call,) = run_calls([(TOOL, scope)])
            assert TOOL in listed
        envelope = call.structuredContent
        if call.isError:
            return {'status': 'error', 'reason': envelope['error']}
        result = envelope['result']
        assert envelope['status'] == result['status']
    assert result['schema'] == 'agr-floor-assembly/1'
    assert result['assembly_accepted'] is result['serial_placement_allowed'] is False
    return result


@pytest.mark.parametrize('front', ['cli', 'mcp'])
def test_operator_refusal(tmp_path, front):
    scopes = [dict(operation=op) for op in ('repeat', 'capsules', 'roof')]
    # None of these previous stage outputs is a supported production authorization,
    # even if an external adapter adds a truthy serial-placement flag.
    scopes += [dict(operation='repeat', evidence=write(tmp_path / f'{i}.json',
                     dict(schema=schema, status=status, serial_placement_allowed=True)))
               for i, (schema, status) in enumerate(itertools.product(
                   ['agr-window-samples/1', 'agr-stage-review-decision/2'],
                   ['awaiting_decision', 'partial_accept', 'needs_drawing']))]
    for scope in scopes:
        result = invoke(tmp_path, front, scope)
        assert result['status'] != 'pass'
        if 'evidence' not in scope:
            assert result['code'] == 'needs_human'
            assert 'D231' in result['reason']


def inputs(tmp_path):
    scene = tmp_path / 'source.blend'
    scene.write_bytes(b'source sentinel')
    plan = write(tmp_path / 'plan.json', {'rings': [{'xy': [[-2, -2], [2, -2], [2, 0], [-2, 0]]}]})
    scope = write(tmp_path / 'scope.json', dict(source_sha256=sha(scene), plan_sha256=sha(plan),
                  strips=['strip'], cladding=['wall'], context=['wall']))
    return dict(operation='decor-measure', source=scene, plan=plan, scope=scope, out=tmp_path / 'v002')


@pytest.mark.parametrize('front', ['cli', 'mcp'])
@pytest.mark.parametrize('fault', ['empty', 'unsupported', 'missing', 'stale', 'duplicate', 'alias', 'inside',
                                   'occupied', 'nan', 'inf', 'apply_first', 'stale_report', 'stale_approval',
                                   'truncated_report'])
def test_refuses_before_write(tmp_path, front, fault):
    args = inputs(tmp_path)
    source, plan, scope, out = (args[key] for key in ('source', 'plan', 'scope', 'out'))
    extra = []
    if fault == 'empty':
        args = {}
    elif fault == 'unsupported':
        args['operation'] = 'guess-placement'
    elif fault == 'missing':
        args['scope'] = tmp_path / 'missing.json'
    elif fault == 'stale':
        plan.write_bytes(plan.read_bytes() + b' ')
    elif fault == 'duplicate':
        alias = tmp_path / 'alias.json'
        alias.hardlink_to(plan)
        args['scope'] = alias
        extra.append(alias)
    elif fault == 'alias':
        args['out'] = source.parent / '.' / source.name
    elif fault == 'inside':
        args['out'] = source / 'out'
    elif fault == 'occupied':
        out.mkdir()
        extra.append(write(out / 'sections.json', {'keep': True}))
    elif fault in ('nan', 'inf'):
        write(plan, {'rings': [{'xy': [[0, float(fault)], [1, 1], [2, 1]]}]})
        write(scope, dict(json.loads(scope.read_bytes()), plan_sha256=sha(plan)))
    else:
        body = tmp_path / 'accepted.blend'
        body.write_bytes(b'accepted sentinel')
        report = tmp_path / 'sections.json'
        if fault != 'apply_first':
            rows = [dict(id='strip', reason='detached', sections=[dict(
                reason='measured', projection_mm=80, air_gap_mm=27,
                support=dict(normal_xy=[0, 1], plane_m=0))])]
            if fault == 'truncated_report':
                write(scope, dict(json.loads(scope.read_bytes()), strips=['strip', 'other']))
                rows.append(dict(id='other', reason='detached'))
            write(report, dict(schema='agr-decor-sections/1', source_sha256=sha(source),
                               plan_sha256=sha(plan), scope_sha256=sha(scope), context_ids=['wall'],
                               strips=rows))
            extra.append(report)
        decision = write(tmp_path / 'decision.json', dict(reference='fixture', body_sha256=sha(body),
                         report_sha256=sha(report) if report.exists() else '0' * 64,
                         approved_ids=['strip'], deferred_ids=[]))
        extra += [body, decision]
        if fault == 'stale_report':
            updated = write(plan, {'rings': [{'xy': [[0, 0], [1, 1], [2, 0]]}]})
            write(scope, dict(json.loads(scope.read_bytes()), plan_sha256=sha(updated)))
        elif fault == 'stale_approval':
            body.write_bytes(b'body changed')
        args.update(operation='decor-apply', body=body, report=report, decision=decision)
    before = {p: sha(p) for p in [source, scope, plan, *extra]}
    result = invoke(tmp_path, front, args)
    assert result['status'] in ('fail', 'error')
    expected = {'stale_report': 'Stale DEC-06 report', 'stale_approval': 'not bound to this report and accepted body',
                'truncated_report': 'sections'}
    if fault in expected:
        assert expected[fault] in result['reason']
    assert {p: sha(p) for p in before} == before
    assert out.exists() is (fault == 'occupied')


@pytest.mark.parametrize('front', ['cli', 'mcp'])
def test_dcc_missing(tmp_path, front, monkeypatch):
    monkeypatch.setenv('TWINQA_BLENDER', str(tmp_path / 'nonexistent-blender.exe'))
    result = invoke(tmp_path, front, inputs(tmp_path))
    assert result['status'] == 'fail'
    assert result['code'] == 'dcc_failure'


@pytest.fixture
def native(tmp_path):
    if not Path(blender_executable()).is_file():
        pytest.skip('Pinned Blender is unavailable')
    args = inputs(tmp_path)
    body = tmp_path / 'accepted.blend'
    script = tmp_path / 'fixture.py'
    script.write_text('''import bpy, sys
out, body, mixed, profile = sys.argv[-4:]
bpy.ops.wm.read_factory_settings(use_empty=True)
def box(name, bounds):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.name = name
    obj.location = [(a + b) / 2 for a, b in bounds]
    obj.dimensions = [b - a for a, b in bounds]
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
box('wall', [(-2, 2), (-.2, 0), (0, 2)])
if profile == 'alternate-body':
    box('extra', [(4, 5), (-2, -1), (0, 2)])
bpy.ops.wm.save_as_mainfile(filepath=body)
if profile == 'split':
    bpy.data.objects.remove(bpy.data.objects['wall'], do_unlink=True)
    box('lower', [(-2, 2), (-.2, 0), (0, 1)])
    box('wall', [(-2, 2), (-.2, .027), (1, 2)])
    bpy.data.objects['lower'].select_set(True)
    bpy.ops.object.join()
box('strip', [(-.025, .025), (0 if profile == 'touching' else .027, .08), (0, 2)])
if mixed == 'yes':
    box('edge', [(.975, 1.025), (0, .05), (0, 2)])
bpy.ops.wm.save_as_mainfile(filepath=out)
''', encoding='utf-8')

    def make(mixed=False, profile='detached'):
        run_blender(script, [args['source'], body, 'yes' if mixed else 'no', profile], outputs=[args['source'], body],
                    log_path=tmp_path / 'fixture.log')
        write(args['scope'], dict(json.loads(args['scope'].read_bytes()), source_sha256=sha(args['source']),
                                  strips=['strip', 'edge'] if mixed else ['strip']))
        return args, body

    return make


@pytest.mark.parametrize(('front', 'mixed'), [('cli', False), ('cli', True), ('mcp', False), ('mcp', True),
                                             ('stdio', False)])
def test_native_measure(tmp_path, front, native, mixed):
    args, _ = native(mixed)
    before = {p: sha(p) for p in (args['source'], args['scope'], args['plan'])}
    result = invoke(tmp_path, front, args)
    assert result['status'] == ('fail' if mixed else 'pass'), result
    report = args['out'] / 'sections.json'
    rows = {r['id']: r['reason'] for r in json.loads(report.read_bytes())['strips']}
    assert rows == (dict(strip='detached', edge='threshold_review') if mixed else dict(strip='detached'))
    digest = sha(report)
    assert result['artifact']['sha256'] == digest
    assert invoke(tmp_path, front, args)['status'] == 'fail'
    assert sha(report) == digest
    assert {p: sha(p) for p in before} == before


@pytest.fixture
def admitted_decor(admitted_writer_native, monkeypatch):
    """#2276: the Blender apply re-checks Gate 1 from its own checkout, so launch it from the admitted copy."""
    from agr_mcp.tools import _load
    from tools.methods.body import decor_command as cli

    copy, binding = admitted_writer_native
    script = copy('tools/methods/body/decor_blender.py')
    copy('tools/blender/stage2_review.py')  # the script's only repository import
    for key, value in binding.items():
        monkeypatch.setenv(key, value)
    for module in (cli, _load('floor_assembly', 'tools/methods/body/decor_command.py')):
        monkeypatch.setattr(module, 'NATIVE', script)
    return cli


def invoke_admitted(tmp_path, front, scope, cli, capsys):
    # The patched launch seam lives in this process, so the CLI front calls the same `agr floor-assembly` main.
    if front != 'cli':
        return invoke(tmp_path, front, scope)
    req = write(tmp_path / 'admitted.json', {k: str(v) if isinstance(v, Path) else v for k, v in scope.items()})
    exitcode = cli.floor_assembly_main([str(req)])
    result = json.loads(capsys.readouterr().out)
    assert (exitcode == 0) is (result['status'] == 'pass')
    return result


@pytest.mark.parametrize('front', ['cli', 'mcp'])
def test_native_apply_pending(tmp_path, front, native, admitted_decor, capsys):
    args, body = native(mixed=True)
    assert invoke(tmp_path, front, args)['code'] == 'unresolved_decor'
    report = args['out'] / 'sections.json'
    decision = write(tmp_path / 'approval.json', dict(reference='synthetic-test-only', body_sha256=sha(body),
                     report_sha256=sha(report), approved_ids=['strip'], deferred_ids=['edge']))
    args.update(operation='decor-apply', body=body, report=report, decision=decision, out=tmp_path / 'v003')
    before = {p: sha(p) for p in (args['source'], args['scope'], args['plan'], body, decision, report)}
    result = invoke_admitted(tmp_path, front, args, admitted_decor, capsys)
    assert result['status'] == 'fail' and result['code'] == 'awaiting_visual_review', result
    receipt = json.loads((args['out'] / 'receipt.json').read_bytes())
    assert result['artifact']['sha256'] == sha(args['out'] / 'receipt.json')
    assert receipt['approved_ids'] == ['strip'] and receipt['deferred_ids'] == ['edge']
    assert receipt['full_facade_accepted'] is False
    assert all(sha(args['out'] / name) == digest for name, digest in receipt['files'].items())
    assert {p: sha(p) for p in before} == before


def apply_scope(tmp_path, args, body, report):
    decision = write(tmp_path / 'approval.json', dict(reference='synthetic-test-only', body_sha256=sha(body),
                     report_sha256=sha(report), approved_ids=['strip'], deferred_ids=[]))
    return dict(args, operation='decor-apply', body=body, report=report, decision=decision, out=tmp_path / 'apply')


@pytest.mark.parametrize('front', ['cli', 'mcp'])
def test_native_apply_rejects_missing_section(tmp_path, front, native):
    from tools.methods.body.decor_sections import summarize

    args, body = native(profile='split')
    assert invoke(tmp_path, front, args)['code'] == 'unresolved_decor'
    full = json.loads((args['out'] / 'sections.json').read_bytes())
    row, = full['strips']
    lower, upper = row['sections']
    assert lower['air_gap_mm'] > 26 and abs(upper['air_gap_mm']) < .001
    assert row['reason'] == 'vertical_support_change'
    row.update(sections=[lower], reason='detached')
    report = write(tmp_path / 'truncated.json', dict(full, **summarize([row])))
    scope = apply_scope(tmp_path, args, body, report)
    before = {p: sha(p) for k, p in scope.items() if k not in ('out', 'operation')}
    result = invoke(tmp_path, front, scope)
    assert result['code'] == 'invalid_evidence' and 'strip' in result['reason'], result
    assert not scope['out'].exists()
    assert {p: sha(p) for p in before} == before


def invoke_at_native_boundary(tmp_path, front, scope, monkeypatch, capsys, substitutions, at):
    # Patch only the launch seam, not geometry or the CLI/MCP's request handling.
    from agr_mcp.tools import _load
    from tools.methods.body import decor_command as cli

    module = cli if front == 'cli' else _load('floor_assembly', 'tools/methods/body/decor_command.py')
    opened = []

    def launch(script, args, **kwargs):
        if args[0] != at:
            return run_blender(script, args, **kwargs)
        opened.append(True)
        original = {path: path.read_bytes() for path in substitutions}
        try:
            for path, alternate in substitutions.items():
                path.write_bytes(alternate)
            return run_blender(script, args, **kwargs)
        finally:
            for path, data in original.items():
                path.write_bytes(data)

    monkeypatch.setattr(module, 'run_blender', launch)
    if front == 'cli':
        req = write(tmp_path / 'swapped.json', {k: str(v) for k, v in scope.items()})
        exitcode = cli.floor_assembly_main([str(req)])
        result = json.loads(capsys.readouterr().out)
        assert (exitcode == 0) is (result['status'] == 'pass')
    else:
        result = invoke(tmp_path, front, scope)
    assert opened == [True]
    return result


@pytest.mark.parametrize('front', ['cli', 'mcp'])
def test_native_source_swap(tmp_path, front, native, monkeypatch, capsys):
    args, _ = native()
    alternate = args['source'].read_bytes()
    args, _ = native(profile='touching')
    assert invoke(tmp_path, front, args)['code'] == 'unresolved_decor'
    control = json.loads((args['out'] / 'sections.json').read_bytes())
    args = dict(args, out=tmp_path / 'swapped')
    before = {args[k]: sha(args[k]) for k in ('source', 'scope', 'plan')}
    result = invoke_at_native_boundary(tmp_path, front, args, monkeypatch, capsys,
                                       {args['source']: alternate}, 'extract')
    assert result['code'] == 'unresolved_decor', result
    assert json.loads((args['out'] / 'sections.json').read_bytes()) == control
    assert {p: sha(p) for p in before} == before


@pytest.mark.parametrize('front', ['cli', 'mcp'])
def test_native_apply_swaps(tmp_path, front, native, admitted_decor, monkeypatch, capsys):
    _, body = native(profile='alternate-body')
    alternate = body.read_bytes()
    args, body = native()
    assert invoke(tmp_path, front, args)['code'] == 'measured'
    scope = apply_scope(tmp_path, args, body, args['out'] / 'sections.json')
    before = {p: sha(p) for k, p in scope.items() if k not in ('out', 'operation')}
    result = invoke_at_native_boundary(tmp_path, front, scope, monkeypatch, capsys, {body: alternate}, 'apply')
    assert result['code'] == 'awaiting_visual_review', result
    assert json.loads((scope['out'] / 'readback.json').read_bytes())['base_meshes'] == ['wall']
    assert {p: sha(p) for p in before} == before


def test_midrun_change(tmp_path, monkeypatch):
    from importlib import import_module

    decor_command = import_module('tools.methods.body.decor_command')

    args = inputs(tmp_path)

    def changed(source, scope, plan, out, blender):
        out.mkdir()
        write(out / 'sections.json', dict(schema=decor_command.REPORT, strips=[dict(id='strip', reason='detached')]))
        source.write_bytes(b'replaced by another process')

    # The fake measurement never launches a DCC. Isolate its executable preflight too.
    monkeypatch.setattr(decor_command, 'blender_executable', lambda: sys.executable)
    monkeypatch.setattr(decor_command, 'measure_scene', changed)
    result = decor_command.run_floor_assembly({k: str(v) for k, v in args.items()})
    assert result['status'] == 'fail'
    assert 'changed during the run' in result['reason']


def test_contract_routes_floor_assembly():
    contracts = json.loads((ROOT / 'docs/scenarios/scenarios.json').read_bytes())
    cell = next(c for c in contracts['cells'] if c['id'] == 'oks-vpm')
    stage = next(s for s in cell['stage_contracts'] if s['id'] == 'floor-assembly')
    assert stage['gap'] is None
    generated = (ROOT / 'docs/scenarios/oks-vpm/floor-assembly/CONTEXT.md').read_text(encoding='utf-8')
    assert 'agr floor-assembly' in generated and 'agr_floor_assembly' in generated and 'D231' in generated
