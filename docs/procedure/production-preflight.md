# Production preflight [D460]

Use these read-only checks on the OKS NPM pilot. Each reads one UTF-8 JSON plan and emits one JSON decision to stdout: exit 0 permits the next **procedural** step, 1 means a measured mismatch, 2 means missing/invalid/stale evidence. Nonzero never permits work. Archive decisions in a new file if needed; the checker itself has no output path, does not run DCC, does not dispatch and grants no human or delivery approval.

The plan owner freezes source/recipe versions and the evidence directory while deciding and consuming a result. Recheck before use if anything changes. Relative evidence paths are POSIX-style paths under the plan's directory, with no `..`; pinned files are `{ "path": "…", "sha256": "…" }` with lowercase SHA-256 of exact bytes. No two plan inputs, checkpoints or receipts may alias one file. The CLI re-reads consumed bytes and rechecks path identities before returning; this is not a lock or a filesystem transaction. Keep large files in versioned external job evidence, not Git.

## First detail

```bash
uv run python tools/qa/production_preflight.py first-detail FIRST.json
```

`schema: "first-detail/1"`, `reference`, `observed`, `xy_limit_m`, `z_limit_m`. Each side has the same fields:

| Field | Evidence |
|---|---|
| `piece` | Exact first-piece ID selected at intake; no neighbouring part or final package as a substitute. |
| `frame`, `datum` | Coordinate-system and vertical-datum IDs. For NPM use the accepted site frame [D453], not a recentered export. |
| `xy_m` | Map of named, corresponding XY points in metres, at least three noncollinear survey/detail landmarks. Read exact saved geometry in the same site frame as the references; do not best-fit, translate or use unsigned differences. |
| `levels_m` | Map of named matching elevations in metres (include a point tied to the agreed zero/datum); not relative height alone. |
| `finishes` | Map from every scoped visible zone on the pilot to its source-backed finish ID. Use the approved scheme and exact sheet/crop, not a material count, DCC slot number or name similarity. |
| `files` | Nonempty list of pins: accepted survey/datum and finish references (include the exact crop) on `reference`; exactly one saved pilot artifact on `observed`. |

Record exact sheet/crop and datum locators in the intake evidence. Measure from the named files independently; copying reference numbers into readback is not measurement. Use positive job-bound limits from the accepted source/brief, with absolute component deltas strictly below each limit (equality holds). This is a pilot comparison, not a replacement for regulation tolerances or export readback. Missing/extra landmark, level or zone IDs are errors. Attach the result (`plan_sha256` binds both sides and the artifact pin) to the existing first-piece approval request. Only Artem's **separate** approval of that exact pilot unlocks repetition; a changed pilot, scope, or source needs new evidence and approval.

## Shared decisions before fan-out

```bash
uv run python tools/qa/production_preflight.py fan-out FAN_OUT.json
```

`schema: "fan-out/1"`; `decisions` maps canonical shared keys to `{ "value": "…", "ref": "…", "status": "resolved" }`; `briefs` is a nonempty list of `{ "worker": "…", "claims": { "key": "value" } }`. Use printable strings with exact values, not synonyms. IDs contain ASCII letters, digits, `.`, `_` or `-`, starting with a letter or digit. Every proposed brief declares every shared key, including those inherited from the common contract. Include frame/datum, scope, and finish/source authority whenever shared. Record the same canonical claims in the actual cards; do not validate a parallel copy with different claims.

A conflict names the key, offending worker and referenced expected decision and empties the *whole* `admitted` list. Missing or unresolved decisions hold too. The coordinator must identify shared claims from the complete sources and written brief; this is not free-text inference or verification of a decision reference. If sources disagree and the user has not decided, do not choose a winner: send one intake question and reconcile the shared decision and all drafts before issuing cards. Exit 0 allows only the admitted briefs from that exact `plan_sha256`; it does not waive the first-piece approval where repetition is planned.

## Verified stage resume

```bash
uv run python tools/qa/production_preflight.py resume RESUME.json
```

Freeze `schema: "verified-resume/1"`, `run_id`, `inputs` (source, recipe/config and approved decisions as file pins), and ordered `stages`. Each stage has `id`, `artifact` (checked-file destination), `receipt` (JSON path), and `checks` (nonempty list of exact required check IDs). Plan destinations are immutable; build attempts use different versioned files. The normal stage verifier, not an agent's memory, supplies the check results. After verifying a saved artifact, seal the receipt in the reserved path with precisely:

```json
{
  "stage": "body",
  "plan_sha256": "<SHA-256 of the exact frozen plan bytes>",
  "previous_receipt_sha256": null,
  "artifact_sha256": "<SHA-256 of the verified saved file>",
  "status": "pass",
  "checks": {"readback": "pass", "dimensions": "pass"}
}
```

The first stage has `previous_receipt_sha256: null`; later stages name the previous receipt's exact byte hash. Exit 0 and `checkpoint` select the last **contiguous** verified artifact/receipt; `next_stage` is the first stage without a receipt (null when complete). If nothing was verified, `checkpoint` is null: start from pinned inputs. Do not consume or overwrite an unsealed file as a checkpoint; retain it and redo the stage on a fresh version from the selected input. If interrupted after placing the artifact, reverify it independently before sealing it, or preserve it and repair the run plan explicitly. If a receipt exists but is stale, malformed, failed, or out of order, exit nonzero and return no checkpoint to consume. Resolve the discrepancy and reverify before resuming; do not skip the bad stage, rewrite a failed receipt to say `pass`, or infer validity from an exit code, filename, or timestamp. Changed accepted sources/config require a new run. This is a stage recovery pointer, not the [final checklist](TASK_TO_MODEL.md#machine-walk-read-only-no-dcc-execution).
