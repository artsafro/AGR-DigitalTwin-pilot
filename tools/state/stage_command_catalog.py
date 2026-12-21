"""new-case: compile the scenario registry and explicit CLI bindings into the MCP catalog."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

SCENARIOS = Path(__file__).resolve().parents[2] / 'docs/scenarios'
AGENTS = SCENARIOS.parent / 'agents'
REPO = 'artsafro/AGR-DigitalTwin-pilot'
ISSUES = f'https://github.com/{REPO}/issues/'
TRACKER = 2369
ACCESS = {'agent', 'human_reply', 'operator'}
ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
GAP = re.compile(r'(agr [a-z0-9-]+(?: [a-z0-9-]+)*) \(#([1-9][0-9]*)\)')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _nonfinite(token):
    raise ValueError(f'non-finite JSON: {token}')


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=_pairs, parse_constant=_nonfinite)


def _command(command_id, command):
    def check(condition, field):
        require(condition, f'{command_id}: invalid {field}')

    check(set(command) == {'argv', 'access', 'description', 'mcp_name', 'bindings',
                           'input_schema', 'result', 'exit_codes'}, 'command fields')
    argv = command['argv']
    check(isinstance(argv, list) and len(argv) > 1 and argv[0] == 'agr'
          and all(isinstance(token, str) and ID.fullmatch(token) for token in argv[1:]), 'argv')
    check(command['access'] in ACCESS, 'access')
    if argv[1] in {"build-manifest", "package-npm", "validate", "checker", "npm-ids"}:
        check(command["access"] == "operator", "operator access")
    if argv[:2] == ['agr', 'stage-decision']:
        check(command['access'] == 'human_reply', 'stage-decision access')
    if argv[:2] == ['agr', 'delivery-export']:
        # #2423: the CLI never exits 0 (export needs 3ds Max), so it is an operator stop, never an MCP tool.
        check(command['access'] == 'human_reply', 'delivery-export access')
    check(isinstance(command['description'], str) and command['description'].strip(), 'description')
    check(re.fullmatch(r'[a-z][a-z0-9_]*', command['mcp_name']), 'mcp_name')
    schema = command['input_schema']
    result = command['result']
    for name, value in [('input_schema', schema), ('result schema', result['schema'])]:
        try:
            Draft202012Validator.check_schema(value)
        except SchemaError as exc:
            raise ValueError(f'{command_id}: invalid {name}: {exc.message}') from exc
        check(isinstance(value, dict) and value.get('type') == 'object', name)
    check(schema.get('additionalProperties') is False and bool(schema.get('properties')), 'input_schema')
    props = schema['properties']
    required = set(schema['required'])
    bindings = command['bindings']
    names = [item['parameter'] for item in bindings]
    check(len(names) == len(props) and set(names) == set(props) and required <= set(props), 'bindings')
    options = set()
    for item in bindings:
        check(set(item) <= {'parameter', 'option', 'kind'}, 'binding fields')
        name = item['parameter']
        option = item.get('option')
        kind = item.get('kind', 'value')
        check(kind in {'value', 'flag', 'repeat'}, f'binding kind for {name}')
        if 'option' not in item:
            check(name in required and kind == 'value', f'positional binding for {name}')
        else:
            check(isinstance(option, str) and option.startswith('--') and ID.fullmatch(option[2:])
                  and option not in {'--help', '--blender'} and option not in options, f'option for {name}')
            if argv[1] in {'ground-repair-check', 'twin-review', 'stage-study'}:
                check(option != '--out', 'operator-only repair output')
            options.add(option)
        if kind in {'flag', 'repeat'}:
            check(props[name].get('type') == {'flag': 'boolean', 'repeat': 'array'}[kind], f'schema for {name}')
    exits = command['exit_codes']
    codes = result['codes']
    check(isinstance(exits, dict) and '0' in exits and all(re.fullmatch(r'0|[1-9][0-9]*', k)
          and isinstance(v, str) and v.strip() for k, v in exits.items()), 'exit_codes')
    check(isinstance(codes, list) and all(type(code) is int and str(code) in exits for code in codes)
          and len(set(codes)) == len(codes) and 0 in codes, 'result codes')
    base_fields = {'channel', 'schema', 'codes'}
    if argv == ["agr", "checker"]:
        check(result["channel"] == "json_file" and set(result) == base_fields | {"parameter"}
              and result["parameter"] == "output" and "output" in required
              and props["output"].get("type") == "string", "checker output")
    elif result['channel'] == 'stdout':
        check(set(result) == base_fields, 'stdout result fields')
    else:
        path_key = 'relative_path' if 'relative_path' in result else 'suffix'
        check(result['channel'] == 'json_file' and set(result) == base_fields | {'parameter', path_key},
              'file result fields')
        parameter = result['parameter']
        check(parameter in required and props[parameter].get('type') == 'string', 'file result parameter')
        pattern = r'[a-zA-Z0-9_-]+\.json' if path_key == 'relative_path' else r'\.[a-z0-9_]+\.json'
        check(re.fullmatch(pattern, result[path_key]), f'result {path_key}')


def _plan(key, skeletons, trees, links, commands):
    """Keep route decisions and ownership separate from executable OKS contracts."""
    layout = skeletons['cells'][key]
    tree = trees['cells'][key]
    order = layout['stages']
    require(isinstance(order, list) and order and len(set(order)) == len(order)
            and all(ID.fullmatch(s) for s in order), f'{key}: empty, invalid or duplicate skeleton stage')
    require(not set(links) - set(order), f'{key}: bindings for unknown skeleton stages')
    prerequisites = [{'id': item['id'], 'question': item['q']} for item in trees['entry'] + tree['pre']]
    require(prerequisites and prerequisites[0]['id'] == 'passport', f'{key}: missing passport prerequisite')
    pre_ids = {item['id'] for item in prerequisites}
    if key.startswith('ground-'):
        require('site-gate1' in pre_ids, f'{key}: missing site-gate1')
    if key == 'sintez-fix':
        require(layout.get('activation') == 'artem-request-only' and 'request' in pre_ids,
                'sintez-fix: missing explicit request')
    stages = []
    for sid in order:
        label = f'{key}/{sid}'
        step = skeletons['stages'][sid]
        decision = tree.get('overrides', {}).get(sid) or trees['stages'][sid]
        gap = step['gap']
        require(bool(gap) == bool(decision.get('gap')) and decision['q'], f'{label}: stale decision node')
        link = links.get(sid, {})
        require(set(link) <= {'commands', 'advisories'}, f'{label}: invalid plan binding')
        for group, access in [('commands', 'operator'), ('advisories', 'agent')]:
            refs = link.get(group, [])
            require(isinstance(refs, list) and len(set(refs)) == len(refs)
                    and all(ref in commands and commands[ref]['access'] == access for ref in refs),
                    f'{label}: invalid {access} access or reference in {group}')
        for ref in link.get('advisories', []):
            require(ref in {'maf-plan', 'ground-repair-check', 'stage-study'}, f'{label}: unsafe advisory command')
        calls = link.get('commands', [])
        require(not (gap and calls), f'{label}: gap cannot have an operator command')
        row = {'id': sid, 'status': 'blocked' if gap else 'operator', 'commands': calls,
               'optional': step.get('optional', False), 'question': decision['q'],
               'reason': gap or ('Operator handoff required.' if calls else 'Follow the trail. No typed stage binding.')}
        if link.get('advisories'):
            row['advisories'] = link['advisories']
        if not gap:
            guidance = step.get('cell_calls', {}).get(key, step['calls'])
            require(isinstance(guidance, str) and guidance.strip(), f'{label}: missing stage guidance')
            # The review adapter owns the machine-specific scratch location.
            if sid == 'review-scene':
                guidance = re.sub(r'[A-Za-z]:/[^/ ]+/review-', '<review-root>/review-', guidance)
            row['guidance'] = guidance
        stages.append(row)
    return {'id': key, 'status': 'planned', 'trail': layout['trail'], 'config_keys': layout['config_keys'],
            'decisions': f'docs/agents/decision-trees/{key}.md', 'prerequisites': prerequisites,
            **({'activation': layout['activation']} if 'activation' in layout else {}), 'stages': stages}


def build(registry, bindings, *, plans=None, skeletons=None, trees=None):
    cells = registry['cells']
    require(type(registry['version']) is int and registry['version'] == 1 and isinstance(cells, list) and cells,
            'unsupported or empty scenario registry')
    stage_bindings = bindings['stages']
    if plans is None:
        plans = read_json(SCENARIOS / 'stage-plan-bindings.json')
    if skeletons is None:
        skeletons = read_json(AGENTS / 'skeletons.json')
    if trees is None:
        trees = read_json(AGENTS / 'decision-trees.json')
    require(not set(plans['commands']) & set(bindings['commands']), 'duplicate plan command')
    commands = {**bindings['commands'], **plans['commands']}
    auxiliary = bindings.get('auxiliary', [])
    require(isinstance(auxiliary, list) and len(set(auxiliary)) == len(auxiliary), 'invalid auxiliary list')
    for ref in auxiliary:
        require(ref in {'scenario-plan', 'ground-repair-check', 'stage-study', 'twin-review'} and ref in bindings['commands']
                and commands[ref]['access'] == 'agent' and commands[ref]['argv'] == ['agr', ref],
                f'invalid auxiliary command: {ref}')
    scenarios, seen, issues, used = [], set(), set(), set()
    for cell in cells:
        key = cell['id']
        require(ID.fullmatch(key) and key not in seen, f'invalid or duplicate scenario: {key}')
        seen.add(key)
        by_stage = stage_bindings.get(key, {})
        frozen = key == 'oks-npm-lite'
        stages = []
        stage_ids = set()
        if 'stage_contracts' in cell:
            contracts = cell['stage_contracts']
            require(not frozen and isinstance(contracts, list) and contracts, f'{key}: unexpected or empty stage_contracts')
            for contract in contracts:
                stage_id = contract['id']
                label = f'{key}/{stage_id}'
                require(ID.fullmatch(stage_id) and stage_id not in stage_ids, f'{label}: invalid or duplicate stage')
                stage_ids.add(stage_id)
                refs = by_stage.get(stage_id, [])
                require(isinstance(refs, list) and len(set(refs)) == len(refs), f'{label}: invalid command list')
                for ref in refs:
                    require(ref in commands, f'{label}: unknown command {ref}')
                used.update(refs)
                row = {'id': stage_id, 'status': 'available', 'commands': refs}
                gap = contract['gap']
                if gap is not None:
                    match = GAP.fullmatch(gap)
                    if match is None:
                        raise ValueError(f'{label}: invalid command gap {gap!r}')
                    missing, number = match.groups()
                    require(int(number) != TRACKER and number not in issues, f'{label}: invalid or reused gap #{number}')
                    issues.add(number)
                    row.update(status='missing', issue_url=ISSUES + number, missing_command=missing)
                else:
                    require(refs, f'{label}: no command binding and no gap issue')
                stages.append(row)
        require(not set(by_stage) - stage_ids, f'{key}: bindings for unknown stages: {sorted(set(by_stage) - stage_ids)}')
        if stages:
            scenarios.append({'id': key, 'status': 'contracted', 'stages': stages})
        elif frozen:
            scenarios.append({'id': key, 'status': 'frozen', 'stages': [],
                              'reason': 'Frozen by D405; no executable stages defined.'})
        else:
            require(key in plans['routes'], f'{key}: missing stage plan')
            scenario = _plan(key, skeletons, trees, plans['routes'][key], commands)
            for row in scenario['stages']:
                used.update(row['commands'])
                used.update(row.get('advisories', []))
            scenarios.append(scenario)
    require(set(plans['routes']) == {s['id'] for s in scenarios if s['status'] == 'planned'},
            'plan for unknown, contracted or frozen scenario')
    used.update(auxiliary)
    require(not set(stage_bindings) - seen, f'bindings for unknown scenarios: {sorted(set(stage_bindings) - seen)}')
    require(set(commands) == used, f'unreferenced commands: {sorted(set(commands) - used)}')
    mcp_names = set()
    for name, command in commands.items():
        require(ID.fullmatch(name), f'invalid command id: {name}')
        _command(name, command)
        mcp_name = command['mcp_name']
        require(mcp_name not in mcp_names, f'duplicate MCP name: {mcp_name}')
        mcp_names.add(mcp_name)
    return {'version': 1, 'scenarios': scenarios, 'auxiliary': auxiliary, 'commands': commands}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='compare the checked-in file byte for byte; never write')
    args = parser.parse_args(argv)
    try:
        payload = build(read_json(SCENARIOS / 'scenarios.json'), read_json(SCENARIOS / 'stage-command-bindings.json'))
        rendered = (json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
        if args.check:
            require((SCENARIOS / 'stage-command-catalog.json').read_bytes() == rendered, 'stale stage-command-catalog.json')
        else:
            sys.stdout.buffer.write(rendered)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
