"""Read-only scope diagnosis for saved reveals fingerprints; does not run the scorer.

new-case: pre-score one-tower scope and aggregate bbox diagnostics (#2389).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path


class ScopeError(ValueError):
    """Unusable scope evidence."""


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ScopeError(f'duplicate JSON key {key!r}')
        result[key] = value
    return result


def reject_constant(value):
    raise ScopeError(f'non-finite JSON constant {value}')


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        reject_constant(token)
    return value


def snapshot(path):
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_keys,
                          parse_constant=reject_constant, parse_float=finite_float)
        if not isinstance(data, dict):
            raise ScopeError('expected a JSON object')
    except (ValueError, RecursionError) as exc:
        raise ScopeError(f'{path}: invalid JSON: {exc}') from exc
    return data, hashlib.sha256(raw).hexdigest()


def inventory(fp, digest):
    objects = fp.get('objects')
    faces = fp.get('faces')
    if not isinstance(objects, list) or not objects or not isinstance(faces, list) or not faces:
        raise ScopeError('expected nonempty objects and faces lists')
    members = {}
    for index, obj in enumerate(objects):
        name = obj.get('name') if isinstance(obj, dict) else None
        if not isinstance(name, str) or not name.endswith(('_Main', '_MainGlass')):
            raise ScopeError(f'objects[{index}]: unsupported member {name!r}')
        tower = name.removesuffix('Glass')
        if tower == '_Main' or name in members:
            raise ScopeError(f'objects[{index}]: invalid or duplicate member {name!r}')
        count = obj.get('faces')
        if type(count) is not int or count <= 0:
            raise ScopeError(f'{name}: invalid declared face count')
        members[name] = {'tower': tower, 'declared': count, 'faces': 0,
                         'min_m': [math.inf] * 3, 'max_m': [-math.inf] * 3}

    names = list(members)
    for index, face in enumerate(faces):
        owner = face.get('o') if isinstance(face, dict) else None
        if type(owner) is not int or not 0 <= owner < len(names):
            raise ScopeError(f'face {index}: unmapped object index {owner!r}')
        name = names[owner]
        vertices = face.get('v')
        if not isinstance(vertices, list) or len(vertices) < 3 or not isinstance(face.get('label'), str):
            raise ScopeError(f'{name}: malformed face {index}')
        member = members[name]
        member['faces'] += 1
        for point in vertices:
            if not isinstance(point, list) or len(point) != 3:
                raise ScopeError(f'{name}: malformed vertex in face {index}')
            for axis, value in enumerate(point):
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ScopeError(f'{name}: expected finite coordinate in face {index}')
                member['min_m'][axis] = min(member['min_m'][axis], value)
                member['max_m'][axis] = max(member['max_m'][axis], value)

    towers = {}
    for name, member in sorted(members.items()):
        if member['faces'] != member.pop('declared'):
            raise ScopeError(f'{name}: face count mismatch')
        tower = member['tower']
        if tower not in members:
            raise ScopeError(f'{name}: missing body {tower}')
        towers.setdefault(tower, []).append(name)
    for name in towers:
        spans = [hi - lo for lo, hi in zip(members[name]['min_m'], members[name]['max_m'])]
        if not all(math.isfinite(span) and span > 0 for span in spans):
            raise ScopeError(f'{name}: expected finite positive body spans')
        towers[name] = {'members': towers[name], 'body_xy_span_m': spans[:2]}

    lo = [min(m['min_m'][a] for m in members.values()) for a in range(3)]
    hi = [max(m['max_m'][a] for m in members.values()) for a in range(3)]
    if not all(math.isfinite(h - l) for l, h in zip(lo, hi)):
        raise ScopeError('non-finite aggregate span')
    owners = [sorted(name for name, m in members.items() if m['max_m'][a] == hi[a])
              for a in range(3)]
    return {'sha256': digest, 'towers': towers, 'objects': members,
            'min_m': lo, 'max_m': hi, 'max_owners': owners}


def validate_binding(binding, reference, candidate):
    if set(binding) != {'reference', 'candidate', 'evidence'}:
        raise ScopeError('binding requires reference, candidate and evidence')
    if not isinstance(binding['evidence'], str) or not binding['evidence'].strip():
        raise ScopeError('binding requires an evidence citation supplied by the caller')
    for side, source in (('reference', reference), ('candidate', candidate)):
        record = binding[side]
        if (not isinstance(record, dict) or set(record) != {'sha256', 'tower'}
                or record['sha256'] != source['sha256']):
            raise ScopeError(f'binding {side}: missing or stale SHA-256')
        tower = record['tower']
        if not isinstance(tower, str) or tower not in source['towers']:
            raise ScopeError(f'binding {side}: unknown tower {tower!r}')


def diagnose(reference, candidate, binding):
    refs, cands = reference['towers'], candidate['towers']
    # Exact XY spans are a sufficient lookalike witness only, never a match test.
    lookalikes = []
    if len(cands) == 1:
        candidate_span = next(iter(cands.values()))['body_xy_span_m']
        lookalikes = [name for name, tower in refs.items() if tower['body_xy_span_m'] == candidate_span]
    if binding is not None:
        validate_binding(binding, reference, candidate)
    if len(refs) == len(cands) == 1 and binding is not None:
        status, reason = 'confirmed_pair', 'explicit_binding_of_isolated_inputs'
    elif len(lookalikes) > 1:
        status, reason = 'ambiguous', 'multiple_exact_xy_lookalikes'
    else:
        status = 'incomparable'
        reason = 'reference_or_candidate_is_not_one_tower' if len(refs) != 1 or len(cands) != 1 else 'no_explicit_binding'
    delta = [r - c for r, c in zip(reference['max_m'], candidate['max_m'])]
    if not all(math.isfinite(value) for value in delta):
        raise ScopeError('non-finite aggregate max delta')
    confirmed = status == 'confirmed_pair'
    return {'status': status, 'reason': reason,
            'message': 'Explicitly bound scope (not a frame or geometry certificate)' if confirmed else 'сравнение некорректно',
            'pair': binding if confirmed else None, 'exact_xy_lookalikes': lookalikes,
            'aggregate_max_delta_m': delta, 'reference': reference, 'candidate': candidate}


def require_distinct(paths):
    for left, right in itertools.combinations(paths, 2):
        if left.samefile(right):
            raise ScopeError(f'duplicate input file: {left} and {right}')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Read-only reveals fingerprint scope diagnosis.', allow_abbrev=False)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--binding', type=Path, help='Caller-supplied SHA-256-bound scope citation')
    args = parser.parse_args(argv)
    paths = [args.reference, args.candidate] + ([args.binding] if args.binding is not None else [])
    try:
        require_distinct(paths)
        inventories, digests = [], []
        for path in paths[:2]:
            fp, digest = snapshot(path)
            try:
                inventories.append(inventory(fp, digest))
            except (ScopeError, OverflowError) as exc:
                raise ScopeError(f'{path}: {exc}') from exc
            digests.append(digest)
            del fp
        if digests[0] == digests[1]:
            raise ScopeError('reference and candidate have identical fingerprint bytes')
        binding = None
        if args.binding is not None:
            binding, digest = snapshot(args.binding)
            digests.append(digest)
        reference, candidate = inventories
        result = diagnose(reference, candidate, binding)
        require_distinct(paths)
        for path, digest in zip(paths, digests):
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ScopeError(f'input changed while diagnosing: {path}')
        # stdout only: no destination option or temporary file.
        print(json.dumps(result, allow_nan=False, sort_keys=True))
        return 0 if result['status'] == 'confirmed_pair' else 1
    except (OSError, ScopeError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
