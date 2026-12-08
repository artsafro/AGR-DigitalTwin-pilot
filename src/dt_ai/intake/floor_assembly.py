"""new-case: OKS VPM stage boundary over the DEC-06 owner and operator-only Max rows."""
from __future__ import annotations

import hashlib
import json
import math
from functools import cache
from importlib.util import module_from_spec, spec_from_file_location
from itertools import combinations
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from dt_ai.core.blender_runner import BlenderRunError, blender_executable

ROOT = Path(__file__).resolve().parents[3]
FORMAT = 'agr-floor-assembly/1'
MCP_TOOL = 'agr_floor_assembly'
OPERATOR_ROWS = {'repeat': 'win.place', 'capsules': 'body.capsules', 'roof': 'body.roof'}
FileName = Annotated[str, StringConstraints(min_length=1)]


class OperatorStep(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    operation: Literal['repeat', 'capsules', 'roof']


class DecorScope(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    source: FileName
    scope: FileName
    plan: FileName
    out: FileName


class DecorMeasure(DecorScope):
    operation: Literal['decor-measure']


class DecorApply(DecorScope):
    operation: Literal['decor-apply']
    body: FileName
    report: FileName
    decision: FileName


REQUEST = TypeAdapter(Annotated[OperatorStep | DecorMeasure | DecorApply, Field(discriminator='operation')])
MCP_INPUT = dict(REQUEST.json_schema(), type='object')
MCP_OUTPUT = {'type': 'object', 'required': ['schema', 'status', 'assembly_accepted', 'serial_placement_allowed'],
              'properties': {'schema': {'const': FORMAT}, 'status': {'enum': ['pass', 'fail']},
                             'assembly_accepted': {'const': False}, 'serial_placement_allowed': {'const': False}}}


@cache
def _backend():
    # The installed entry points can run outside the checkout. Do not resolve the
    # repository script relative to a caller's cwd. The script owns all geometry.
    spec = spec_from_file_location('_agr_floor_decor', ROOT / 'tools/methods/body/decor_command.py')
    if spec is None or spec.loader is None:
        raise ValueError('Existing DEC-06 stage implementation is unavailable')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f'Non-finite JSON number: {value}')
    return number


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f'Duplicate JSON key: {key}')
        obj[key] = value
    return obj


def _read(path, expected_sha=None):
    raw = path.read_bytes()
    if expected_sha is not None and hashlib.sha256(raw).hexdigest() != expected_sha:
        raise ValueError(f'Input changed during the run: {path}')
    doc = json.loads(raw.decode('utf-8-sig'), parse_float=_finite, parse_constant=_finite,
                     object_pairs_hook=_unique)
    if not isinstance(doc, dict):
        raise ValueError(f'Expected a JSON object: {path}')
    return doc


def _absolute(value):
    path = Path(value)
    if not path.is_absolute():
        raise ValueError(f'Expected an absolute path: {value!r}')
    return path


def _paths(request):
    supplied = request.model_dump(exclude={'operation', 'out'})
    paths = {name: _absolute(value).resolve(strict=True) for name, value in supplied.items()}
    for name, path in paths.items():
        suffix = '.blend' if name in ('source', 'body') else '.json'
        if not path.is_file() or path.suffix.lower() != suffix:
            raise ValueError(f'{name} must be a regular {suffix} file: {path}')
    for (a, p), (b, q) in combinations(paths.items(), 2):
        if p.samefile(q):
            raise ValueError(f'Duplicate input file: {a} and {b}')
    raw = _absolute(request.out)
    if raw.exists() or raw.is_symlink() or raw.is_junction():
        raise ValueError(f'Output must be a new version directory: {raw}')
    out = raw.resolve()
    if out.exists() or not out.parent.is_dir() or any(p in out.parents for p in paths.values()):
        raise ValueError(f'Output must be a new directory under an existing parent: {out}')
    return paths, out


def _result(operation, code, reason, *, artifact=None, artifact_sha=None):
    result: dict[str, Any] = dict(schema=FORMAT, operation=operation, status='pass' if code == 'measured' else 'fail',
                                  code=code, reason=reason, assembly_accepted=False, serial_placement_allowed=False)
    if artifact is not None:
        result['artifact'] = {'path': str(artifact), 'sha256': artifact_sha}
    return result


def _report_rows(report, backend, hashes, groups):
    if report['schema'] != backend.REPORT or any(
        report[f'{role}_sha256'] != hashes[role] for role in ('source', 'scope', 'plan')
    ):
        raise ValueError('Stale DEC-06 report: source, scope or plan changed')
    rows = report['strips']
    if (backend._ids(report['context_ids']) != groups['context']
            or backend._ids([row['id'] for row in rows]) != groups['strips']):
        raise ValueError('DEC-06 report does not account for the exact scope')
    for row in rows:
        if backend.section_disposition(row['sections']) != row['reason']:
            raise ValueError(f'Disposition does not match measured sections: {row["id"]}')
    return rows


def _unchanged(paths, hashes):
    for role, path in paths.items():
        if _sha(path) != hashes[role]:
            raise ValueError(f'{role} changed during the run: {path}')


def _decor(request):
    backend = _backend()
    paths, out = _paths(request)
    digests = {name: _sha(path) for name, path in paths.items()}
    source, scope, plan = (paths[k] for k in ('source', 'scope', 'plan'))
    operation = request.operation
    checked = _read(scope, digests['scope'])
    _read(plan, digests['plan'])  # Reject ambiguous/non-finite evidence before DCC.
    groups = backend._mesh_groups(checked)
    if any(checked[f'{role}_sha256'] != digests[role] for role in ('source', 'plan')):
        raise ValueError('Stale decor scope: source or plan digest does not match')

    apply = isinstance(request, DecorApply)
    if apply:
        report, body, decision = (paths[k] for k in ('report', 'body', 'decision'))
        evidence = _read(report, digests['report'])
        _report_rows(evidence, backend, digests, groups)
        approval = _read(decision, digests['decision'])
        backend.approved_rows(approval, evidence, digests['report'], digests['body'])

    if not Path(blender_executable()).is_file():
        return _result(operation, 'dcc_failure', 'Configured headless Blender executable is unavailable')
    _unchanged(paths, digests)
    if apply:
        backend.apply_scene(source, paths['report'], paths['body'], paths['decision'], out, None)
        _unchanged(paths, digests)
        receipt = out / 'receipt.json'
        digest = _sha(receipt)
        reviewed = _read(receipt, digest)
        if (reviewed['status'] != 'awaiting_visual_review' or reviewed['full_facade_accepted'] is not False
                or any(reviewed[f'{r}_sha256'] != digests[r] for r in ('source', 'body', 'report', 'decision'))):
            raise ValueError('Missing or invalid copy-only visual-review receipt')
        return _result(operation, 'awaiting_visual_review',
                       'Detached subset saved on a new copy; exact visual acceptance is still required',
                       artifact=receipt, artifact_sha=digest)

    backend.measure_scene(source, scope, plan, out, None)
    _unchanged(paths, digests)
    sections = out / 'sections.json'
    digest = _sha(sections)
    rows = _report_rows(_read(sections, digest), backend, digests, groups)
    unresolved = [r for r in rows if r['reason'] != 'detached']
    if unresolved:
        return _result(operation, 'unresolved_decor',
                       f'{len(unresolved)}/{len(rows)} strips need section/disposition review; see report',
                       artifact=sections, artifact_sha=digest)
    return _result(operation, 'measured', 'Exact decor scope measured; this is not an assembly approval',
                   artifact=sections, artifact_sha=digest)


def run(arguments):
    """The shared CLI/MCP call. A measured substep never grants stage acceptance or repetition."""
    operation = None
    try:
        request = REQUEST.validate_python(arguments)
        operation = request.operation
        if isinstance(request, OperatorStep):
            return _result(operation, 'needs_human',
                           f'{OPERATOR_ROWS[operation]} apply is an AGR Tools panel/dock operation [D231]. '
                           'Use an authorized copy and exact full-scope evidence; a proposal, subset or '
                           'unresolved drawing cannot authorize repetition or advance the route.')
        return _decor(request)
    except BlenderRunError as exc:
        return _result(operation, 'dcc_failure', str(exc))
    except (OSError, ValueError, LookupError, TypeError, RuntimeError, ImportError, OverflowError) as exc:
        return _result(operation, 'invalid_evidence', str(exc))


def main(argv):
    if argv in (['--help'], ['-h']):
        print('usage: agr floor-assembly REQUEST.json\n'
              'Request: operation=decor-measure (source, scope, plan, out);\n'
              'decor-apply (same plus body, report, decision); repeat/capsules/roof (operator stop).\n'
              'All request paths must be absolute; out must be a new version directory.\n'
              'Exit 0 only for measured decor, never for assembly acceptance or repeat authorization.')
        return 0
    try:
        if len(argv) != 1:
            raise ValueError('Expected one REQUEST.json; see agr floor-assembly --help')
        result = run(_read(Path(argv[0])))
    except (OSError, ValueError) as exc:
        result = _result(None, 'invalid_request', str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0 if result['status'] == 'pass' else 2
