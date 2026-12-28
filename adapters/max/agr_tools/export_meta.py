"""new-case: dependency-free export metadata contract for shared DCC exporters (#1361).

Schema: schemas/ExportMeta.schema.json. Historical three-field metadata remains readable;
new producers add profile, exported_files and per-field provenance. Unknown is explicit,
not an inferred zero, thumbnail or legal address. Packaging does not certify delivery QA.
"""
import argparse
import hashlib
import os
import json
import math
import re
from pathlib import Path

REQUIRED = {'address', 'h_otn_model_max_z_m', 'thumbnail'}
OPTIONAL = {'profile', 'exported_files', 'provenance', 'fbx', 'pivot_revit_internal_m',
            'bbox_after_pivot', 'main_tris', 'glass_tris', 'ucx', 'ucx_tris', 'fbx_records', 'master_sha256',
            'exported_sha256', 'delivery'}
FBX_NAME = re.compile(r'[A-Za-z0-9_]+\.fbx')
SHA256 = re.compile(r'[0-9a-f]{64}')


def file_sha256(path):
    """Stream a host file using only the Python standard library available in both DCCs."""
    value = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            value.update(block)
    return value.hexdigest()


_sha256 = file_sha256  # Compatibility with deployed scripts using the original name.


def _sidecars(pkg, excluded_files=(), profile=None, *, include_lights=False):
    excluded = {n.casefold() for n in excluded_files}
    return sorted(p for p in Path(pkg).glob('*.fbx.export_meta.json')
                  if (include_lights or not p.name.endswith('_Light.fbx.export_meta.json'))
                  and p.name[:-len('.export_meta.json')].casefold() not in excluded
                  and (profile is None or load_meta(p).get('profile') in (None, 'unknown', profile)))


def address_meta_path(pkg, explicit=None, *, prefer_oks=True):
    """Select the address record; only NPM prefers a lone OKS sidecar over Ground (#1637)."""
    pkg = Path(pkg)
    if explicit is not None:
        return Path(explicit)
    if os.path.lexists(pkg / 'export_meta.json'):
        return pkg / 'export_meta.json'
    side = _sidecars(pkg)
    oks = [p for p in side if not p.name.endswith('_Ground.fbx.export_meta.json')]
    if len(side) == 1:
        return side[0]
    if prefer_oks and len(oks) == 1:
        return oks[0]
    if side:
        raise ValueError(f'ambiguous export metadata {side}; choose --meta explicitly')
    return pkg.parent / 'export_meta.json'


def export_records(pkg, address_path=None, *, excluded_files=(), profile=None, include_lights=False):
    """Validated records, deduplicated by path; Max needs no address-sidecar choice.

    Without address_path, include an optional canonical record plus all scoped sidecars.
    CLI callers retain their explicit address record selection and ambiguity policy.
    VPM can bind lighting sidecars without using them to choose the address.
    """
    out, seen = [], set()
    if address_path is None:
        canonical = [Path(pkg) / 'export_meta.json', Path(pkg).parent / 'export_meta.json']
        paths = next(([p] for p in canonical if os.path.lexists(p)), [])
    else:
        paths = [Path(address_path)]
    for path in paths + _sidecars(pkg, excluded_files, profile, include_lights=include_lights):
        key = os.path.normcase(os.path.realpath(path))
        if key in seen:
            continue
        seen.add(key)
        label = path.name if path.parent.resolve() == Path(pkg).resolve() else str(path)
        meta = load_meta(path)
        if profile is None or meta.get('profile') in (None, 'unknown', profile):
            out.append((label, meta))
    return out


def split_by_profile(records, profile):
    """(accepted, excluded) export records for one delivery profile (#1844).

    A record without a profile or with 'unknown' (pre-profile exporters) stays accepted, as export_records(profile=)
    already allowed; a record declaring another profile is never binding evidence, even with a matching hash.
    excluded rows name the record, its profile and every FBX it claims, so the caller can report them.
    """
    accepted, excluded = [], []
    for label, meta in records:
        if meta.get('profile') in (None, 'unknown', profile):
            accepted.append((label, meta))
            continue
        files = set(meta.get('fbx_records', {})) | set(meta.get('exported_sha256', {})) | set(meta.get('exported_files', []))
        excluded.append({'record': label, 'profile': meta['profile'], 'files': sorted(files)})
    return accepted, excluded


def wrong_profile_problems(members, excluded, profile):
    """One problem per archive member claimed by a record of another profile (#1844); never resolved by choice."""
    names = {m['name'].casefold(): m['name'] for m in members}
    return [f"{names[f.casefold()]}: recorded in {row['record']} with profile {row['profile']!r}; a "
            f"{row['profile']} export record is not {profile.upper()} binding evidence even when its SHA-256 matches "
            f"(#1844); re-export with an explicit {profile} profile"
            for row in excluded for f in row['files'] if f.casefold() in names]


def export_binding(pkg, members, records, *, excluded_files=(), include_file=None):
    """Compare planned FBX with export records within the caller's archive scope.

    include_file scopes claims, not existing members: deleted exports in that scope
    must still be reported missing. CLI callers retain the complete record scope.
    """
    claims = {}
    excluded = {n.casefold() for n in excluded_files}
    for label, meta in records:
        hashes = {}
        for name, rec in meta.get('fbx_records', {}).items():
            hashes.setdefault(name, set()).add(rec['fbx_sha256'])
        for name, sha in meta.get('exported_sha256', {}).items():
            hashes.setdefault(name, set()).add(sha)
        for name in meta.get('exported_files', []):
            hashes.setdefault(name, set())
        for name, values in hashes.items():
            if name.casefold() in excluded or (include_file is not None and not include_file(name)):
                continue
            for sha in values or {None}:
                claims.setdefault(name, set()).add((label, sha))
    labels = [label for label, _ in records]
    if not claims:
        names = ', '.join(m['name'] for m in members if m['name'].lower().endswith('.fbx'))
        return ({'records': labels, 'members': []},
                [f'{names}: export_meta records no exported FBX (no fbx_records / exported_files in {labels}): the ZIP cannot '
                 'be bound to the export; re-export with a current exporter or pass --meta'])
    fbx = {m['name']: file_sha256(Path(pkg) / m['name']) for m in members if m['name'].lower().endswith('.fbx')}
    rows, problems = [], []
    for name in [m['name'] for m in members if m['name'] in fbx] + sorted(set(claims) - set(fbx)):
        have = fbx.get(name)
        recorded_in = sorted({label for label, _ in claims.get(name, ())})
        wants = {sha for _, sha in claims.get(name, ())}
        want = next(iter(wants)) if len(wants) == 1 else None
        if name not in claims:
            status = 'not_recorded'
            problems.append(f'{name}: FBX in the package is not recorded in any export record {labels} '
                            '(foreign file added after export?)')
        elif len(wants) > 1:
            status = 'recorded_conflict'
            problems.append(f'{name}: recorded twice with different SHA-256 {sorted(claims[name], key=str)}')
        elif name not in fbx:
            status = 'missing'
            problems.append(f'{name}: recorded in {recorded_in} but missing from the package')
        elif want is None:
            status = 'hash_not_recorded'
            problems.append(f'{name}: recorded in {recorded_in} with no recorded SHA-256; re-export so '
                            'record_export stores exported_sha256')
        elif want != have:
            status = 'hash_mismatch'
            problems.append(f'{name}: SHA-256 {have} differs from {recorded_in} {want} (file changed after export)')
        else:
            status = 'match'
        rows.append({'name': name, 'recorded_sha256': want, 'zip_sha256': have, 'status': status,
                     'recorded_in': recorded_in})
    return {'records': labels, 'members': rows}, problems


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key {key!r}')
        result[key] = value
    return result


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_fbx_records(records):
    """fbx_records (#1342): exact FBX filename -> {bounds_m, fbx_sha256} of the exported bytes.

    bounds_m is the world AABB [[min xyz], [max xyz]] in metres of the render (non-UCX) geometry in the
    exported frame; V013 (twinqa.scene.z_bounds_finding) compares its Z with the FBX readback.
    """
    if not isinstance(records, dict) or not records:
        raise ValueError('export_meta fbx_records must be a nonempty object')
    for name, record in records.items():
        if not isinstance(name, str) or FBX_NAME.fullmatch(name) is None:
            raise ValueError(f'export_meta fbx_records unsupported FBX name {name!r}')
        if not isinstance(record, dict) or set(record) != {'bounds_m', 'fbx_sha256'}:
            raise ValueError(f'export_meta fbx_records.{name} must hold exactly bounds_m and fbx_sha256')
        if not isinstance(record['fbx_sha256'], str) or SHA256.fullmatch(record['fbx_sha256']) is None:
            raise ValueError(f'export_meta fbx_records.{name}.fbx_sha256 must be 64 lowercase hex digits')
        bounds = record['bounds_m']
        if (not isinstance(bounds, list) or len(bounds) != 2
                or any(not isinstance(v, list) or len(v) != 3 or not all(_finite(c) for c in v) for v in bounds)):
            raise ValueError(f'export_meta fbx_records.{name}.bounds_m requires finite [[min xyz], [max xyz]]')
        if any(bounds[0][i] > bounds[1][i] for i in range(3)):
            raise ValueError(f'export_meta fbx_records.{name}.bounds_m is reversed')
    if len({n.casefold() for n in records}) != len(records):
        raise ValueError('export_meta fbx_records has case-duplicated FBX names')
    return records


def validate_meta(meta):
    if not isinstance(meta, dict):
        raise ValueError('export_meta must be an object')
    missing = REQUIRED - meta.keys()
    if missing:
        raise ValueError(f'export_meta missing fields: {sorted(missing)}')
    extra = meta.keys() - REQUIRED - OPTIONAL
    if extra:
        raise ValueError(f'export_meta unknown keys: {sorted(extra)}')
    address = meta['address']
    if not isinstance(address, str) or re.fullmatch(r'[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*', address) is None:
        raise ValueError('export_meta address must be a Latin/digit/underscore token or unknown')
    top = meta['h_otn_model_max_z_m']
    if top != 'unknown' and (type(top) not in (int, float) or not math.isfinite(top)):
        raise ValueError('export_meta h_otn_model_max_z_m must be finite or unknown')
    if not isinstance(meta['thumbnail'], str) or not meta['thumbnail'].strip():
        raise ValueError('export_meta thumbnail must be a path or unknown')
    if 'profile' in meta and meta['profile'] not in ('npm', 'vpm', 'unknown'):
        raise ValueError(f"export_meta unsupported profile {meta['profile']!r}")
    if 'delivery' in meta and meta['delivery'] is not False:
        raise ValueError(f"export_meta delivery may only be false (a non-delivery marker, #2025), got "
                         f"{meta['delivery']!r}; packaging never certifies delivery")
    if 'exported_files' in meta:
        files = meta['exported_files']
        if not isinstance(files, list) or not files:
            raise ValueError('export_meta exported_files must be nonempty')
        for name in files:
            if not isinstance(name, str) or re.fullmatch(r'[A-Za-z0-9_]+\.fbx', name) is None:
                raise ValueError(f'export_meta unsupported exported_files member {name!r}')
        if len(set(n.casefold() for n in files)) != len(files):
            raise ValueError('export_meta duplicated exported_files')
    if 'exported_sha256' in meta:
        hashes = meta['exported_sha256']
        if 'exported_files' not in meta or not isinstance(hashes, dict) or set(hashes) != set(meta['exported_files']):
            raise ValueError('export_meta exported_sha256 must map exactly the exported_files names (#1637)')
        if any(not isinstance(v, str) or SHA256.fullmatch(v) is None for v in hashes.values()):
            raise ValueError('export_meta exported_sha256 values must be 64 lowercase hex digits (#1637)')
    if 'fbx' in meta and (not isinstance(meta['fbx'], str) or not meta['fbx'].strip()):
        raise ValueError('export_meta fbx must be a nonempty path')
    if 'master_sha256' in meta and (not isinstance(meta['master_sha256'], str)
                                    or SHA256.fullmatch(meta['master_sha256']) is None):
        raise ValueError('export_meta master_sha256 must be 64 lowercase hex digits (#1505)')
    for key in ('main_tris', 'glass_tris', 'ucx', 'ucx_tris'):
        if key in meta and (type(meta[key]) is not int or meta[key] < 0):
            raise ValueError(f'export_meta {key} must be a nonnegative integer')
    for key in ('pivot_revit_internal_m', 'bbox_after_pivot'):
        if key not in meta:
            continue
        vectors = [meta[key]] if key == 'pivot_revit_internal_m' else meta[key]
        if not isinstance(vectors, list) or len(vectors) != (1 if key == 'pivot_revit_internal_m' else 2):
            raise ValueError(f'export_meta {key} has invalid dimensions')
        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != 3 or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector):
                raise ValueError(f'export_meta {key} requires finite xyz vectors')
        if key == 'bbox_after_pivot' and any(vectors[0][i] > vectors[1][i] for i in range(3)):
            raise ValueError('export_meta bbox_after_pivot is reversed')
    if 'fbx_records' in meta:
        records = validate_fbx_records(meta['fbx_records'])
        if 'fbx' in meta and re.split(r'[\\/]', meta['fbx'])[-1] not in records:
            raise ValueError(f"export_meta fbx_records does not name the exported fbx {meta['fbx']!r}")
        if 'exported_files' in meta and set(records) != set(meta['exported_files']):
            raise ValueError('export_meta fbx_records names differ from exported_files')
    if 'provenance' in meta:
        prov = meta['provenance']
        fields = set(meta) - {'provenance'}
        if not isinstance(prov, dict) or set(prov) != fields:
            raise ValueError(f'export_meta provenance must name exactly {sorted(fields)}')
        for key, source in prov.items():
            if not isinstance(source, str) or not source.strip():
                raise ValueError(f'export_meta provenance.{key} must name its source/question')
    return meta


def load_meta(path):
    try:
        return validate_meta(json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique_object))
    except (ValueError, OSError) as exc:
        raise ValueError(f'export_meta {path}: {exc}') from exc


def load_package_meta(package_dir, explicit=None):
    """Nearest canonical record, unique non-light FBX sidecar, then historical parent.

    Multiple independent sidecars require explicit selection; never choose the first entry.
    Metadata identifies an exporter/naming token, not whole-package QA or a survey datum.
    """
    return load_meta(address_meta_path(package_dir, explicit, prefer_oks=False))


def fbx_record(fbx, bounds_m):
    """One fbx_records value: caller-measured world bounds_m and SHA-256 of the FBX bytes as written.

    Call after the FBX is exported; dependency-free so headless Blender exporters can import it.
    """
    import hashlib
    fbx = Path(fbx)
    if not fbx.is_file():
        raise ValueError(f'exported FBX missing: {fbx}')
    record = {'bounds_m': [[float(c) if _finite(c) else c for c in v] for v in bounds_m],
              'fbx_sha256': hashlib.sha256(fbx.read_bytes()).hexdigest()}
    validate_fbx_records({fbx.name: record})
    return record


def z_meta_mapping(data):
    """validate_package --export-meta input -> {FBX filename: {bounds_m, fbx_sha256}} (#1342 adapter).

    An exporter record (ExportMeta, has `address`) yields its validated fbx_records; one without them
    (pre-#1342 exporter) is refused, not silently turned into not_run. Anything else is the
    hand-written per-FBX mapping and passes through to V013, which fails it closed when malformed.
    """
    if isinstance(data, dict) and 'address' in data:
        meta = validate_meta(data)
        if 'fbx_records' not in meta:
            raise ValueError('export_meta has no fbx_records (pre-#1342 exporter): re-export the FBX '
                             'or pass a per-FBX {bounds_m, fbx_sha256} mapping')
        return meta['fbx_records']
    return data


def load_z_meta(path):
    """Read --export-meta strictly (duplicate keys, NaN/inf refused) and adapt it with z_meta_mapping."""
    def constant(token):
        raise ValueError(f'non-finite JSON number {token}')
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique_object,
                          parse_constant=constant)
        return z_meta_mapping(data)
    except (ValueError, OSError) as exc:
        raise ValueError(f'export_meta {path}: {exc}') from exc


def write_meta(path, meta):
    """Exclusive creation: validate all data before any write; never replace a source/delivery."""
    validate_meta(meta)
    text = json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    with open(path, 'x', encoding='utf-8') as fh:
        fh.write(text)


DELIVERY_PROFILES = ('npm', 'vpm')


def pop_profile_option(argv):
    """Remove one `--profile npm|vpm` (or `--profile=...`) from positional exporter args -> (rest, profile|None)."""
    rest, profile, i = [], None, 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--profile' or arg.startswith('--profile='):
            if profile is not None:
                raise ValueError('--profile given more than once')
            if arg == '--profile':
                if i + 1 >= len(argv):
                    raise ValueError('--profile needs a value: npm or vpm')
                value, i = argv[i + 1], i + 2
            else:
                value, i = arg.split('=', 1)[1], i + 1
            if value not in DELIVERY_PROFILES:
                raise ValueError(f'--profile must be npm or vpm, got {value!r}')
            profile = value
            continue
        rest.append(arg)
        i += 1
    return rest, profile


def resolve_export_profile(explicit, fbx, *, legacy_default, source):
    """Delivery profile for an exporter's record -> (profile, provenance) (#1844).

    explicit: the caller's npm/vpm choice. Authoritative metadata, when present, is the canonical package record
    <FBX dir>/export_meta.json (the address record package_npm reads first); a declared npm/vpm there that differs
    from the profile to be written is refused, never resolved by choice. legacy_default is what the exporter wrote
    before it took a profile; it is used only without an explicit choice and says so in the provenance. The
    profile is never guessed from the file name, UV or triangle counts.
    """
    if explicit is not None and explicit not in DELIVERY_PROFILES:
        raise ValueError(f'export profile must be npm or vpm, got {explicit!r}')
    if explicit is None and legacy_default not in DELIVERY_PROFILES:
        raise ValueError(f'no explicit export profile and no legacy_default (got {legacy_default!r})')
    chosen = explicit if explicit is not None else legacy_default
    canonical = Path(fbx).resolve().parent / 'export_meta.json'
    declared = load_meta(canonical).get('profile') if os.path.lexists(canonical) else None
    if declared in DELIVERY_PROFILES and declared != chosen:
        how = 'explicit' if explicit is not None else 'legacy default (no --profile)'
        raise ValueError(f'export profile {chosen!r} ({how}) contradicts {canonical} profile {declared!r}; '
                         'pass the matching --profile or export into another folder')
    why = (f'{source}: explicit exporter profile argument' if explicit is not None else
           f'{source}: legacy default {chosen!r} of an exporter call without a --profile argument (#1844); '
           'pass --profile npm|vpm')
    if declared == chosen:
        why += f'; matches {canonical.name} profile'
    return chosen, why


def pop_methods_only_option(argv):
    """Remove one bare `--methods-only` flag from positional exporter args -> (rest, bool) (#2025)."""
    rest, found = [], False
    for arg in argv:
        if arg.startswith('--methods-only='):
            raise ValueError(f'--methods-only takes no value, got {arg!r}')
        if arg == '--methods-only':
            if found:
                raise ValueError('--methods-only given more than once')
            found = True
            continue
        rest.append(arg)
    return rest, found


def non_delivery_problems(members, records):
    """One problem per packed FBX claimed by a record carrying the `delivery: false` marker (#2025).

    The marker binds by the FBX names the record claims (fbx_records / exported_sha256 / exported_files), never by
    the directory, the file name or a legacy-default profile; it is refused even when the recorded hash matches.
    """
    names = {m['name'].casefold(): m['name'] for m in members if m['name'].lower().endswith('.fbx')}
    problems = []
    for label, meta in records:
        if meta.get('delivery') is not False:
            continue
        files = set(meta.get('fbx_records', {})) | set(meta.get('exported_sha256', {})) | set(meta.get('exported_files', []))
        why = meta.get('provenance', {}).get('delivery', 'no reason recorded')
        problems += [f'{names[f.casefold()]}: recorded in {label} as a non-delivery export (delivery: false; {why}); '
                     'it is never packaged as a delivery (#2025)' for f in sorted(files) if f.casefold() in names]
    return problems


def record_export(fbx, *, source, top: float | str = 'unknown', thumbnail='unknown', metadata_path=None, address=None,
                  profile=None, master=None, master_sha256=None, profile_provenance=None, delivery=None,
                  delivery_provenance=None):
    """Record only caller measurements and filename facts; never infer a legal address/datum.

    Per-FBX sidecars allow several exports in one directory without overwriting metadata.
    A command producing a single package can explicitly request canonical export_meta.json.
    master (#1505): the master file the FBX was derived from; its SHA-256 is stored, not only a path. master_sha256
    is the hash the exporter read before opening it: a different hash now is `master_changed_during_export`.
    delivery (#2025): only False, with delivery_provenance naming why the export is never a delivery (Methods-only).
    """
    import hashlib
    if ((delivery is None) != (delivery_provenance is None) or (delivery is not None and delivery is not False)
            or (delivery_provenance is not None and not str(delivery_provenance).strip())):
        raise ValueError('export_meta delivery marker needs delivery=False and a delivery_provenance reason (#2025)')
    fbx = Path(fbx)
    if not fbx.is_file():
        raise ValueError(f'exported FBX missing: {fbx}')
    master_hash = None
    if master is not None:
        if not Path(master).is_file():
            raise ValueError(f'export_meta: no master file {master}')
        master_hash = hashlib.sha256(Path(master).read_bytes()).hexdigest()
        if master_sha256 is not None and master_hash != master_sha256:
            raise ValueError(f'master_changed_during_export: {master} was {str(master_sha256)[:12]} when the export '
                             f'started, now {master_hash[:12]}')
    match_vpm = re.fullmatch(r'SM_([A-Za-z0-9_]+)\.fbx', fbx.name)
    match_npm = re.fullmatch(r'[0-9]{4}_([A-Za-z0-9_]+)_(?:0[1-9]|1[0-9]|20|Ground)\.fbx', fbx.name)
    match = match_vpm or match_npm
    record = {'address': address if address is not None else match.group(1) if match else 'unknown',
              'h_otn_model_max_z_m': top, 'thumbnail': str(thumbnail),
              'profile': profile if profile is not None else 'vpm' if match_vpm else 'npm' if match_npm else 'unknown',
              'exported_files': [fbx.name],
              'exported_sha256': {fbx.name: hashlib.sha256(fbx.read_bytes()).hexdigest()}}
    record['provenance'] = {
        'address': f'{fbx.name}: naming token only, not a certified legal address; question: confirm address token' if match else 'unknown; question: provide sourced address token',
        'h_otn_model_max_z_m': f'{source}: export-frame render-geometry top' if top != 'unknown' else 'unknown; question: supply measured export-frame render top',
        'thumbnail': str(thumbnail) if str(thumbnail) != 'unknown' else 'unknown; question: supply a sourced 256x256 JPEG',
        'profile': f'{fbx.name}: filename grammar (not delivery QA)',
        'exported_files': f'{source}: completed exporter output',
        'exported_sha256': f'{fbx.name}: SHA-256 of the FBX bytes when the export was recorded (#1637)'}
    if address is not None:
        record['provenance']['address'] = f'{source}: explicit exporter address argument (naming token, not legal-address approval)'
    if profile is not None:
        record['provenance']['profile'] = f'{source}: explicit exporter profile argument'
    if profile_provenance is not None:  # resolve_export_profile: explicit vs legacy default, package-record check
        if profile is None:
            raise ValueError('profile_provenance needs an explicit profile')
        record['provenance']['profile'] = str(profile_provenance)
    if delivery is False:
        record['delivery'] = False
        record['provenance']['delivery'] = str(delivery_provenance)
    if master_hash is not None:
        record['master_sha256'] = master_hash
        record['provenance']['master_sha256'] = f'{master}: SHA-256 of the master file at export time (#1505)'
    path = Path(metadata_path) if metadata_path is not None else fbx.with_suffix(fbx.suffix + '.export_meta.json')
    write_meta(path, record)
    return path


def parse_top(raw):
    """CLI --top: 'unknown' or a finite float; NaN/inf/overflow/garbage are refused, never recorded."""
    if raw == 'unknown':
        return raw
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f'--top must be a finite number or unknown, got {raw!r}') from None
    if not math.isfinite(value):
        raise ValueError(f'--top must be a finite number or unknown, got {raw!r}')
    return value


def main(argv=None):
    """`check PATH` (also the legacy bare `PATH`) validates; `record FBX --source S` writes a new sidecar.

    Called by `agr export-meta` (src/dt_ai/cli/agr.py) and importable inside 3ds Max (AGR Tools, no deps).
    """
    import os
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['record']:
        ap = argparse.ArgumentParser(prog='agr export-meta record', description='Write a NEW export_meta sidecar.')
        ap.add_argument('fbx')
        ap.add_argument('--source', required=True, help='what produced the FBX (provenance)')
        ap.add_argument('--top', default='unknown', help='measured export-frame render top, m, or unknown')
        ap.add_argument('--thumbnail', default='unknown')
        ap.add_argument('--address')
        ap.add_argument('--profile', choices=('npm', 'vpm', 'unknown'))
        ap.add_argument('--out', help='default: <FBX>.export_meta.json; never replaced')
        args = ap.parse_args(argv[1:])
        top = parse_top(args.top)
        if args.out is not None:
            fbx, out = Path(args.fbx), Path(args.out)
            if out.suffix.lower() != '.json':
                raise ValueError(f'--out must be a .json file, got {out}')
            if os.path.abspath(out) == os.path.abspath(fbx) or (out.exists() and fbx.exists() and os.path.samefile(out, fbx)):
                raise ValueError(f'--out {out} resolves to the input FBX')
        path = record_export(args.fbx, source=args.source, top=top, thumbnail=args.thumbnail,
                             metadata_path=args.out, address=args.address, profile=args.profile)
        print(f'export_meta written: {path}')
        return 0
    if argv[:1] == ['check']:
        argv = argv[1:]
    ap = argparse.ArgumentParser(prog='agr export-meta check', description=__doc__)
    ap.add_argument('path')
    args = ap.parse_args(argv)
    load_meta(args.path)
    print(f'export_meta valid: {args.path}')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        raise SystemExit(f'refused: {exc}')
