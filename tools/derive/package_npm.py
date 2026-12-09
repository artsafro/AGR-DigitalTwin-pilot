"""new-case: shared NPM ZIP command using the AGR Tools packaging owner (#1361).

PKG-01/03/13: one flat {code4}_{Address}.zip, only embedded-texture FBX,
Ground + contiguous 01..20 OKS. Missing Ground is never manufactured. Explicit
--allow-incomplete emits a diagnostic ZIP/report, exits 1, and never claims pass.

Export binding (#1637, #1650) is shared with AGR Tools in export_meta.py.
The writer checks bound member bytes before publishing the final ZIP name.
#1844: a record declaring profile vpm is not binding evidence for an archive member, even with a matching
SHA-256 or as the selected address record; it is listed in export_binding.excluded_records and each member it
claims is a problem. Records without a profile (or 'unknown') still bind as before.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from adapters.max.agr_tools import package_core
from adapters.max.agr_tools.export_meta import (address_meta_path, export_binding, export_records, load_meta,
                                                split_by_profile, wrong_profile_problems)
from twinqa.site_npm_uv import bind_layout


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('package_dir')
    ap.add_argument('--meta', help='explicit export metadata (required when several exporter sidecars exist)')
    ap.add_argument('--allow-incomplete', action='store_true', help='diagnostic archive, exit 1 if composition incomplete')
    ap.add_argument('--site-layout-source', type=Path, help='declared per-image site atlas regions (schema 1); '
                    'publish <archive>.zip.uv-layout.json beside the ZIP')
    a = ap.parse_args(argv)
    from dt_ai.parts.gate1 import require_bound_write
    package_path = Path(a.package_dir)
    require_bound_write(*([a.meta] if a.meta else []), outputs=(package_path, package_path.resolve().parent))
    pkg = Path(a.package_dir).resolve(strict=True)
    meta_path = address_meta_path(pkg, a.meta)
    meta = load_meta(meta_path)
    if meta['address'] == 'unknown':
        raise ValueError('export_meta address unknown; provide sourced naming token')
    plan = package_core.zip_plan(str(pkg), address=meta['address'])
    archives = [r for r in plan['archives'] if r['role'] == 'npm']
    if len(archives) != 1:
        raise ValueError('expected exactly one NPM territorial code/address archive')
    archive = archives[0]
    # #1844: only NPM or genuinely unprofiled (legacy) records bind; a VPM record is reported, never evidence.
    records, excluded = split_by_profile(export_records(pkg, meta_path), 'npm')
    binding, bind_problems = export_binding(pkg, archive['members'], records)
    if excluded:
        binding['excluded_records'] = excluded
    problems = list(archive['problems']) + bind_problems + wrong_profile_problems(archive['members'], excluded, 'npm')
    if problems and not a.allow_incomplete:
        raise ValueError('; '.join(problems) + '; --allow-incomplete is diagnostic only')
    target = pkg.parent / archive['name']
    report_path = Path(str(target) + '.delivery.json')  # per archive, never a parent-wide report (#1682)
    for path in (target, report_path, Path(str(report_path) + '.partial'), Path(str(target) + '.partial')):
        if os.path.lexists(path):
            raise FileExistsError(f'output {path} already exists; choose a new version')
    # Diagnostic mode preserves its measured mismatches, but still binds the snapshot
    # actually checked above: a later change must not be published even diagnostically.
    expected = {r['name']: r['zip_sha256'] for r in binding['members'] if r['zip_sha256'] is not None}
    layout_receipt, layout_args = None, {}
    if a.site_layout_source is not None:
        ground = target.stem + '_Ground.fbx'
        matched = [r for r in binding['members'] if r['name'] == ground and r['status'] == 'match']
        if len(matched) != 1:
            raise ValueError(f'{ground}: --site-layout-source requires a Ground FBX matching its export SHA-256')
        layout = bind_layout(a.site_layout_source.read_bytes(), expected[ground])
        layout_args['npm_layout'] = (ground, layout)
        layout_receipt = {'fbx': ground, 'fbx_sha256': expected[ground], 'path': package_core.npm_site_layout_path(target)}
    result, size = package_core._write_zip(str(pkg), archive, str(target), expected_sha256=expected, **layout_args)
    if result is None:
        raise ValueError(f'NPM archive exceeds {archive["limit"]} bytes')
    report = {'zip': str(target), 'zip_bytes': size, 'files': [r['name'] for r in archive['members']],
              'problems': problems, 'export_binding': binding, 'skipped': plan['skipped'], 'passed': False,
              'status': 'incomplete' if problems else 'packaged_not_validated'}
    report.update(package_core.delivery_receipt(target))
    if layout_receipt is not None:
        report['site_uv_layout'] = layout_receipt
    package_core.write_delivery_report(target, report)
    print(json.dumps(report, ensure_ascii=False))
    return 1 if problems else 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError) as exc:
        print(f'refused: {exc}', file=sys.stderr)
        raise SystemExit(1)
