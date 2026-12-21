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

A successful result object carrying `png` and `sha256` is also returned as an inline PNG content
item, but only if the file still starts with the PNG signature and hashes to `sha256`; otherwise the
call becomes an error and no picture is attached. That inline picture is what the user answers.

The read-only tools `twin_review` and `stage_study` accept `source` and `sha256` for a
[staged JSON request](../scenarios/stage-command-catalog.md#staged-geometry-and-manual-decisions).
The CLI operator owns HTML publication. Neither tool can accept an output path or advance a gate.

## OpenCode reply proof (D468)

`agr stage-decision ... --source opencode` records nothing unless the core proves the reply itself
(`dt_ai.intake.opencode_session`, moved from the adapter's `opencode_decision.py`). It reads the
session with the local `opencode-cli session export <ses_...>` in `AGR_INTAKE_ROOT` (the OpenCode
project directory; unset is a refusal) and requires: the same top-level session and project; `--text`
equal to the latest user turn, without attachments; the preceding assistant turn finished with exactly
`AGR_STAGE_SHEET_SHA256: <sheet>`; exactly one completed `agrcore_stage_sheet` call in that turn for the
same job and requested stage, whose text result names the same sheet and receipt and whose inline PNG
hashes to the sheet; no other picture in the turn and no newer sheet after the reply. Any miss exits
2 with no write. Other sources (`dsh`, ...) keep their own provenance; the adapter keeps no logic.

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

## Dry pass gate before cold runs (#2385)

`python -m dt_ai.intake.dry_pass FIXTURE.json --workspace STAGED_DIR --out NEW_REPORT.json` starts this
server over stdio, lists its tools and walks one catalogue scenario stage by stage with the fixture's
arguments; answers at user stops (a sheet with `png`/`sha256`, or a `human_reply` command) also come
from the fixture and are recorded with the sheet hash, never sent to `stage-decision`. Each call records
arguments, exit code, seconds and its result file (`json_file` as declared; `stdout` saved next to the
report). The pass stops at the first gap and names it: `command` (catalogue `missing_command` or an
unlisted tool), `input` (absent fixture argument/answer or a CLI refusal with its reason) or `scenario`
(no contracted stages). Exit 0 = gate green, 1 = stopped, 2 = cannot run. Return to G22/K3 cold runs
only on exit 0. `tests/test_dry_pass_2385.py` runs it in the default suite on a Blender-built 14-box
FBX (`tests/fixtures/dry_pass_2385/`); it needs Blender 4.4 (`AGR_SCENE_BLENDER`).

## Read one stage, reopen a stop and look up previous work

Use the checkout's catalogue for discovery. Confirm the product with the operator before selecting a
route for a new FBX. The following examples are independent local queries. The launcher controls
`AGR_INTAKE_ROOT`, an absolute trusted staging directory. Use ordinary files without links. Keep
only shareable job metadata inside the staged `jobs/` directory.

```bash
agr scenario-plan ground-npm --stage validate
agr scenario-plan oks-vpm --stage body --job west-a --tag "typical floors"
agr scenario-plan oks-vpm --resume inputs/stopped.json --sha256 "$REPORT_SHA"
```

MCP `scenario_plan` accepts the same fields with repeated `--tag` values in `tags`. Without a stage
or a saved stop it selects the first stage. Inspect `stage`, `commands[].required` and the named trail.
An advisory tool can help evaluate an input. It cannot complete an operator step. Only the original
contracted OKS routes participate in the dry pass. See the [inventory](../scenarios/stage-command-catalog.md).

Save a plan's JSON stdout in a new file. To reopen the same stage, stage those bytes under `inputs/`
and pass their SHA-256, the original scenario and any original job and tags. Changed catalogue,
registry or passport bytes require a fresh lookup. This re-queries local references. For an interrupted
dry pass with a failure report, use the report instead, without a job or tags. This selects the reported
failed stage and exposes the stop. Never infer prior progress from a plan or resume a production build
from synthetic answers. No tool calls, answers or prior completions are replayed.

With `--job ID`, a stage-specific reference in `jobs/ID/passport.json` takes priority. Each optional
`etalons` entry records `stage`, `path`, `named_by` and an ISO calendar `date`. The result points to its
passport row. Otherwise search sibling STATE.md files for the stage or supplied phrases, then rank
related projects by job prefix, profile, source class and matched terms. Review the named source
line and checksum before using a suggestion. Search results never authorize reuse of a decision,
model or client file. No external memory server is required.

## Check NPM Ground relief on a copy

MCP `ground_repair_check` is read-only. Supply operator-staged `source`, `sha256`, `tex_px` and, for
FBX, the exact relief mesh `model`. The square map side is in pixels. Never combine unrelated maps,
skirt faces, Flora or collisions in the selected mesh.

```bash
agr ground-repair-check inputs/ground.fbx --sha256 "$FBX_SHA" --tex-px 2048 --model SM_Test_Ground
agr ground-repair-check inputs/relief.json --sha256 "$MESH_SHA" --tex-px 2048
```

FBX uses Blender readback and measures texel density only. JSON takes the shared Ground mesh
arrays `verts` in world metres, triangular `faces`, per-corner `uv`, per-face `mat`, material `slots`
and optional `level`. The 10–40 px/m NPM band includes 40. The preview separately flags exactly
40 for roundoff risk. For slivers and needles the repair tries a planar diagonal flip and withholds
the entire candidate on unsafe topology, a UV seam, a material or level change, or a failed recheck.
Exit 0 returns a clean result or an in-memory preview. Exit 1 requires review. Exit 2 refuses the request.

Only an operator using the CLI may add `--out "$AGR_INTAKE_ROOT/previews/check.json"` to the JSON
command. Prepare the ordinary `previews/` directory first. The command reopens and rechecks the
candidate and creates a new file without overwriting. Compare its SHA-256 with `candidate_sha256`.
This isolated preview does not touch project files, replace Gate 1, call SINTEZ or certify delivery.
For pre-packing trials only, the Python function `dt_ai.geometry.ground_texel.repair_unpacked_uv`
returns a separate chart-scale proposal and recheck. Never use it on assigned atlas cells or baked UVs.
