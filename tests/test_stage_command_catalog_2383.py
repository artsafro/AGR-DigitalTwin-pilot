"""new-case: exercise the generated scenario command inventory as a consumer."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from test_body_chain_2286 import admission, step0  # noqa: F401 (shared synthetic fixtures)
from test_source_intake_2371 import drawing  # noqa: F401 (shared synthetic fixture)
from test_stage_sheet_2284 import staged_bootstrap  # noqa: F401 (shared synthetic fixture)
from test_scene_prepare_1867 import SYNTH_FBX_SCRIPT, box, synthetic_dump
from test_window_samples_2288 import native_packet  # noqa: F401 (shared synthetic fixture)
from tools.state.stage_command_catalog import ISSUES, REPO, TRACKER, build, read_json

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
    registry = json.loads(REGISTRY.read_bytes())['cells']
    catalog = json.loads(first.stdout)
    assert catalog['version'] == 1
    assert [s['id'] for s in catalog['scenarios']] == [s['id'] for s in registry]
    skeletons = read_json(SKELETONS)
    for entry, source in zip(catalog['scenarios'], registry, strict=True):
        if 'stage_contracts' not in source and source['id'] != 'oks-npm-lite':
            layout = skeletons['cells'][entry['id']]
            assert entry['status'] == 'planned'
            assert [s['id'] for s in entry['stages']] == layout['stages']
            assert entry['trail'] == layout['trail'] and (ROOT / entry['trail']).is_file()
            assert entry['config_keys'] == layout['config_keys']
            assert entry['prerequisites'][0]['id'] == 'passport'
            assert (ROOT / entry['decisions']).is_file()
            for row in entry['stages']:
                spec = skeletons['stages'][row['id']]
                assert row['status'] == ('blocked' if spec['gap'] else 'operator')
                assert row['reason'] and row['question']
                assert row['optional'] == spec.get('optional', False)
                assert all(catalog['commands'][cmd]['access'] == 'operator' for cmd in row['commands'])
                assert all(catalog['commands'][cmd]['access'] == 'agent' for cmd in row.get('advisories', []))
                if spec['gap']:
                    assert not row['commands'] and row['reason'] == spec['gap']
            continue
        assert [s['id'] for s in entry['stages']] == [s['id'] for s in source.get('stage_contracts', [])]
        if entry['stages']:
            assert entry['status'] == 'contracted'
            for row, contract in zip(entry['stages'], source['stage_contracts'], strict=True):
                if contract['gap'] is None:
                    assert row['status'] == 'available' and row['commands'] and 'issue_url' not in row
                else:
                    command, issue = contract['gap'].rsplit(' (#', 1)
                    assert row['status'] == 'missing' and row['missing_command'] == command
                    assert row['issue_url'] == ISSUES + issue.removesuffix(')')
        else:
            assert entry['status'] == 'frozen' and entry['id'] == 'oks-npm-lite'
    assert set(catalog['commands']) == set(CLI_CASES)


BINDINGS = CATALOG.with_name('stage-command-bindings.json')
PLANS = CATALOG.with_name('stage-plan-bindings.json')
SKELETONS = ROOT / 'docs/agents/skeletons.json'
TREES = SKELETONS.with_name('decision-trees.json')


def test_planned_routes_preserve_gates_and_scope():
    catalog = read_json(CATALOG)
    routes = {s['id']: s for s in catalog['scenarios'] if s['status'] == 'planned'}
    assert len(routes) == 7
    assert routes['sintez-fix']['activation'] == 'artem-request-only'
    assert routes['sintez-fix']['prerequisites'][-1]['id'] == 'request'
    for key in ('ground-npm', 'ground-vpm'):
        assert routes[key]['prerequisites'][-1]['id'] == 'site-gate1'
        rows = {row['id']: row for row in routes[key]['stages']}
        assert not rows['master-qa']['commands']  # OKS only
        assert 'guidance' not in rows['quads']  # legacy replay is not a new-site command
        if key == 'ground-vpm':
            assert not rows['ucx-ground']['commands'] and not rows['validate']['commands']
            assert rows['validate']['question'] == 'Is the site package valid?'
        else:
            assert rows['validate']['advisories'] == ['ground-repair-check']
            assert rows['validate']['commands'] == ['validate-site-npm']
            schema = catalog['commands']['validate-site-npm']['input_schema']
            assert 'site_layout' in schema['required'] and 'npm_atlas' not in schema['properties']
    assert routes['npm-to-vpm']['stages'][0]['commands'] == ['npm-ids']
    assert routes['maf-npm-to-vpm']['stages'][0]['advisories'] == ['maf-plan', 'stage-study']


@pytest.mark.parametrize(('fault', 'reason'), [
    ('duplicate', 'duplicate skeleton stage'), ('missing-plan', 'missing stage plan'),
    ('stale', 'unknown skeleton stages'), ('human-stop', 'gap cannot have an operator command'),
    ('advisory-writer', 'unsafe advisory command'), ('agent', 'invalid operator access'),
    ('auxiliary', 'invalid auxiliary command'), ('site-gate', 'missing site-gate1'),
    ('activation', 'missing explicit request'), ('decision', 'stale decision node'),
    ('repair-write', 'operator-only repair output'),
])
def test_unsafe_plan_refused(fault, reason):
    plans, skeletons, trees = read_json(PLANS), read_json(SKELETONS), read_json(TREES)
    bindings = read_json(BINDINGS)
    route = plans['routes']['ground-npm']
    match fault:
        case 'duplicate':
            skeletons['cells']['ground-npm']['stages'].append('quads')
        case 'missing-plan':
            del plans['routes']['library-publish']
        case 'stale':
            route['master'] = {'commands': ['checker']}
        case 'human-stop':
            route['quads'] = {'commands': ['checker']}
        case 'advisory-writer':
            route['validate']['advisories'] = ['ucx']
        case 'agent':
            route['validate']['commands'] = ['ucx']
        case 'auxiliary':
            bindings['auxiliary'].append('stage-decision')
        case 'site-gate':
            trees['cells']['ground-vpm']['pre'].clear()
        case 'activation':
            del skeletons['cells']['sintez-fix']['activation']
        case 'repair-write':
            bindings['commands']['ground-repair-check']['bindings'][-1]['option'] = '--out'
        case 'decision':
            trees['stages']['quads']['gap'] = False
    with pytest.raises(ValueError, match=reason):
        build(read_json(REGISTRY), bindings, plans=plans, skeletons=skeletons, trees=trees)


def test_check_refuses_stale_catalog(tmp_path):
    tool = tmp_path / 'tools/state' / TOOL.name
    tool.parent.mkdir(parents=True)
    shutil.copyfile(TOOL, tool)
    docs = tmp_path / 'docs/scenarios'
    docs.mkdir(parents=True)
    for path in (REGISTRY, BINDINGS, PLANS):
        shutil.copyfile(path, docs / path.name)
    (docs.parent / 'agents').mkdir()
    for path in (SKELETONS, TREES):
        shutil.copyfile(path, docs.parent / 'agents' / path.name)
    target = docs / CATALOG.name
    original = CATALOG.read_bytes()
    for contents, exit_code in [(original, 0), (original + b'\n', 1), (original, 0)]:
        target.write_bytes(contents)
        before = {p.name: p.read_bytes() for p in docs.iterdir()}
        result = subprocess.run([sys.executable, str(tool), '--check'], cwd=tmp_path,
                                capture_output=True, timeout=30)
        assert result.returncode == exit_code, result.stderr
        assert {p.name: p.read_bytes() for p in docs.iterdir()} == before
    target.unlink()
    os.link(docs / REGISTRY.name, target)
    assert subprocess.run([sys.executable, str(tool), '--check'], cwd=tmp_path,
                          capture_output=True, timeout=30).returncode == 1
    assert target.samefile(docs / REGISTRY.name)
    assert target.read_bytes() == REGISTRY.read_bytes()


@pytest.mark.parametrize(('fault', 'message'), [
    ('unknown-stage', 'no command binding and no gap issue'), ('duplicate-stage', 'duplicate stage'),
    ('empty-stage-source', 'empty stage_contracts'), ('frozen-stage', 'oks-npm-lite'),
    ('duplicate-issue', 'reused gap'), ('partial-gap', 'invalid command gap'),
    ('unknown-access', 'invalid access'), ('missing-access', 'command fields'),
    ('forged-operator', 'operator access'), ('forged-access', 'stage-decision access'), ('forged-export-access', 'delivery-export access'),
    ('stale-binding', 'bindings for unknown stages'),
    ('unknown-command', 'unknown command bogus'), ('bad-result-path', 'invalid result relative_path'),
    ('unknown-result-code', 'invalid result codes'),
])
def test_invalid_source(fault, message):
    registry, bindings = read_json(REGISTRY), read_json(BINDINGS)
    cell = next(s for s in registry['cells'] if s['id'] == 'oks-vpm')
    stages = cell['stage_contracts']
    commands = bindings['commands']
    match fault:
        case 'unknown-stage':
            stages.append({'id': 'new-stage', 'gap': None})
        case 'duplicate-stage':
            stages.append(stages[0])
        case 'empty-stage-source':
            stages.clear()
        case 'frozen-stage':
            next(s for s in registry['cells'] if s['id'] == 'oks-npm-lite')['stage_contracts'] = stages
        case 'duplicate-issue':
            # #2423: oks-vpm has no live gap left; reuse one synthetic gap on two new stages.
            stages += [{'id': 'new-stage', 'gap': 'agr absent (#9001)'}, {'id': 'new-stage-2', 'gap': 'agr absent (#9001)'}]
        case 'partial-gap':
            stages.append({'id': 'new-stage', 'gap': 'agr absent (#001)'})
        case 'unknown-access':
            commands['inspect']['access'] = 'public'
        case 'missing-access':
            del commands['inspect']['access']
        case 'forged-operator':
            commands['package-npm']['access'] = 'agent'
        case 'forged-access':
            commands['stage-decision']['access'] = 'agent'
        case 'forged-export-access':
            # #2423: the CLI never exits 0 (the Max export is human); an agent tool could only ever fail.
            commands['delivery-export']['access'] = 'agent'
        case 'stale-binding':
            bindings['stages']['oks-vpm']['deleted'] = ['inspect']
        case 'unknown-command':
            bindings['stages']['oks-vpm']['inspect'].append('bogus')
        case 'bad-result-path':
            commands['scene-prepare']['result']['relative_path'] = '../scenarios.json'
        case 'unknown-result-code':
            commands['ucx']['result']['codes'].append(255)
    with pytest.raises(ValueError, match=message):
        build(registry, bindings)


@pytest.mark.parametrize('bad', [b'{"a": 1,"a": 2}', b'{"a": NaN}', b'{"a": Infinity}', b''])
def test_invalid_json(tmp_path, bad):
    source = tmp_path / 'source.json'
    source.write_bytes(bad)
    with pytest.raises(ValueError):
        read_json(source)


def _write(path, payload):
    path.write_text(json.dumps(payload), encoding='utf-8')
    return path


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


CLI_CASES = {
    'derive-npm': 'npm-operator', 'package-npm': 'npm-operator', 'validate-npm': 'npm-operator',
    'checker': 'npm-operator', 'validate-site-npm': 'npm-operator',
    'npm-ids': 'plan-tools', 'maf-plan': 'plan-tools',
    'scenario-plan': 'advisory', 'ground-repair-check': 'advisory',
    'stage-study': 'advisory', 'twin-review': 'advisory',
    'inspect': 'offline', 'stage-sheet': 'offline', 'stage-decision': 'offline', 'gate1-check': 'offline',
    'scene-prepare': 'source', 'ucx': 'source',
    'scene-apply-decision': 'body-chain', 'body-plan': 'body-chain', 'body': 'body-chain', 'body-sheet': 'body-chain',
    'window-samples': 'windows', 'source-intake': 'drawing', 'stage-bootstrap': 'bootstrap', 'master-qa': 'master',
    'delivery-export': 'master',
    'mesh-quality': 'oks-vpm-refusal', 'floor-assembly': 'oks-vpm-refusal', 'material-ids': 'oks-vpm-refusal',
    'texture-schedule': 'oks-vpm-refusal', 'vpm-uv': 'oks-vpm-refusal', 'vpm-udim': 'oks-vpm-refusal',
    'export-readback': 'oks-vpm-refusal',
}


@pytest.mark.parametrize('case', sorted(set(CLI_CASES.values())))
def test_catalog_cli(tmp_path, case, request):
    if case == 'body-chain':
        request.getfixturevalue('native_writer')
    # Read the checked-in artifact. Neither CLI nor output is mocked.
    commands = read_json(CATALOG)['commands']
    invoked = set()
    exe = Path(sysconfig.get_path('scripts')) / ('agr.exe' if os.name == 'nt' else 'agr')
    env = {**os.environ, 'PYTHONUTF8': '1'}

    def run(argv):
        return subprocess.run([str(exe), *argv], cwd=tmp_path, env=env, timeout=180,
                              capture_output=True, encoding='utf-8', errors='replace')

    def call(key, code=0, **params) -> Any:
        command = commands[key]
        values = {name: str(value) if isinstance(value, Path) else value for name, value in params.items()}
        Draft202012Validator(command['input_schema']).validate(values)
        argv = command['argv'][1:]
        if key not in invoked:
            help_result = run([*argv, '--help'])
            assert help_result.returncode == 0 and argv[-1] in help_result.stdout.lower().replace('_', '-'), help_result
        args = list(argv)
        for binding in command['bindings']:
            param = binding['parameter']
            if param not in values:
                continue
            value = values[param]
            option = [binding['option']] if 'option' in binding else []
            kind = binding.get('kind', 'value')
            if kind == 'flag':
                args.extend(option if value else [])
            elif kind == 'repeat':
                for item in value:
                    args.extend([*option, str(item)])
            else:
                args.extend([*option, str(value)])
        result = command['result']
        path = None
        if result['channel'] == 'json_file' and code in result['codes']:
            base = Path(values[result['parameter']])
            path = base / result['relative_path'] if 'relative_path' in result else base.with_name(base.name + result['suffix'])
            assert not path.exists(), path
        proc = run(args)
        assert proc.returncode == code, (key, proc.returncode, proc.stdout[-3000:], proc.stderr[-3000:])
        assert str(code) in command['exit_codes']
        if code not in result['codes']:
            return proc
        payload = read_json(path) if path else json.loads(proc.stdout)
        Draft202012Validator(result['schema']).validate(payload)
        invoked.add(key)
        return payload

    if case == 'npm-operator':
        from dt_ai.cli.core_mcp import load_commands

        exposed = load_commands(CATALOG)
        for key, category in CLI_CASES.items():
            if category == case:
                assert commands[key]['access'] == 'operator' and commands[key]['mcp_name'] not in exposed
        source, artifact = tmp_path / 'base.blend', tmp_path / 'model.fbx'
        source.write_bytes(b'synthetic master')
        artifact.write_bytes(b'synthetic export')
        record = call('derive-npm', source_id='Test.oks.001', artifact=artifact, master=source, role='oks', out=tmp_path / 'record.json')
        assert record['master_sha256'] == _digest(source) and record['artifacts'] == [artifact.name]
        assert read_json(tmp_path / 'record.json')['source_id'] == 'Test.oks.001'
        missing = tmp_path / 'absent'
        # Entries without a JSON result on refusal must report a non-zero exit and never publish.
        assert call('package-npm', code=1, package_dir=missing, meta=missing).stderr
        assert call('validate-npm', code=1, target=missing, profile='npm', json=True,
                    build_manifest=missing, npm_atlas=[str(missing)], master=[str(source)], scene=True).stderr
        assert call('validate-site-npm', code=1, target=missing, profile='npm', json=True, scene=True,
                    build_manifest=missing, master=f'ground={source}', site_layout=missing).stderr
        assert call('checker', code=2, folder=missing, output=tmp_path / 'checker.json').stderr
        assert not (tmp_path / 'checker.json').exists()
        return
    if case == 'advisory':
        from test_ground_repair import patch

        env['AGR_INTAKE_ROOT'] = str(tmp_path)
        assert call('scenario-plan', scenario='oks-vpm', stage='inspect')['advisory'] is True
        folder = tmp_path / 'inputs'
        folder.mkdir()
        mesh = _write(folder / 'mesh.json', patch())
        digest = _digest(mesh)
        for key in ('twin-review', 'stage-study'):
            call(key, code=2, source='inputs/absent.json', sha256='0' * 64)
        study = _write(folder / 'request.json', dict(scenario='maf-npm-to-vpm', stage='maf-segments',
                       data=dict(radius_mm=100, deviation_mm=1, current=8, triangles_per_segment=2, copies=1)))
        assert call('stage-study', source='inputs/request.json', sha256=_digest(study))['status'] == 'study'
        part = dict(id='a', kind='panel', vertices=[[0, 0, 0], [1, 0, 0], [1, 1, 0]],
                    faces=[[0, 1, 2]], materials=['wall'])
        scene = _write(folder / 'scene.json', dict(schema='agr-review-mesh/1', units='m', parts=[part]))
        side = dict(file=dict(path='inputs/scene.json', sha256=_digest(scene)))
        twin = _write(folder / 'twin.json', dict(frame='site', reference=side, candidate=side, tolerance_mm=0))
        assert call('twin-review', source='inputs/twin.json', sha256=_digest(twin))['status'] == 'within_limits'
        result = call('ground-repair-check', source='inputs/mesh.json', sha256=digest, tex_px=2048)
        assert result['status'] == 'repaired' and _digest(mesh) == digest
        call('ground-repair-check', code=2, source='inputs/missing.json', sha256='0' * 64, tex_px=512)
    elif case == 'plan-tools':
        from PIL import Image
        from test_npm_ids_1630 import synthetic_document

        assert call('maf-plan', plan=True)['passed'] is False
        atlas = tmp_path / 'atlas.png'
        Image.new('RGB', (64, 64), 'red').save(atlas)
        document = _write(tmp_path / 'input.json', synthetic_document(atlas))
        dest = tmp_path / 'fresh'
        result = call('npm-ids', source=document, output=dest, profile='facade', intake_only=True)
        assert result['inputs_sha256'][str(document.resolve())] == _digest(document)
        assert result['conversion_written'] is False and not (dest / 'npm_ids.blend').exists()
    elif case == 'offline':
        manifest = tmp_path / 'manifest.json'
        _write(manifest, {})
        assert call('inspect', code=1, manifest=manifest).stderr
        shutil.copyfile(ROOT / 'jobs/SYNTH-001/project.json', manifest)
        assert call('inspect', manifest=manifest)['synthetic'] is True
        source = tmp_path / 'source.fbx'
        source.write_bytes(b'synthetic identity for cached source dump')
        _write(tmp_path / 'dump.json', synthetic_dump() | {'sha256': _digest(source)})
        _write(tmp_path / 'stage-sheet.json', {'source': source.name, 'dump': 'dump.json'})
        sheet = call('stage-sheet', job=tmp_path, stage='3', out=tmp_path / 'sheet', plan_only=True)
        assert sheet['stage'] == '0' and _digest(Path(sheet['png'])) == sheet['sha256']
        assert commands['stage-decision']['access'] == 'human_reply'
        params = dict(job=tmp_path, stage=sheet['stage'], sheet=sheet['sha256'], text='отклоняю',
                      who='synthetic fixture only', session='isolated-test', source='dsh', receipt=sheet['receipt'])
        refused = call('stage-decision', code=2, **(params | {'sheet': '0' * 64}))
        assert refused.stderr and not (tmp_path / 'stage-sheets').exists()
        assert call('stage-decision', **params)['status'] == 'local'
        assert not (tmp_path / 'gate1/confirmation.json').exists()
        # #2372: the local reply above is never a project Gate 1 pass.
        checked = call('gate1-check', code=1, job='no-such-job-2383', scenario='oks-vpm', stage='body')
        assert checked['status'] == 'fail' and checked['evidence'] is None
    elif case == 'body-chain':
        stage_zero, blender, parts, picture, decision = request.getfixturevalue('admission')
        env.update(AGR_SCENE_BLENDER=blender, TWINQA_BLENDER=blender)
        inputs = [parts, picture, decision, *stage_zero.glob('*')]
        before = [_digest(p) for p in inputs]
        copied, plan, body, sheeting = [tmp_path / name for name in ('copy', 'plan', 'body', 'visual')]
        applied = call('scene-apply-decision', job=tmp_path, split=stage_zero, decision=decision, out=copied)
        assert applied['decision_sha256'] == before[2]
        assert call('body-plan', split=copied, floor='11.1..14.25', out=plan)['matched'] == 2
        assert call('body', plan=plan / 'BodyPlan.json', out=body)['plan_sha256'] == _digest(plan / 'BodyPlan.json')
        sheet = call('body-sheet', split=copied, plan=plan, body=body, out=sheeting)
        assert _digest(Path(sheet['png'])) == sheet['sha256']
        assert before == [_digest(p) for p in inputs]
    elif case == 'source':
        from dt_ai.core.blender_runner import blender_executable

        blender = Path(blender_executable())
        if not blender.is_file():
            pytest.skip('Blender required for synthetic source/UCX readback')
        script = tmp_path / 'source.py'
        script.write_text(SYNTH_FBX_SCRIPT, encoding='utf-8')
        for name, items in [('revit', synthetic_dump()['objects']), ('main', [box('SM_Body_Main', 0, 0, 3, 2, 0, 3)])]:
            source = tmp_path / f'{name}.fbx'
            spec = _write(tmp_path / f'{name}.json', items)
            subprocess.run([str(blender), '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
                            '--python', str(script), '--', str(spec), str(source)], check=True, capture_output=True, timeout=60)
            digest = _digest(source)
            if name == 'revit':
                assert call('scene-prepare', source=source, out=tmp_path / 'split')['source_sha256'] == digest
                assert call('scene-prepare', code=2, source=source, out=source).stderr
            else:
                # #2276: UCX writes a delivery FBX, so without a confirmed Gate 1 job it refuses before writing.
                refused = call('ucx', code=4, model=source, out=tmp_path / 'collision.fbx', target='Main')
                assert 'Gate 1' in refused.stderr and not (tmp_path / 'collision.fbx').exists()
                assert call('ucx', code=4, model=source, out=source, target='Main').stderr
            assert _digest(source) == digest
    elif case == 'windows':
        packet = request.getfixturevalue('native_packet')
        library = tmp_path / 'library'
        library.mkdir()
        _write(library / 'catalogue.json', {'library': 'windows', 'assets': []})
        sample = call('window-samples', job='DEMO', body=packet / 'body.blend', openings=packet / 'openings.json',
                      source=packet / 'source.blend', catalogue_root=library, out=tmp_path / 'samples')
        assert len(sample['choices']) == 2
    elif case == 'drawing':
        scope = request.getfixturevalue('drawing')
        inputs = [tmp_path / scope[name] for name in ('source', 'dxf', 'provenance')]
        path = _write(tmp_path / 'scope.json', scope)
        before = [_digest(p) for p in [*inputs, path]]
        refused = call('source-intake', code=2, request=path, sha256='0' * 64)
        assert json.loads(refused.stdout)['status'] != 'pass' and not (tmp_path / 'intake.json').exists()
        result = call('source-intake', request=path, sha256=_digest(path), out=tmp_path / 'intake.json')
        assert result['evidence']['model_entities'] == 1 and result['scope']['sheet'] == 'L03'
        assert read_json(tmp_path / 'intake.json') == result
        assert before == [_digest(p) for p in [*inputs, path]]
    elif case == 'bootstrap':
        # Fresh-FBX intake (#2384): operator-staged copy and receipt under AGR_INTAKE_ROOT, no Blender.
        job, source, _ = request.getfixturevalue('staged_bootstrap')
        env['AGR_INTAKE_ROOT'] = str(job.parents[1])
        before = [_digest(p) for p in (source, job / 'stage-sheet-input.json', job / 'stage-sheet-dump.json')]
        refused = call('stage-bootstrap', code=2, job=job.name, source='inputs/absent.fbx')
        assert json.loads(refused.stdout)['status'] == 'blocked' and not (job / 'stage-sheet.json').exists()
        prepared = call('stage-bootstrap', job=job.name, source='inputs/' + source.name)
        assert prepared['config_sha256'] == _digest(job / 'stage-sheet.json') and prepared['source_sha256'] == before[0]
        assert call('stage-bootstrap', code=2, job=job.name, source='inputs/' + source.name).stdout
        assert before == [_digest(p) for p in (source, job / 'stage-sheet-input.json', job / 'stage-sheet-dump.json')]
    elif case == 'master':
        native = tmp_path / 'working.max'
        native.write_bytes(b'synthetic Max master')
        refused = call('master-qa', code=2, scene=native, scope='oks-vpm')
        assert refused['code'] == 'max_required' and refused['status'] == 'error'
        # #2423: delivery-export is the operator's (human_reply) receipt; it refuses without writing --out.
        assert commands['delivery-export']['access'] == 'human_reply'
        for scene, code in [(native, 'max_required'), (tmp_path / 'missing.blend', 'invalid_input')]:
            receipt = call('delivery-export', code=2, scene=scene, out=tmp_path / 'delivery')
            assert receipt['code'] == code and receipt['exit_code'] == 2 and receipt['status'] in ('fail', 'error')
            assert not (tmp_path / 'delivery').exists()
        clash = call('delivery-export', code=2, scene=native, out=native)
        assert clash['code'] == 'invalid_output' and native.read_bytes() == b'synthetic Max master'
        from dt_ai.core.blender_runner import blender_executable

        if not Path(blender_executable()).is_file():
            pytest.skip('Blender required for synthetic master QA')
        script = tmp_path / 'master.py'
        script.write_text(SYNTH_FBX_SCRIPT, encoding='utf-8')
        master = tmp_path / 'master.fbx'
        spec = _write(tmp_path / 'master.json', [box('SM_Body_Main', 0, 0, 3, 2, 0, 3)])
        subprocess.run([str(blender_executable()), '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code',
                        '1', '--python', str(script), '--', str(spec), str(master)], check=True, capture_output=True,
                       timeout=60)
        digest = _digest(master)
        result = call('master-qa', scene=master, scope='oks-vpm')
        assert result['status'] == 'pass' and result['input']['sha256'] == digest == _digest(master)
    elif case == 'oks-vpm-refusal':
        # Integration 2026-12-10 (#2391 #2394 #2400 #2403 #2405 #2408 #2409): bind each new stage command and
        # exercise its catalog argv on a missing input; the refusal is a schema-valid result, never a pass.
        missing = tmp_path / 'missing.json'
        for key, params in [
            ('mesh-quality', dict(master=tmp_path / 'missing.blend', scope='oks-vpm', master_sha256='0' * 64,
                                  out=tmp_path / 'mesh.json')),
            ('floor-assembly', dict(request=missing)),
            ('material-ids', dict(request=missing, receipt=tmp_path / 'receipt.json')),
            ('texture-schedule', dict(request=missing, approval=tmp_path / 'approval.json')),
            ('vpm-uv', dict(request=missing, out=tmp_path / 'uv')),
            ('vpm-udim', dict(request=missing)),
            ('export-readback', dict(request=missing)),
        ]:
            result = call(key, code=2, **params)
            assert result['status'] in ('fail', 'error'), (key, result)
        assert not any(tmp_path.iterdir())  # refusals write nothing
    # #2276: `ucx` is a Gate 1 writer; here it is exercised only as a refusal before writing.
    gate1_writers = {'ucx'}
    assert invoked == {key for key, group in CLI_CASES.items() if case == group} - gate1_writers


def test_delivery_export_stage_is_a_named_human_stop():
    # #2423: the stage is available and bound to a human_reply contract, never a missing command.
    catalog = read_json(CATALOG)
    stage = next(s for c in catalog['scenarios'] if c['id'] == 'oks-vpm' for s in c['stages']
                 if s['id'] == 'delivery-export')
    assert stage == {'id': 'delivery-export', 'status': 'available', 'commands': ['delivery-export']}
    entry = catalog['commands']['delivery-export']
    assert entry['argv'] == ['agr', 'delivery-export'] and entry['access'] == 'human_reply'
    assert [b['parameter'] for b in entry['bindings']] == ['scene', 'out'] and entry['result']['channel'] == 'stdout'
    assert set(entry['exit_codes']) == {'0', '1', '2'} and 'never returned' in entry['exit_codes']['0']
    assert not [s for c in catalog['scenarios'] for s in c['stages'] if s.get('missing_command') == 'agr delivery-export']


def _gaps():
    return {int(stage['issue_url'].removeprefix(ISSUES)): stage['missing_command']
            for scenario in read_json(CATALOG)['scenarios'] for stage in scenario['stages'] if stage['status'] == 'missing'}


def _verify_gap_state(gaps, tracker, issues):
    rows = re.findall(r'^- \[ \] #(\d+) — `(agr [^`]+)` \+ MCP[ \t]*\r?$', tracker, re.MULTILINE)
    for number, name in gaps.items():
        assert [command for issue, command in rows if int(issue) == number] == [name], f'#{number}: #2369 checklist'
        data = issues.get(f'i{number}')
        assert data and data['url'] == ISSUES + str(number) and data['state'] == 'OPEN', f'#{number}: not open'
        labels = {node['name'] for node in data['labels']['nodes']}
        assert 'ready-for-agent' in labels and len(labels & {'level:simple', 'level:medium', 'level:hard'}) == 1, (
            f'#{number}: missing dispatch labels')


@pytest.mark.parametrize('change', ['closed', 'unlisted', 'unlabeled', 'duplicate'])
def test_changed_gap_is_rejected(change):
    gaps = {70: 'agr first', 71: 'agr second'}
    tracker = '\n'.join(f'- [ ] #{number} — `{name}` + MCP' for number, name in gaps.items())
    issues = {f'i{number}': {'url': ISSUES + str(number), 'state': 'OPEN',
                            'labels': {'nodes': [{'name': 'ready-for-agent'}, {'name': 'level:hard'}]}} for number in gaps}
    _verify_gap_state(gaps, tracker, issues)
    edited = {k: dict(v) for k, v in issues.items()}
    altered = tracker
    match change:
        case 'closed':
            edited['i71']['state'] = 'CLOSED'
        case 'unlisted':
            altered = tracker.splitlines()[0]
        case 'unlabeled':
            edited['i71']['labels'] = {'nodes': []}
        case 'duplicate':
            altered = tracker + '\n' + tracker.splitlines()[1]
    with pytest.raises(AssertionError, match='#71:'):
        _verify_gap_state(gaps, altered, edited)
    _verify_gap_state(gaps, tracker, issues)


@pytest.mark.skipif(os.environ.get('AGR_CHECK_LIVE_GAPS') != '1', reason='live GitHub audit requires gh authentication')
def test_live_gaps():
    gaps = _gaps()
    owner, name = REPO.split('/')
    queries = ' '.join(f'i{number}: issue(number: {number}) {{ url state labels(first: 100) {{ nodes {{ name }} }} }}'
                       for number in sorted(gaps))
    query = f'{{ repository(owner: "{owner}", name: "{name}") {{ tracker: issue(number: {TRACKER}) {{ body }} {queries} }} }}'
    proc = subprocess.run(['gh', 'api', 'graphql', '-f', f'query={query}'], capture_output=True, timeout=45)
    assert proc.returncode == 0, proc.stderr.decode('utf-8', errors='replace')
    data = json.loads(proc.stdout)['data']['repository']
    _verify_gap_state(gaps, data['tracker']['body'], data)


def test_required_validation_inputs_enable_manifest_and_atlas_checks():
    command = read_json(CATALOG)["commands"]["validate-npm"]
    bindings = {b["parameter"]: b for b in command["bindings"]}
    assert {"scene", "master", "npm_atlas"} <= set(command["input_schema"]["required"])
    assert command["input_schema"]["properties"]["scene"] == {"type": "boolean", "const": True}
    for name, kind in (("scene", "flag"), ("master", "repeat"), ("npm_atlas", "repeat")):
        assert bindings[name]["option"] == "--" + name.replace("_", "-")
        assert bindings[name]["kind"] == kind
