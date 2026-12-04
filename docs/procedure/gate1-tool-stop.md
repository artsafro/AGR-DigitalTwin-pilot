# Gate 1 tool admission (#2276)

See [D469](../decisions.md). This is admission at AGR writer entry points, not OS isolation or delivery certification. Do not deploy the partial integration until the dependencies and writer coverage below are resolved.

## Job and evidence

The AGR process launcher sets `AGR_JOB` to one exact job folder name (`jobs/<ID>` in the current checkout). Do not infer a job from the output folder, current directory, or latest project. In particular, writing under `C:/x` does not dispense with a job. The MCP server captures the binding at startup, not from a tool call. This is tool admission, not an OS sandbox; executing an arbitrary script outside AGR remains outside this boundary.

Freeze `jobs/<ID>/parts.json` and `jobs/<ID>/gate1/request.json`. The approved request binds `scenario`, `stage` and `goal: model`; a control-copy request cannot authorize production. In `oks-npm`/`oks-vpm` body and windows, the owner reruns #2280 `check_proposal` and calls #2284 `validate_sheet(job, "3", sheet_sha256)`. Both must describe the same current PartsList and request hashes. An absent, refusing or stale checker or sheet stops the write. Known scopes outside checker coverage report `proposal_check: not_covered` on stderr, not `pass`; put the exact reviewed PNG in `gate1/first-fragment.png`. Unknown scopes are refused. The PartsList and project approval still apply regardless of checker coverage.

## Adapter handoff

Keep `jobs/<ID>/gate1/confirmation.json` in [Gate1Confirmation](../../schemas/Gate1Confirmation.schema.json) format (`schema: agr-gate1-confirmation/1`). Keep the exact answer in `text`, its original source (`dsh`, `opencode`, `telegram`, `chat` or `board`), `who`, and the original timestamp with offset. An adapter-local answer is `status: local`, `project_ref: null`; do not relabel the origin when promoting it. Edits, rejection or deferred groups do not admit full-scene or delivery writes. This document does not authorize a DSH/OpenCode preset change.

The confirmation `stage` is `gate1` (displayed step `3`; Step 0 does not count). Session identity stays in the adapter's separate receipt keyed by the confirmation bytes. Before confirmation, `AGR_JOB=ID agr body-preview` reads the valid PartsList draft and fixed `gate1/preview-plan.json`, exclusively reserves `gate1/first-preview/` and writes only `module.blend`. It does not replicate floors or export FBX. A second reservation, alternate output, or a production writer targeting Gate 1 evidence is refused. Keep a failed reservation visible for inspection.

For the project scope, attach the actual GitHub issue-comment URL in `project_ref` and set `status: project`. The comment must be an explicit confirmation by `artsafro`, binding the job and the exact PartsList, review sheet and request hashes. The machine line (not the text of a quoted refusal) is:

```text
Gate 1 accept JOB_ID PARTS_LIST_SHA256 SHEET_SHA256 REQUEST_SHA256
```

The write gate reads the actual repository comment through authenticated `gh api` and checks its author, canonical URL and line. A locally asserted `who`, URL or `project` status is not sufficient. Missing access, malformed/linked evidence, an unavailable checker or changed evidence refuses the write. Make a new proposal when the PartsList changes; an earlier acceptance is not transferable. This recheck is not a filesystem transaction; freeze evidence for the duration of a run.

Deployment prerequisite: the identity allowed to attest Gate 1 must be unavailable to agent writers. A GitHub token able to comment as `artsafro` cannot distinguish a user assertion from automation with the same credentials. The GitHub reader alone does not satisfy that separation on the pilot worker account.

## Explicit exceptions

No production job can opt out with an environment switch. A separate fresh no-remote practice repository named `wt` uses `jobs/<exception-id>/gate1/not-applicable.json` with exactly `{"schema":"agr-gate1-not-applicable/1","kind":"trainer","id":"<etalon-id>"}` (or `kind: research`). `AGR_JOB` is `trainer-<etalon-id>` or `research-<id>`. Copied inputs are under sibling `inputs/` or `built/`; all writer outputs must be explicit and inside `built/`. Aliased paths, production destinations, and MCP actions with no known output do not use this exception. Admission prints `not_applicable`; outputs are not deliveries.

- Trainer: `kpp1-v004`, `g22-k2-stage1`, `63a-stage1`, `kpp1-ucx-v004`, `moskovsky-ground-v002`. `trainer run` installs the declaration after copying and checking the accepted etalon inputs, and does not inherit a production job binding.
- Research: `b01-fixture`, a synthetic geometry fixture. No general research wildcard.

## Boundary inventory and rollout

Covered here: MCP apply/unsafe dispatch (nonmutating preview remains available); `agr body` and its native writer; NPM/VPM packaging and ZIP triangulation; NPM FBX export and atlas; Ground mesh and FBX producers; placement, MAF light, Flora star, railing, window generation and UCX routes; native Flora-atlas and MAF-build Max entry points.

Still to verify before closure: sibling #2280 and #2284 on the shared base (the isolated exact-head integration is not a merge receipt); complete standard native writer inventory, including review-copy routing and other Max stage runners; bound scene/output identities inside stored MCP previews; a complete trainer model replay on an accepted etalon, not just the isolated real package writer test. Arbitrary scripts outside AGR and an OS sandbox are outside the boundary.
