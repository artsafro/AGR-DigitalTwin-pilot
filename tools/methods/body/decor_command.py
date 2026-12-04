"""Cmd boundary for copy-only DEC-06 measurement and partial application (new-case)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

# Called as a repository script by the installed agr launcher, including from outside the checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from dt_ai.core.blender_runner import BlenderRunError, run_blender, temporary_workspace
from tools.methods.body.decor_sections import THRESHOLD_MM, TOL_M, measure, summarize

NATIVE = Path(__file__).with_name('decor_blender.py')
REPORT = 'agr-decor-sections/1'


def _sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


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
        packet, native = stage / 'extract.json', stage / 'meshes.npz'
        _write(packet, names)
        run_blender(NATIVE, ['extract', source, packet, native], executable=blender,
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
        packet = stage / 'apply.json'
        _write(packet, dict(rows=rows, context=report['context_ids'], detail=detail,
                            deferred_ids=decision['deferred_ids']))
        files = ['body.blend', 'overview.png', 'source.png', 'detail.png', 'readback.json']
        run_blender(NATIVE, ['apply', source, body, packet, stage], executable=blender,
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


def main(argv=None):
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
