"""Cmd boundary for copy-only DEC-06 measurement and partial application (new-case)."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

# Called as a repository script by the installed agr launcher, including from outside the checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from dt_ai.core.blender_runner import BlenderRunError, blender_executable, run_blender, temporary_workspace
from tools.methods.body.decor_sections import THRESHOLD_MM, TOL_M, measure, section_disposition, summarize

NATIVE = Path(__file__).with_name('decor_blender.py')
REPORT = 'agr-decor-sections/1'


def _sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _snapshot(path, expected_sha, destination):
    """Copy the exact bytes already hashed into the staging workspace.

    Blender only reads this snapshot, so a mid-run replacement of the live
    input cannot be measured or applied under the original digest. The copy is
    verified against the digest recorded before launch, closing the window
    between hashing and the native read.
    """
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha:
        raise ValueError(f'Input changed before the native read: {path}')
    destination.write_bytes(data)
    return destination


def _read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _write(path, payload):
    with path.open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def _ids(value):
    if (not isinstance(value, list) or any(not isinstance(n, str) or not n.strip() for n in value)
            or len(set(value)) != len(value)):
        raise ValueError('Expected an array of unique, non-empty object IDs')
    return set(value)


def approved_rows(decision, report, report_sha, body_sha):
    """Consume exact reviewed membership; this command does not author or store approvals."""
    if (not isinstance(decision['reference'], str) or not decision['reference'].strip()
            or decision['report_sha256'] != report_sha or decision['body_sha256'] != body_sha):
        raise ValueError('Partial decision is not bound to this report and accepted body')
    approved, deferred = (_ids(decision[k]) for k in ('approved_ids', 'deferred_ids'))
    rows = report['strips']
    inventory = _ids([r['id'] for r in rows])
    if not approved or approved & deferred or approved | deferred != inventory:
        raise ValueError('Approved and deferred IDs must partition the measured inventory exactly')
    selected = [r for r in rows if r['id'] in approved]
    if any(r['reason'] != 'detached' for r in selected):
        raise ValueError('Only measured detached strips can be applied; no baking or inferred placement')
    return selected


def _mesh_groups(scope):
    groups = {key: _ids(scope[key]) for key in ('strips', 'cladding', 'context')}
    if (not groups['strips'] or not groups['cladding'] or not groups['cladding'] <= groups['context']
            or groups['strips'] & groups['context']):
        raise ValueError('Scope needs disjoint strips and context, with explicit cladding inside context')
    return groups


def _unchanged(hashes):
    for path, digest in hashes.items():
        if _sha(path) != digest:
            raise ValueError(f'Input changed during the run: {path}')


def measure_scene(source, scope_path, plan, out, blender):
    hashes = {p: _sha(p) for p in (source, scope_path, plan)}
    scope = _read(scope_path)
    groups = _mesh_groups(scope)
    if scope['source_sha256'] != hashes[source] or scope['plan_sha256'] != hashes[plan]:
        raise ValueError('Scope is not bound to this source scene and plan')
    rings = _read(plan)['rings']
    exteriors = [r['xy'] for r in rings if r.get('role', 'outer') == 'outer']
    if len(exteriors) != 1:
        raise ValueError('Expected one outer facade ring in the plan')
    names = sorted(groups['strips'] | groups['context'])
    out.mkdir()
    with temporary_workspace('decor-extract-', directory=out) as stage:
        # Blender reads a verified snapshot of the source bytes, never the live
        # file, so the report digest is bound to what was actually measured.
        snapshot = _snapshot(source, hashes[source], stage / 'source.blend')
        packet, native = stage / 'extract.json', stage / 'meshes.npz'
        _write(packet, names)
        run_blender(NATIVE, ['extract', snapshot, packet, native], executable=blender,
                    outputs=[native], log_path=out / 'blender.log')
        with np.load(native, allow_pickle=False) as arrays:
            meshes = {name: arrays[f'm{i}'] for i, name in enumerate(names)}
            if any(a.ndim != 3 or a.shape[1:] != (3, 3) or not len(a) or not np.isfinite(a).all()
                   for a in meshes.values()):
                raise ValueError('Invalid section mesh in native readback')
        rows = measure({n: meshes[n] for n in groups['strips']}, {n: meshes[n] for n in groups['cladding']},
                       {n: meshes[n] for n in groups['context'] - groups['cladding']}, exteriors[0])
    _unchanged(hashes)
    _write(out / 'sections.json', dict(schema=REPORT, source_sha256=hashes[source], scope_sha256=hashes[scope_path],
                                     plan_sha256=hashes[plan], threshold_mm=THRESHOLD_MM, tolerance_mm=TOL_M * 1000,
                                     context_ids=sorted(groups['context']), strips=rows, **summarize(rows)))


def _comparison(out):
    with Image.open(out / 'source.png') as source, Image.open(out / 'detail.png') as result:
        if source.size != result.size:
            raise ValueError('Source and result use different image sizes')
        w, h = source.size
        page = Image.new('RGB', (2 * w + 12, h + 36), '#e4edef')
        draw = ImageDraw.Draw(page)
        for x, label, image in ((0, 'SOURCE / approved subset highlighted', source),
                                (w + 12, 'NEW COPY / same camera', result)):
            draw.text((x + 12, 9), label, fill='#153749')
            page.paste(image, (x, 36))
        page.save(out / 'comparison.png')


def apply_scene(source, report_path, body, decision_path, out, blender):
    if source.samefile(body):
        raise ValueError('Source and accepted body must be distinct inputs')
    hashes = {p: _sha(p) for p in (source, report_path, body, decision_path)}
    report, decision = _read(report_path), _read(decision_path)
    if report['schema'] != REPORT or report['source_sha256'] != hashes[source]:
        raise ValueError('Report is not bound to this decor source')
    rows = approved_rows(decision, report, hashes[report_path], hashes[body])
    detail = min(rows, key=lambda r: max(s['projection_mm'] for s in r['sections']))['id']
    from dt_ai.parts.gate1 import require_bound_write

    require_bound_write(source, report_path, body, decision_path, outputs=(out,))
    out.mkdir()
    # Sibling placement gives Blender's relative asset remap the same parent
    # and directory depth as the published copy.
    with TemporaryDirectory(prefix='decor-apply-', dir=out.parent) as stage:
        stage = Path(stage)
        # Bind Blender's reads to the exact source and body bytes hashed above;
        # a mid-run replacement is never applied as the original. Distinct names
        # leave body.blend free for the published copy the native step writes.
        source_snap = _snapshot(source, hashes[source], stage / 'input-source.blend')
        body_snap = _snapshot(body, hashes[body], stage / 'input-body.blend')
        packet = stage / 'apply.json'
        _write(packet, dict(rows=rows, context=report['context_ids'], detail=detail,
                            deferred_ids=decision['deferred_ids']))
        files = ['body.blend', 'overview.png', 'source.png', 'detail.png', 'readback.json']
        run_blender(NATIVE, ['apply', source_snap, body_snap, packet, stage], executable=blender,
                    outputs=[stage / n for n in files], log_path=out / 'blender.log')
        readback = _read(stage / 'readback.json')
        if (set(readback['added_ids']) != {r['id'] for r in rows} or readback['base_unchanged'] is not True
                or readback['deferred_present']):
            raise ValueError('Native readback did not verify the exact addition and preserved base')
        _comparison(stage)
        _unchanged(hashes)
        for name in [*files, 'comparison.png']:
            with (stage / name).open('rb') as data, (out / name).open('xb') as destination:
                shutil.copyfileobj(data, destination)
    _write(out / 'receipt.json', dict(status='awaiting_visual_review', full_facade_accepted=False,
                                    decision_ref=decision['reference'], approved_ids=readback['added_ids'],
                                    deferred_ids=decision['deferred_ids'], report_sha256=hashes[report_path],
                                    body_sha256=hashes[body], source_sha256=hashes[source],
                                    decision_sha256=hashes[decision_path],
                                    files={n: _sha(out / n) for n in [*files, 'comparison.png']}))


def _verify_report_complete(source, scope_path, plan, report, groups, scratch_parent):
    """Re-measure the source and require the report to match it exactly.

    A caller-edited SHA or a dropped strip section therefore cannot publish a
    copy: the report is only trusted when every strip equals a fresh, hash-bound
    measurement of the same source, scope and plan. Runs before apply, on the
    staging side, so a mismatch raises without creating a version or a receipt.
    The fresh measurement is staged under the (writable) output parent, never
    inside the source directory, which must stay read-only.
    """
    with TemporaryDirectory(prefix='decor-verify-', dir=scratch_parent) as stage:
        measure_scene(source, scope_path, plan, Path(stage) / 'fresh', None)
        fresh = _read(Path(stage) / 'fresh' / 'sections.json')
    measured = {row['id']: row for row in fresh['strips']}
    for row in report['strips']:
        if measured.get(row['id']) != row:
            raise ValueError(f'DEC-06 report is incomplete or does not match a fresh measurement of strip: '
                             f'{row["id"]}')


# OKS VPM floor-assembly facade. The DEC-06 functions above remain the only geometry
# implementations. The Max rows are operator-only and are never dispatched here.
FLOOR_SCHEMA = 'agr-floor-assembly/1'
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


FLOOR_REQUEST = TypeAdapter(Annotated[OperatorStep | DecorMeasure | DecorApply, Field(discriminator='operation')])
FLOOR_INPUT = dict(FLOOR_REQUEST.json_schema(), type='object')
FLOOR_OUTPUT = {'type': 'object', 'required': ['schema', 'status', 'assembly_accepted', 'serial_placement_allowed'],
                'properties': {'schema': {'const': FLOOR_SCHEMA}, 'status': {'enum': ['pass', 'fail']},
                               'assembly_accepted': {'const': False}, 'serial_placement_allowed': {'const': False}}}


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


def _read_floor_json(path, expected_sha=None):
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


def _floor_paths(request):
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


def _floor_result(operation, code, reason, *, artifact=None):
    return dict(schema=FLOOR_SCHEMA, operation=operation, status='pass' if code == 'measured' else 'fail',
                code=code, reason=reason, assembly_accepted=False, serial_placement_allowed=False,
                **({'artifact': artifact} if artifact is not None else {}))


def _report_rows(report, hashes, groups):
    if report['schema'] != REPORT or any(
        report[f'{role}_sha256'] != hashes[role] for role in ('source', 'scope', 'plan')
    ):
        raise ValueError('Stale DEC-06 report: source, scope or plan changed')
    rows = report['strips']
    if (_ids(report['context_ids']) != groups['context']
            or _ids([row['id'] for row in rows]) != groups['strips']):
        raise ValueError('DEC-06 report does not account for the exact scope')
    for row in rows:
        if section_disposition(row['sections']) != row['reason']:
            raise ValueError(f'Disposition does not match measured sections: {row["id"]}')
    return rows


def _floor_decor(request):
    paths, out = _floor_paths(request)
    hashes = {p: _sha(p) for p in paths.values()}
    digests = {role: hashes[path] for role, path in paths.items()}
    source, scope, plan = (paths[k] for k in ('source', 'scope', 'plan'))
    operation = request.operation
    checked = _read_floor_json(scope, digests['scope'])
    _read_floor_json(plan, digests['plan'])  # Reject ambiguous/non-finite evidence before DCC.
    groups = _mesh_groups(checked)
    if any(checked[f'{role}_sha256'] != digests[role] for role in ('source', 'plan')):
        raise ValueError('Stale decor scope: source or plan digest does not match')

    applying = isinstance(request, DecorApply)
    evidence = None
    if applying:
        evidence = _read_floor_json(paths['report'], digests['report'])
        _report_rows(evidence, digests, groups)
        approval = _read_floor_json(paths['decision'], digests['decision'])
        approved_rows(approval, evidence, digests['report'], digests['body'])

    if not Path(blender_executable()).is_file():
        return _floor_result(operation, 'dcc_failure', 'Configured headless Blender executable is unavailable')
    _unchanged(hashes)
    if applying:
        _verify_report_complete(source, scope, plan, evidence, groups, out.parent)
        apply_scene(source, paths['report'], paths['body'], paths['decision'], out, None)
        _unchanged(hashes)
        receipt = out / 'receipt.json'
        digest = _sha(receipt)
        reviewed = _read_floor_json(receipt, digest)
        if (reviewed['status'] != 'awaiting_visual_review' or reviewed['full_facade_accepted'] is not False
                or any(reviewed[f'{r}_sha256'] != digests[r] for r in ('source', 'body', 'report', 'decision'))):
            raise ValueError('Missing or invalid copy-only visual-review receipt')
        return _floor_result(operation, 'awaiting_visual_review',
                             'Detached subset saved on a new copy; exact visual acceptance is still required',
                             artifact={'path': str(receipt), 'sha256': digest})

    measure_scene(source, scope, plan, out, None)
    _unchanged(hashes)
    sections = out / 'sections.json'
    digest = _sha(sections)
    rows = _report_rows(_read_floor_json(sections, digest), digests, groups)
    artifact = {'path': str(sections), 'sha256': digest}
    unresolved = sum(r['reason'] != 'detached' for r in rows)
    if unresolved:
        return _floor_result(operation, 'unresolved_decor',
                             f'{unresolved}/{len(rows)} strips need section/disposition review; see report',
                             artifact=artifact)
    return _floor_result(operation, 'measured', 'Exact decor scope measured; this is not an assembly approval',
                         artifact=artifact)


def run_floor_assembly(arguments):
    """The shared CLI/MCP call. A measured substep never grants stage acceptance or repetition."""
    operation = None
    try:
        request = FLOOR_REQUEST.validate_python(arguments)
        operation = request.operation
        if isinstance(request, OperatorStep):
            return _floor_result(operation, 'needs_human',
                                 f'{OPERATOR_ROWS[operation]} apply is an AGR Tools panel/dock operation [D231]. '
                                 'Use an authorized copy and exact full-scope evidence; a proposal, subset or '
                                 'unresolved drawing cannot authorize repetition or advance the route.')
        return _floor_decor(request)
    except BlenderRunError as exc:
        return _floor_result(operation, 'dcc_failure', str(exc))
    except (OSError, ValueError, LookupError, TypeError, RuntimeError, OverflowError) as exc:
        return _floor_result(operation, 'invalid_evidence', str(exc))


def floor_assembly_main(argv):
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
        result = run_floor_assembly(_read_floor_json(Path(argv[0])))
    except (OSError, ValueError) as exc:
        result = _floor_result(None, 'invalid_request', str(exc))
    print(json.dumps(result, allow_nan=False))
    return 0 if result['status'] == 'pass' else 2


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['floor-assembly']:
        return floor_assembly_main(argv[1:])
    parser = argparse.ArgumentParser(prog='agr decor', description='Measure DEC-06 or apply a reviewed detached subset')
    steps = parser.add_subparsers(dest='step', required=True)
    for step, arguments in [('measure', ('scope', 'plan')), ('apply', ('report', 'body', 'decision'))]:
        sub = steps.add_parser(step)
        sub.add_argument('source', type=Path)
        for name in arguments:
            sub.add_argument('--' + name, type=Path, required=True)
        sub.add_argument('--out', type=Path, required=True)
        sub.add_argument('--blender')
    ns = parser.parse_args(argv)
    try:
        src = ns.source.resolve(strict=True)
        if ns.step == 'measure':
            measure_scene(src, ns.scope.resolve(strict=True), ns.plan.resolve(strict=True), ns.out.resolve(), ns.blender)
        else:
            apply_scene(src, ns.report.resolve(strict=True), ns.body.resolve(strict=True),
                        ns.decision.resolve(strict=True), ns.out.resolve(), ns.blender)
        return 0
    except (ValueError, OSError, KeyError, TypeError, BlenderRunError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
