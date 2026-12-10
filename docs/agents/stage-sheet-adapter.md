# OKS VPM stage sheet adapter contract [D468]

**Scenario owns:** choose and run the existing picture producer on current inputs, refuse stale
bytes, annotate the PNG in Russian, bind every question to the exact names highlighted in its
panel, and record a reply without interpreting ambiguity as approval. It does not open or save a
live Max scene, change the accepted split, or grant delivery permission.

**Adapter owns (OpenCode, DSH, MCP):** allow read-only access to the four basenames in `oks-vpm.job_reads`
in [scenarios.json](../scenarios/scenarios.json) for the selected job only. Resolve the user's source and
scope from the intake, use an agent-owned copy, and pin the job config, reply session and generated
receipt. Never ask a question based on a `parts_preview` that only shows walls/windows when the
question concerns a different group. Before asking, call `validate_sheet` and attach the returned
PNG **inline in the user's current session**, with the response choices. Do not send just a path or
an older image. An adapter without image attachment must report that limitation, not claim display.
In OpenCode the core MCP `stage_sheet` result already carries the inline PNG; end the question message
with the single line `AGR_STAGE_SHEET_SHA256: <sha256>` and call no other picture tool in that turn,
or the core reply proof refuses the answer ([core-mcp.md](core-mcp.md#opencode-reply-proof-d468)).

## Calls

```text
agr stage-sheet JOB 3 [--out NEW_DIR]
agr stage-decision JOB 0 --sheet SHA --text "принимаю" --who AUTHENTICATED_USER --session SESSION --source opencode
```

The second command uses the **returned** `stage`, not the requested stage. Pass `--receipt PATH` for
an explicit output directory outside the default `JOB/stage-sheets/<run>/`. The Python equivalents are
`dt_ai.intake.stage_sheet.stage_sheet(job, stage, out=...)`, `validate_sheet(job, stage, sha, receipt=...)`
and `stage_decision(job, stage, sha, text, who=..., session=..., source=..., receipt=...)`. Each generation
is a new proposed picture; even a plan made with an accepted split still needs picture review. A fresh
generation has a new digest. No API returns an old PNG as a fresh proposal.

The minimum `JOB/stage-sheet.json` is `{"source":"copied-source.fbx"}`. Configure paths relative to the job
(or absolute). The producer hashes bytes; it does not select randomly among the FBXs in `sources.json`.
Optional `split`, `scene` (separate accepted-split scene), `recipe`, `parts`, `request`, `rules`, `font`,
and `dump` are also hashed when present. `request` is the user-intent input for #2280, without a
`step3_plan_sha256` supplied by the executor. Step 3 adds the hash of the freshly generated canonical
`modelling_plan.json`, checks its original PNG with #2280, and embeds that plan in the stage review PNG
without replacing the canonical evidence. `readback` uses `review_scene` (`.blend`, read-only) and
`review_frame` (frame ID) for the existing saved-scene generator. Unsupported stages return an error.

Question entries are `{names: [...], question, proposal, reply_options: [...]}`. `names` are exact
mesh names from the in-scope source FBX, not guessed IDs, prefixes or totals. For a floor review,
`floor_z_m: [LOWER, UPPER]` specifies an explicit, inclusive world-Z containment interval in metres;
include actual datum evidence, do not infer a typical floor. `inventory_only: true` (with that scope and
question groups) uses the existing Step 0 sheet as a proposal of the known inventory, not a proposed
layer assignment. Out-of-scope and geometry-less items are reported in `dropped`. A cached `dump` must
be trusted readback from the same source SHA-256; omit it for a fresh Blender readback. The default
is to render question geometry headless; use `--plan-only` only for consciously limited plan review.

### Bounded Step 0 from a source index (#2339)

Use **`agr stage-sheet JOB 0 --out NEW_DIR`** for a job with `selection`. For an ordinary job without
`selection`, use `agr stage-sheet JOB 3` as above. Bounded mode is a diagnostic inventory, not a split
or a floor schedule. No Blender process or full dump is used, even when question groups are present.
Example for the registered G22 body 2 diagnostic scope (paths and batch list depend on the local job):

```json
{
  "source": "copied-source.fbx",
  "inventory_only": true,
  "floor_z_m": [5.3, 8.3],
  "selection": {
    "index": "index.json",
    "measurements": ["measure-01.json"],
    "boundary_source": "accepted-boundary.fbx",
    "boundary_sha256": "ca907b63c92bf569f4c2c2241bf63c820e7e23c06a0b17113c880234e4a2b49f",
    "source_sha256": "d8ff8746394747c5a23030273a5308e63075a6d5f7dbfea1fd2b273f8957d037",
    "reference": "https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2339",
    "section_ru": "корпус 2",
    "xy_m": [475.4787, 994.3082, 551.7827, 1059.698],
    "xy_margin_m": 0.1,
    "transform": "Blender 4.4 FBX import of accepted SM_Body_Main world metres; XY identity to Revit file XYZ metres (Z-up, 0.3048 m/file unit), no alignment fit; Z per D474"
  }
}
```

- The producer checks the section, XY, margin, Z, transform, reference and both actual file hashes
  against a reviewed approval independent of the job. A URL or matching hashes in the job are not
  an approval on their own. The initial record is `G22-body2-D474-2339` (accepted #1619 boundary,
  D474 band, [diagnostic scope confirmation](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2339#issuecomment-7532441231)); additional sections require a reviewed record in
  `stage_sheet_selection.py`. The adapter must stop on an unconfirmed scope, not infer it from names,
  accept another executor-supplied record, or fall back to importing the FBX.
- Use a complete `fbx_source_mesh_index/1` and 1–16 successful `fbx_selected_geometry/1` batches
  against its exact bytes (1–31 distinct Model IDs per batch, no ID repeated across batches).
  See [selected source geometry](../../routes/revit-intake.md#selected-source-geometry-2317).
  The sheet validates the full index against source headers/links and verifies only the selected
  geometry payloads against the source. Old, partial or unsupported receipts are errors; there is
  no fallback. `dump`, `split`, `floor_review` and later-stage inputs are incompatible.
- `xy_m` is `[xmin,ymin,xmax,ymax]`; `xy_margin_m` expands each side. Compare measured bounds on the
  full dump's 0.1 mm coordinate grid: wholly inside expanded XY and non-touch-only Z overlap is
  `inside`. Disjoint is `outside`; edge-touch-only or partly crossing XY is `borderline`, excluded
  from the plan. Meshes may cross a Z boundary when they overlap the interior. An empty inside set
  is an error, not a successful empty sheet. The optional `questions` use exact rendered names
  (`[FBX Model ID]` suffix when visible source names repeat) and only plan-view panels.
- The same `agr-stage-sheet/1` receipt has `coverage.kind: selected_geometry`, `full_dump: false`,
  `scope_approval`, frame and boundary provenance, `counts` and a per-measured-ID `models` map with source name,
  bbox and membership. Unmeasured IDs are exactly the bound index's `objects` IDs minus the map's
  keys. Those records have **unknown** membership, not `outside`. Measured exclusions are in
  `dropped`. The Russian PNG carries the limits and counts. Do not claim complete floor inventory,
  composition approval, or Gate 1. Call `validate_sheet` before display; it rechecks the current
  approval. Regenerate older bounded receipts without `scope_approval`.
  `stage-decision` writes only a separate local `diagnostic-<sheet-sha>-decision.json`, not the
  split reply or Gate 1.

The result includes `png`, `sha256`, `inputs_sha256`, `stage`, `requested_stage`, `status`, `judge`,
`reply_options`, `receipt`, and numbered `questions` with exact `highlighted_names`, `context_names`,
`panel_box`, and any `closeup_box`. Use the receipt to verify at display time, and compare the exact
bytes attached to the user against `sha256`. The hashes detect changed content and stale evidence;
they do not authenticate an untrusted producer or a user's identity. The adapter must not reuse
executor-supplied receipts in place of its own recorded review session.

Forward verbatim text, e.g. `принимаю`, `правки: 2 — окна библиотекой`, `отклоняю`. If the result contains
`clarifying_question`, ask that one question and do not infer a decision. Step 0 and readback decisions
are kept separately from Gate 1. Step 3 writes `gate1/confirmation.json` as `stage: gate1`, `status: local`
with null `project_ref`. `gate1/session-<confirmation SHA-256>.json` keeps the session and the displayed
stage, without extending #2276's closed schema. Only the #2276 consumer can determine pilot authorization
and delivery trust. It may be called via `current_gate1(job, sha, receipt=...)` after freshness validation;
no reader means no pass.
The #2276 reader/schema and the project-confirmation channel are outside this writer's ownership.

## Partial visual decisions and restart (#2297)

OpenCode and DSH use the same `readback` route. Use a versioned job copy, not an accepted scene in place.
Configure `review_report`, `review_artifact` (saved assembly) and `review_picture` (its PNG view) together
in `stage-sheet.json`, instead of `review_scene`/`review_frame`. Keep `questions` empty: the producer
builds one question and one highlighted panel, not a choice between several possible subjects for `Да`.
The adapter must use trusted report, artifact and view from the same assembly attempt, not arbitrary
executor files. Hashes pin bytes; the command does not prove that a screenshot depicts a particular Max file.

| Report field (`schema: "agr-partial-review/1"`) | Meaning |
| --- | --- |
| `inventory_ids` | Exact stable source mesh names for the group, checked against the in-scope census. |
| `detached_ids`, `bake_ids`, `remainder` | A disjoint, exhaustive partition. Only `detached_ids` are asked about. `bake_ids` are report classifications, not permission to bake. `remainder` is a list of `{ids, status, reason}` with `deferred`, `pending` or `rejected` status. No names in these lists can be guessed from counts or prefixes. |
| `method`, `assembly`, `assembled_ids` | `separate_geometry` is the prior method, not a visual verdict. A visual decision sheet requires `assembly: complete` and the measured `assembled_ids` to match `detached_ids` exactly. `complete` describes this selection, not the stage. A `partial` assembly report (e.g. 12 assembled out of 36 detached) is evidence only: no decision question is issued, and a previously saved reply on such a sheet cannot be replayed. |
| `deferred_groups` | Separate `{id, reason}` entries outside this mesh inventory, e.g. window sample `W-e1d68591` awaiting a dimensioned drawing. These are not a window resume request. |
| `serial_placement_allowed` | Always `false` here: no subset reply, readback or independent step unlocks repetition. |
| `independent_steps` | List of `{id, text, who, session}` for separately authorized steps that do not depend on approval of deferred work. Use `[]` if there is no such authorization. `text` is the original continuation instruction, not an agent summary or the subset reply. |

```text
agr stage-sheet JOB readback [--out NEW_DIR]
agr stage-decision JOB readback --sheet SHA --text "Да" --who AUTHENTICATED_USER --session SESSION --source opencode
agr stage-decision JOB readback --sheet SHA --read
```

Before writing, bind the authenticated reply to the **one outstanding displayed question** in that
conversation, with its original job, `stage`, SHA and receipt. If reply threading or the exact display
cannot be established, ask again; do not pick a sheet by date, last output, matching count, or the word
`Да` alone. Forward verbatim. Only `Да` or `Нет` (case-insensitive, with at most one final `.` or `!`)
are decisions on this sheet. Mixed replies and `принимаю` request clarification without a write. `Да`
to a method, or permission to continue after assembly feedback, is not a visual decision.

The existing `stage-sheets` store keeps one immutable `readback-<sheet SHA>-decision.json` record
(`agr-stage-review-decision/2`). It keeps original
reply, author, source, session, sheet SHA and input hashes (including report, picture and assembly),
the complete scoped report, and `partial_accept` or `partial_reject`. `stage_accepted` is always
false. An identical retry returns the first record (including its timestamp); a different reply or
identity cannot overwrite it. Use a new displayed sheet for reconsideration. A fresh process/chat
uses `--read` or `read_stage_decision(job, "readback", sha, receipt=...)`, not old chat text or
`STATE.md`. Both reading and writing revalidate exact sheet/receipt and all current input bytes.
Use `--receipt` on both calls when the sheet was generated outside the default store.

For [verified resume](../procedure/production-preflight.md#verified-stage-resume), keep the last
verified wall checkpoint and its technical receipt separate. Pin the decision file, report and saved
artifact as evidence inputs for a frozen continuation plan; re-read the decision for its original
sheet and require the resume check to select the exact authorized independent step. Do not synthesize
a `pass` receipt for the partial stage or reopen wall approval solely because some pieces are deferred.
Neither command starts a stage or signs off a delivery.

K3 evidence (#2288, #2299): 36 detached, 66 deferred, zero to bake; `W-e1d68591` stays deferred and
serial placement is not authorized. The method, the actual assembly and the subset visual decision
remain separate. Historical chat/`STATE` and the #2299 assembly measurement are evidence, not an
original `Да` to a newly generated exact sheet. The CLI replay test models these counts without
creating a new production acceptance.
