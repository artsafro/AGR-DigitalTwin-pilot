# Core AGR MCP and staged Step 0 bootstrap

The local stdio entry point is
`uv run --project <pilot-checkout> --extra agr-mcp python -m dt_ai.cli.core_mcp`.
It reads `docs/scenarios/stage-command-catalog.json` from that checkout by default. Without the
catalogue it does not start. `--catalog` is launcher-owned and exists for integration tests and
review; never accept it from a tool call. The service does not configure or deploy OpenCode.

Only catalogue entries explicitly marked `agent` can be called. In particular `stage-decision` is
not a tool. The human reply still travels through the authenticated, exact-sheet path in
[the stage sheet adapter contract](stage-sheet-adapter.md); the project approval path is also not
available to the model. Named MCP input is validated and lowered into fixed `agr` tokens exactly as
[the catalogue](../scenarios/stage-command-catalog.md) states: each option and value are separate argv
entries, so any value starting with `-` is refused. The result's `structuredContent` contains
`exit_code` and `result`, plus `stderr` if present and an `error` if the CLI violates the declaration.
`result` is filled only for exits listed in `result.codes`: decoded stdout for `stdout`, or for
`json_file` the declared file, which must not exist before the call (a pre-existing file is refused
without running the CLI). Other declared exits keep `result: null` and the verbatim `stdout`.
Nonzero CLI exits are errors for MCP purposes; they do not discard the CLI output or become a pass.
Each catalogue tool is the same `agr` command: adding a command to
[`stage-command-bindings.json`](../scenarios/stage-command-bindings.json) and regenerating the catalogue
publishes it; the server has no per-tool code.

## Bootstrap a staged job without opening Blender

The launcher must set `AGR_INTAKE_ROOT` to an absolute operator-staged workspace. The command
receives an ID under `jobs/` and a workspace-relative path under `inputs/`:

```text
agr stage-bootstrap JOB inputs/copied-source.fbx
agr stage-sheet <workspace>/jobs/JOB 0 --plan-only
```

The supported compatibility intake is an operator-staged `jobs/JOB/stage-sheet-input.json` with
`schema: "opencode-stage-sheet-input/1"`, `source_sha256`, `dump_sha256`, `section`,
`floor_z_m` (two finite increasing marks in source world metres),
`coverage: "complete-section-at-floor-z"` and `scope_evidence`. Put the exact matching full
`revit-fbx-dump/1` at `jobs/JOB/stage-sheet-dump.json`. The full dump must bind the same source
and pass the existing Step 0 census preflight. Copies and receipts must be ordinary unaliased files.
The workspace is trusted only if its staging is operator-controlled: hashes bind bytes, not identity
or a production decision.

Bootstrap writes only a new `stage-sheet.json`; it does not import an FBX, render a PNG, record a
reply, approve Step 0 or authorize Gate 1. An existing config is a refusal, not permission to re-use
its evidence for a new source. The command never falls back to a full import on missing evidence.
It prints an `agr-stage-bootstrap/1` JSON object to stdout:

| Exit | `status` | Additional fields |
|---|---|---|
| `0` | `prepared` | `job`, absolute `config`, `config_sha256`, `source_sha256`, `input_sha256` (staged receipt), `scope` |
| `2` | `blocked` | `reason` (must be resolved before rendering) |

Both results have `step0_accepted: false`. A `prepared` result is not a sheet receipt. The separate
`stage-sheet` call returns the current proposed PNG and bound receipt. The bounded #2339 diagnostic
`selection` intake is a separate contract; do not pass its selected measurements off as a full dump.
