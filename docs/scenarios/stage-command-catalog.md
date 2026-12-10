# Scenario stage command catalog (v1)

Consumers read [stage-command-catalog.json](stage-command-catalog.json), not the command examples in Markdown.
The catalog is an inventory of callable entry points, not an executor, gate verdict, or substitute for the
[stage contracts](INDEX.md). Read the current contract and stop at unresolved prerequisites, including the
explicit product choice for a fresh FBX. A command can succeed while awaiting a human decision.

- `scenarios` follows [scenarios.json](scenarios.json) order, including its ordered `stage_contracts`. A
  scenario is `contracted`, `uncovered` (no machine stage source), or `frozen` (OKS NPM-lite, D405).
  An empty `stages` array never indicates passing coverage. Every contracted stage is `available` or
  `missing`. A `missing` stage points to its individual open issue under [#2369](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2369)
  and can still list partial calls (e.g. `inspect` cannot clear Gate 1).
- `commands` is keyed by command ID. The exact invocation is `argv` followed by the ordered `bindings`.
  Validate the named JSON object against `input_schema` (Draft 2020-12); append each present positional
  value or `option` and value as separate argv entries, without shell interpolation. `kind: flag` emits
  only its option when true; `kind: repeat` emits one option/value pair per item. No extra options,
  commands, or host executable overrides are inferred. The catalog describes scenario argument subsets,
  not every alternate CLI mode.
- `mcp_name` is the tool-name contract for #2384, not proof of server registration. Expose **only**
  `access: agent` in the agent inventory; missing/unknown access never grants admission. `human_reply`
  and `operator` are not agent tools. In particular `stage_decision` is an authenticated adapter relay
  under [D468](../agents/stage-sheet-adapter.md), bound to the displayed sheet bytes, returned stage,
  selected job, real user's verbatim reply and current session. It cannot create project approval.
  `delivery-export` is `human_reply` too (#2423): its CLI never exits 0 because the delivery export
  needs 3ds Max, so the stage is a named operator stop (`answer:delivery-export`), not a missing command.
- `exit_codes` maps decimal strings to outcomes. Keep the actual exit code, including nonzero outcomes
  that produce a diagnostic proposal. `result.codes` identifies which exits guarantee a JSON result
  accepted by `result.schema`. For `stdout`, parse exactly one JSON value. For `json_file`, resolve
  `parameter` from the validated input: read `relative_path` inside a new output directory, or append
  `suffix` to the complete output filename. Consume only a fresh file from the completed invocation,
  never a pre-existing report, and do not infer a pass from schema validity. Refuse unsupported channels
  rather than scraping CLI logs or silently presenting a different output.

## Maintenance

Update the registered stage contract and [explicit bindings](stage-command-bindings.json) as appropriate.
Do not duplicate the gap checklist or infer undocumented stages. Give new commands a synthetic CLI test
and recheck issue state before publication. Generate to stdout and compare with the checked-in file:

```bash
uv run python tools/state/stage_command_catalog.py --check
uv run python tools/state/stage_command_catalog.py > tmp/stage-command-catalog.json
```

Replace the checked-in artifact only after successful generation. `--check` reads, but never writes, any
file. The `test_stage_command_catalog_2383.py` tests read the *checked-in* artifact, run real `agr --help`
and invoke each declared command with synthetic data. Set `AGR_TEST_BLENDER` and `TWINQA_BLENDER` to the
approved test Blender executable for native fixtures, and `AGR_CHECK_LIVE_GAPS=1` with authenticated `gh`
for the fresh issue audit. The routine offline run never queries GitHub; it cannot verify live issue state.
