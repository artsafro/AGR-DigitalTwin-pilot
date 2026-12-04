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
