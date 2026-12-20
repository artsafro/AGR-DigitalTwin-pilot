# Scenario stage command catalog (v1)

Consumers read [stage-command-catalog.json](stage-command-catalog.json), not the command examples in Markdown.
The catalog is an inventory of callable entry points, not an executor, gate verdict, or substitute for the
[VPM contracts](INDEX.md) and [NPM contracts](INDEX-npm.md). Read the current contract and stop at unresolved prerequisites, including the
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

## Resume a confirmed OKS import

After Step 0, keep the original FBX digest separate from the corrected scene digest. Use the
[operator readback and modelling recipe](../procedure/oks-modelling-plan.md) for the accepted split.
Keep the proposal and a local reply out of project approval. Once the project confirmation exists,
recheck it without creating another sheet. Use a new report path and the original census. For example,
for NPM the input format is

```json
{
  "schema": "agr-dry-pass-fixture/1",
  "scenario": "oks-npm",
  "calls": {
    "inspect": {"manifest": "{workspace}/split/census.json", "source_sha256": "{sha256:inputs/source.fbx}"},
    "gate1_check": {
      "job": "JOB-ID", "scenario": "oks-npm", "stage": "body",
      "parts_sha256": "<confirmed parts.json SHA-256>", "sheet_sha256": "<shown stage-3 PNG SHA-256>"
    }
  }
}
```

Use the exact job ID under this checkout's jobs directory and the approved lowercase digests. For
VPM select oks-vpm in both places. No answers or writer arguments are accepted in this mode.

```bash
uv run python -m dt_ai.intake.dry_pass resume.json --workspace "$INTAKE_ROOT" --out "$NEW_REPORT" --resume-gate1
```

Only inspect and gate1-check receive arguments. A successful checkpoint has `resume.verified=true`
and stops at the first missing body input (overall exit 1). It does not certify earlier intake stages
or run a model writer. A refusal stops at inspect. Keep the full report to distinguish those outcomes.
Operator stages require their own evidence outside the dry pass. A fixture answer cannot satisfy them.
For the checker the JSON result is exactly the path of its output parameter. The NPM catalog describes
the handoff commands only. The [production trail](../../routes/npm-oks.md) retains the detailed gates.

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
