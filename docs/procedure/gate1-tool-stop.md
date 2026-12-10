# Gate 1 tool admission (#2276)

See [D475](../decisions.md). This is admission at AGR writer entry points, not OS isolation, authentication or delivery certification. Use the supported workflows in the route maps; archived individual job/experiment scripts outside those workflows are evidence, not authorized substitutes for the guarded writers.

## Job and evidence

The AGR process launcher sets `AGR_JOB` to one exact job folder name (`jobs/<ID>` in the current checkout). Do not infer a job from the output folder, current directory, or latest project. In particular, writing under `C:/x` does not dispense with a job. The MCP server captures the binding at startup, not from a tool call. This is tool admission, not an OS sandbox; executing an arbitrary script outside AGR remains outside this boundary.

Freeze `jobs/<ID>/parts.json` and `jobs/<ID>/gate1/request.json`. The raw PartsList JSON must pass [PartsList.schema.json](../../schemas/PartsList.schema.json) before model-level semantic checks; a matching digest does not authorize malformed data. The approved request binds `scenario`, `stage` and `goal: model`; a control-copy request cannot authorize production. In `oks-npm`/`oks-vpm` body and windows, the owner reruns #2280 `check_proposal` and calls #2284 `validate_sheet(job, "3", sheet_sha256)`. Both must describe the same current PartsList and request hashes. An absent, refusing or stale checker or sheet stops the write. Known scopes outside checker coverage report `proposal_check: not_covered` on stderr, not `pass`; put the exact reviewed PNG in `gate1/first-fragment.png`. Unknown scopes are refused. The PartsList and project approval still apply regardless of checker coverage.

## Adapter handoff

Keep `jobs/<ID>/gate1/confirmation.json` in [Gate1Confirmation](../../schemas/Gate1Confirmation.schema.json) format (`schema: agr-gate1-confirmation/1`). Keep the exact answer in `text`, its original source (`dsh`, `opencode`, `telegram`, `chat` or `board`), `who`, and the original timestamp with offset. An adapter-local answer is `status: local`, `project_ref: null`; do not relabel the origin when promoting it. Edits, rejection or deferred groups do not admit full-scene or delivery writes. This document does not authorize a DSH/OpenCode preset change.

The confirmation `stage` is `gate1` (displayed step `3`; Step 0 does not count). Session identity stays in the adapter's separate receipt keyed by the confirmation bytes. Before confirmation, `AGR_JOB=ID agr body-preview` reads the valid PartsList draft and fixed `gate1/preview-plan.json`, exclusively reserves `gate1/first-preview/` and writes only `module.blend`. It does not replicate floors or export FBX. A second reservation, alternate output, or a production writer targeting Gate 1 evidence is refused. Keep a failed reservation visible for inspection.

To promote a local reply, the orchestrator or human-operated client opens the source message and checks the author, exact reply and which job, PartsList hash and sheet hash it answers. If the two hashes are in the prompt rather than the reply, retain that prompt in the same thread. Use a repo issue/PR comment permalink (`#issuecomment-…`), a Telegram message permalink, or a scoped `channel:conversation-id/message-id` locator that the reviewer can resolve in the original client. A bare issue URL or paraphrase is not sufficient. For DSH/OpenCode, stage the local JSON with the original timestamp, retain the session receipt, and hand the original reply locator to the operator; do not create a substitute approval comment.

From the orchestrator or human client, outside a Kanban worker process:

```bash
AGR_GATE1_WRITER=orchestrator uv run python -m dt_ai.parts.gate1 --promote JOB_ID 'dsh:session-42/message-7'
```

A user-facing adapter launcher uses `AGR_GATE1_WRITER=human-client` instead. A `dt-*` profile or process carrying `HERMES_KANBAN_TASK` may record local answers only; it cannot use the promotion entry point even if an operator role is set. The writer changes only `status` and `project_ref` after checking current evidence. The exact reply is kept unchanged; the short affirmative vocabulary matches Stage 3 (`Принимаю`, `Принято`, `Согласен`, `Согласна`, ignoring case, surrounding whitespace and optional final `.` or `!`). Do not promote concurrently with another recorder.

The gate checks the record and current hashes, not authorship at the source. The reviewer checks the source message and its exact job/digest context. A shared GitHub account is not identity proof. No signature, key or live message fetch is required. This is tool policy plus an audit trail, not a tamper-proof boundary against editing JSON, environment or code. Freeze evidence during the run; admission is not a filesystem transaction.

## Explicit exceptions

No production job can opt out with an environment switch. A separate fresh no-remote practice repository named `wt` uses `jobs/<exception-id>/gate1/not-applicable.json` with exactly `{"schema":"agr-gate1-not-applicable/1","kind":"trainer","id":"<etalon-id>"}` (or `kind: research`). `AGR_JOB` is `trainer-<etalon-id>` or `research-<id>`. Copied inputs are under sibling `inputs/` or `built/`; all writer outputs must be explicit and inside `built/`. Aliased paths, production destinations, and MCP operations do not use this exception. The dock's K4 HTTP apply checks the same bound job in its own preview handler before contacting Max. Admission prints `not_applicable`; outputs are not deliveries.

- Trainer: `kpp1-v004`, `g22-k2-stage1`, `63a-stage1`, `kpp1-ucx-v004`, `moskovsky-ground-v002`. `trainer run` installs the declaration after copying and checking the accepted etalon inputs, and does not inherit a production job binding.
- Research: `b01-fixture` (synthetic geometry) and `body-methods` (isolated Body variant benchmark). For the latter, declare `research-body-methods` explicitly, use a benchmark manifest under `inputs/` pointing to hash-checked copies under `inputs/`, and pass `--benchmarks`, `--out`, `--results` and `--logs` explicitly so all outputs are under `built/`. The repository/default paths are not exempt. No general research wildcard.

## Boundary inventory and rollout

Covered here: MCP apply/unsafe dispatch (nonmutating preview remains available); `agr body` and its native writer; NPM/VPM packaging and ZIP triangulation; NPM FBX export, VPM-to-NPM preparation, atlas and material-ID scene application; Ground mesh, texture binding and FBX producers; placement, MAF light, Flora star, railing, window generation, UCX build, gap resolution and passage cuts; native Blender mesh/module exporters, body volume, shell, exterior surface and course-grid finalization; Max batch export, panel edit/apply and export commit, Flora-atlas and MAF-build Max entry points; `agr open-review` and the Max review adapter; `agr decor apply` and `agr finish-trial`. The trial's `--experiment` flag is not a Gate 1 exemption. Decor measurement, material-ID intake and Step 0 source-layer preparation remain available; Step 0 creates a source classification copy, not a modelled fragment or a delivery.

The accepted KPP1 UCX trainer case exercises an isolated archived checkout, copied source, real Blender build and exported FBX readback. This deterministic writer replay does not claim a new model-agent run or acceptance of the replayed delivery. Stored MCP previews bind to their launch job and recheck the held document and reported targets before applying.

The #2284 stage-sheet writer is on the shared base. The integration test runs its real local decision writer and the proposal checker, promotes the exact record through the operator path, and rejects a subsequently changed sheet. The Max panel enforcement is verified at the native adapter boundary without contacting the user's live instance. Arbitrary scripts outside AGR and an OS sandbox are outside the boundary.

The native boundary also covers the site and parametric bench MAF exporters, the profile snapshot's `export` mode, the Forma MAF writer, and the welded-parts candidate FBX. The profile snapshot's `inspect` mode and the exterior surface `--check` do not save scenes and remain available.

Flora light build checks admission before staging and again before publication; the Max `build` action also checks its actual MAX, FBX and report destinations before scene access. Its separate `extract` action and Blender readback report observations, not a saved scene. Flora library assembly and map rebinding check admission before their first edit. Body methods check admission before creating build directories, staging the Max cleanup job or entering either native writer; `--measure-only` leaves the mesh unchanged and can still remeasure existing artifacts.

The direct KPP1 NPM and VPM and TEC26 VPM exporters guard their scene copy, delivery and derived-output paths; invoking them directly does not skip `AGR_JOB`. MAF colour apply and the MAF showcase writer also check the job; the showcase `--plan-only` remains available without a grant. The source-pinned roof/window v001 library reproduction recipes remain byte-identical for their historical catalogues; they are not job stage or delivery entry points.
