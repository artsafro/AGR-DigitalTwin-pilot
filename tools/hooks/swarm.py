"""new-case: coordinator-owned part writers and advisory output boundaries (#1450).

One coordinator publishes snapshots atomically; a lock refuses overlapping updates.
This is a routing guard, not a shell sandbox or an execution/launch transaction.
"""
import argparse
from fractions import Fraction
from graphlib import TopologicalSorter
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile

TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*\Z')
STATUSES = {'active', 'completed', 'failed'}
FILE_TOOLS = {'Write', 'Edit', 'NotebookEdit', 'write_to_file', 'replace_file_content'}
SHELL_TOOLS = {'Bash', 'PowerShell', 'run_command', 'shell', 'exec_command', 'local_shell'}


def absolute_root(value):
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        raise ValueError('output root must be an absolute non-drive-root path')
    root = Path(value)
    if not root.is_absolute():
        raise ValueError('output root must be absolute')
    root = root.resolve()
    if root == Path(root.anchor):
        raise ValueError('output root cannot be a drive/filesystem root')
    return root


def token(value, name):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError(f'invalid {name}: {value!r}')
    return value


def validate(data, root):
    if not isinstance(data, dict) or set(data) != {'output_root', 'writers'}:
        raise ValueError('registry requires output_root and writers')
    if absolute_root(data['output_root']) != root:
        raise ValueError('registry output_root differs from the bound build root')
    rows = data['writers']
    if not isinstance(rows, list) or not rows:
        raise ValueError('registry writers must be a nonempty list')
    parts, agents = set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'part', 'agent_id', 'kind', 'status'}:
            raise ValueError('partial/unsupported writer entry')
        part, agent = token(row['part'], 'part'), token(row['agent_id'], 'agent id')
        if row['kind'] not in ('workflow', 'background') or not isinstance(row['status'], str) or row['status'] not in STATUSES:
            raise ValueError(f'unsupported kind/status for {part}')
        if part.casefold() in parts or agent in agents:
            raise ValueError(f'duplicate part or agent: {part}/{agent}')
        parts.add(part.casefold())
        agents.add(agent)
    return rows


def registry_dir(root):
    folder = root / '_swarm'
    if folder.resolve() != folder:
        raise ValueError('redirected registry directory')
    return folder


def load(root):
    path = registry_dir(root) / 'writers.json'
    if path.is_symlink():
        raise ValueError('redirected registry')
    return validate(json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_keys), root)


def check_message(args, root_value):
    """Return a denial reason, or None for the current active background owner."""
    try:
        if not isinstance(args, dict):
            raise ValueError('message input must be an object')
        root = absolute_root(root_value)
        rows = load(root)  # fresh read for EVERY SendMessage; no cached ownership
        recipient = args.get('recipient', args.get('to'))
        token(recipient, 'recipient')
        headers = []
        for field in ('message', 'content'):
            text = args.get(field, '')
            if not isinstance(text, str):
                raise ValueError(f'{field} must be a string')
            found = re.findall(r'^Part: ([A-Za-z0-9][A-Za-z0-9_.-]*)\s*$', text, re.MULTILINE)
            if len(found) > 1:
                raise ValueError('ambiguous/conflicting Part header')
            headers.extend(found)
        part = args.get('part') or (headers[0] if headers else None)
        token(part, 'part')
        if any(header != part for header in headers):
            raise ValueError('ambiguous/conflicting Part header')
        if 'recipient' in args and 'to' in args and args['recipient'] != args['to']:
            raise ValueError('conflicting recipient/to')
        owner = next((r for r in rows if r['agent_id'] == recipient), None)
        if owner is None:
            raise ValueError(f'unregistered recipient {recipient}')
        if owner['kind'] != 'background':
            raise ValueError(f'workflow recipient {recipient}: do not SendMessage; use workflow results')
        if owner['part'] != part or owner['status'] != 'active':
            raise ValueError(f'{recipient} is not the active background owner of {part}')
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        return f'swarm: SendMessage refused: {exc}'
    return None


def write_warning(tool, args, root_value, cwd):
    """Conservative lexical shell advisory; file targets use resolved containment."""
    if tool in FILE_TOOLS | SHELL_TOOLS and not isinstance(args, dict):
        return 'swarm warning: write destination unresolved; tool input must be an object'
    if tool in FILE_TOOLS:
        targets = [args.get('file_path') or args.get('notebook_path') or args.get('TargetFile')]
    elif tool in SHELL_TOOLS:
        command = args.get('command', args.get('CommandLine', ''))
        if not isinstance(command, str) or not re.search(
                r'>|\b(mkdir|copy|cp|out-file|set-content|write\w*|save\w*|export\w*)\b|open\s*\(',
                command, re.IGNORECASE):
            return None
        targets = re.findall(r'[A-Za-z]:[/\\][^\s\"\'<>|;,()]*|(?<![\w:])/(?:[^\s\"\'<>|;,()]+)', command)
        if not targets:
            return 'swarm warning: shell write destination unresolved; use the absolute output root'
    else:
        return None
    try:
        root = absolute_root(root_value)
        for target in targets:
            if not isinstance(target, str) or not target:
                raise ValueError('missing write destination')
            path = Path(target)
            if not path.is_absolute() and PureWindowsPath(target).drive:
                raise ValueError("foreign drive outside local build root")
            if not path.is_absolute():
                path = Path(cwd or os.getcwd()) / path
            path.resolve().relative_to(root)
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        return f'swarm warning: write outside job build root (or invalid root): {targets!r}; {exc}'
    return None


def register(root_value, part, agent_id, kind, status):
    root = absolute_root(root_value)
    row = {'part': token(part, 'part'), 'agent_id': token(agent_id, 'agent id'),
           'kind': kind, 'status': status}
    validate({'output_root': str(root), 'writers': [row]}, root)
    folder = registry_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    # Reject junction/symlink redirection out of the declared build root.
    folder.resolve().relative_to(root)
    lock = folder / 'writers.lock'
    lock.open('x', encoding='utf-8').close()
    tmp = None
    try:
        path = folder / 'writers.json'
        rows = load(root) if path.exists() else []
        previous = next((r for r in rows if r['part'] == part), None)
        if previous and previous['status'] == 'active' and (
                previous['agent_id'] != agent_id or previous['kind'] != kind):
            raise ValueError(f'part {part} already has an active writer')
        if (_receipt(root, part).exists() and
                (not previous or (previous['status'] != 'active' and row != previous))):
            raise ValueError('retry a submitted part in a fresh build root')
        rows = [r for r in rows if r['part'] != part] + [row]
        data = {'output_root': str(root), 'writers': rows}
        validate(data, root)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder,
                                         prefix='writers-', suffix='.partial', delete=False) as stream:
            tmp = Path(stream.name)
            json.dump(data, stream, indent=2)
            stream.write('\n')
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        # Release only the lock we created (never a pre-existing foreign lock).
        lock.unlink()
    return (f'Part: {part}\nOutput root: {root}\n'
            f'Environment: AGR_SWARM_BUILD_ROOT={root}; AGR_SWARM_AGENT_ID={agent_id}\n'
            'Write only under this output root. Do not create drive-root scratch folders.')


def _receipt(root, part):
    path = registry_dir(root) / f'result-{token(part, "part")}.json'
    if path.is_symlink():
        raise ValueError('redirected receipt')
    return path


def _artifact(root, path):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_relative_to(root):
        raise ValueError('expected absolute artifact under the build root without links')
    if path.is_relative_to(root / '_swarm') or not path.is_file() or not path.stat().st_size:
        raise ValueError('expected a nonempty output file outside the registry')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def receipt(root, part, agent, artifact):
    """One result per part in a fresh build. Only the coordinator changes writer state."""
    path = _receipt(root, part)
    if not any(r['part'] == part and r['agent_id'] == agent and r['status'] == 'active' for r in load(root)):
        raise ValueError('only the active owner can submit a result')
    data = dict(part=part, agent_id=agent, path=artifact, sha256=_artifact(root, artifact))
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream)
    return data


def collect(root):
    """Check receipt delivery and byte identity, independently of model quality."""
    rows = load(root)
    results, owners = [], {}
    for row in rows:
        item = dict(row, received=False)
        results.append(item)
        if row['status'] != 'completed':
            item['reason'] = row['status']
            continue
        try:
            path = _receipt(root, row['part'])
            data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_keys)
            if not isinstance(data, dict) or set(data) != {'part', 'agent_id', 'path', 'sha256'}:
                raise ValueError('invalid receipt')
            if any(data[k] != row[k] for k in ('part', 'agent_id')):
                raise ValueError('receipt owner mismatch')
            if _artifact(root, data['path']) != data['sha256']:
                raise ValueError('artifact digest mismatch')
            stat = Path(data['path']).stat()
            identity = (stat.st_dev, stat.st_ino) if stat.st_ino else Path(data['path'])
            if identity in owners:
                owners[identity].update(received=False, reason='artifact claimed by multiple parts')
                raise ValueError('artifact claimed by multiple parts')
            owners[identity] = item
            item.update(received=True, path=data['path'], sha256=data['sha256'])
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            item['reason'] = str(exc)
    if load(root) != rows:
        raise ValueError('registry changed during collection')
    return {'complete': all(row['received'] for row in results), 'parts': results}


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key in JSON")
    return result


def _natural(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"expected integer >= {minimum}")
    return value


def _names(names):
    if (not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("expected distinct nonempty names")
    return set(names)


def ready_tasks(tasks, completed, workers, policy):
    """Plan one dispatch round between batches of verified successes."""
    _natural(workers, 1)
    if not isinstance(tasks, dict) or policy not in ("screen", "throughput"):
        raise ValueError("expected tasks and screen or throughput policy")
    names, done = _names(list(tasks)), _names(completed)
    if not done <= names:
        raise ValueError("unknown completion")
    deps, priority, critical = {}, {}, {}
    for name, row in tasks.items():
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("expected [seconds, failure percent, prerequisites]")
        seconds, failure, parents = row
        critical[name] = _natural(seconds, 1)
        if _natural(failure) > 100:
            raise ValueError("invalid failure probability")
        priority[name] = Fraction(failure, seconds)
        deps[name] = _names(parents)
        if not deps[name] <= (done if name in done else names):
            raise ValueError(f"missing prerequisite for {name}")
    for child in reversed(list(TopologicalSorter(deps).static_order())):
        for parent in deps[child]:
            critical[parent] = max(critical[parent], tasks[parent][0] + critical[child])
    scores = priority if policy == "screen" else critical
    queue = sorted((n for n in names - done if deps[n] <= done), key=lambda n: (-scores[n], n))
    return dict(ready=queue[:workers], queue=queue, critical_seconds=critical, complete=names == done)


def next_trial(best, trials):
    """Weitzman reservation values for independent optional trials with equal-weight samples."""
    _natural(best)
    if not isinstance(trials, dict):
        raise ValueError("expected optional trials")
    _names(list(trials))
    values = {}
    for name, trial in trials.items():
        if not isinstance(trial, dict) or set(trial) != {"samples", "cost"}:
            raise ValueError("expected samples and cost")
        samples = trial["samples"]
        if not isinstance(samples, list) or not samples:
            raise ValueError("missing samples")
        outcomes = sorted((_natural(x) for x in samples), reverse=True)
        total = -len(outcomes) * _natural(trial["cost"], 1)
        for i, value in enumerate(outcomes, 1):
            total += value
            threshold = Fraction(total, i)
            if i == len(outcomes) or threshold >= outcomes[i]:
                values[name] = threshold
                break
    choice = min(values, key=lambda n: (-values[n], n), default=None)
    return {"next": choice if choice and values[choice] > best else None,
            "reservation": {n: str(v) for n, v in values.items()}}


def forecast(request):
    if not isinstance(request, dict) or set(request) != {"tasks", "completed", "workers", "policy", "best", "trials"}:
        raise ValueError("expected tasks, completed, workers, policy, best and trials")
    plan = ready_tasks(request["tasks"], request["completed"], request["workers"], request["policy"])
    plan["optional"] = next_trial(request["best"], request["trials"])
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser("plan").add_argument("request", type=Path)
    for name in ('register', 'receipt', 'collect'):
        action = actions.add_parser(name)
        action.add_argument('--root', required=True)
        if name != 'collect':
            action.add_argument('--part', required=True)
            action.add_argument('--agent-id', required=True)
        if name == 'register':
            action.add_argument('--kind', required=True, choices=['workflow', 'background'])
            action.add_argument('--status', default='active', choices=sorted(STATUSES))
        if name == 'receipt':
            action.add_argument('--artifact', required=True)
    args = parser.parse_args()
    try:
        if args.action == "plan":
            print(json.dumps(forecast(json.loads(args.request.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys))))
            return 0
        root = absolute_root(args.root)
        if args.action == 'collect':
            summary = collect(root)
            print(json.dumps(summary))
            return 0 if summary['complete'] else 1
        if args.action == 'receipt':
            print(json.dumps(receipt(root, args.part, args.agent_id, args.artifact)))
        else:
            print(register(args.root, args.part, args.agent_id, args.kind, args.status))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(2, f'swarm: {exc}\n')


if __name__ == '__main__':
    raise SystemExit(main())
