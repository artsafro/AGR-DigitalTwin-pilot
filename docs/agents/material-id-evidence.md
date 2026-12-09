# Working material ID review contract (#2375)

This is the read-only OKS VPM material-ID evidence consumer. It does not enumerate a live DCC scene, draw or show a sheet, assign IDs, edit a library, confirm a review, or start texture scheduling or UV. No project acceptance is asserted here.

## Entry points (one core)

- CLI: `uv run agr material-ids ID_REQUEST.json --receipt ACCEPTED_ID_RECEIPT.json` prints exactly one `agr-material-ids-result/1` JSON line. Exit `0` only for `status: pass`; `1` for a failed review (including a missing receipt); `2` for an invalid request (it still prints one fail JSON).
- MCP: `agr_oks_material_ids` with `request` and optional `receipt` (same paths, read-only, `offline` host; start the server with `uv run --extra agr-mcp agr-mcp`). Both call `dt_ai.intake.material_ids.run_material_ids`, which calls `review_material_ids`; the table is computed by AGR Tools' `matlib_core.table_plan`, not copied.

The request file is `MaterialIDsRequest` JSON; its relative input paths resolve against the request file's directory. The receipt is read by a thin loader with no new review semantics (orchestrator decision on #2375, 2026-12-09: no #2302 review loader exists in the repository, the K3 sheets were one-off sealed scripts). It is the `agr-material-id-project-review/1` record below, written from the recorded project decision by the orchestrator/client holding the original reply, as for #2276 project records; this command never writes it, and a local `stage-decision` reply is not a receipt. The receipt must be a separate regular file (no alias of the request or an input) and must not change during the run.

## Inputs

`MaterialIDsRequest` has `scope` and five input paths: `scene`, `inventory`, `table`, `sheet`, `library`. It accepts no authority field, approval flag, output path or defaults (unknown fields are rejected). `scope` is the exact tuple of nonempty strings `job_id`, `run_id`, `object_id`, `selection`, `version`. `library` names an exact version of the AGR Tools library, not its moving pointer. `sheet` is the PNG shown for this review. Digests are lowercase SHA-256 of the actual bytes; the existing library loader additionally validates its own LF-normalized and any pinned dependent library digests.

| Document | Required fields |
|---|---|
| `agr-material-id-inventory/1` | `schema`, `scope`, `scene_sha256`, `status: complete`, nonempty `faces`: `{face_id, mesh, index, role, working_id}`. `index` is object-local in the producer's native readback; `face_id` is stable for this snapshot. Role is `main`, `glass`, `frame` or `capsule`. `working_id` is the integer read from the scene, or null if absent. |
| `agr-material-id-table/1` | `schema`, `scope`, `scene_sha256`, `faces`: `{face_id, disposition, working_id, library_id, source, reason?}`. A `matched` face has its observed positive working ID, an **explicit** library ID, and an exact source reference, with no reason. `unresolved` carries null IDs and a reason; its source may be null. The working ID is not the library ID or UDIM. |
| `agr-material-id-project-review/1` | Accepted ID receipt (CLI `--receipt`, MCP `receipt`): `schema`, `scope`, `status`, `decision`, `coverage`, `approval_ref`, `hashes: {scene, inventory, table, sheet, library}`. Only `project` + `accept` + `whole` with exact scope and hashes can pass. |

The inventory must be complete native readback, separate from the table; reusing the table as an inventory is not evidence. The receipt's writer is responsible for its authority: it records that the inventory is the actual DCC readback, the sheet was shown, and the project decision confirms that whole set on that current version. A JSON document is checked for form, scope and digests only; this command does not authenticate a person. Without a receipt, or with a `local`/`pending`/`partial`/`reject` one, no result can pass. The module only reads evidence and delegates the table calculation to `matlib_core.table_plan`; it does not call `matlib_max`, apply a preview or move adapter tools.

## Result consumed by #2376

`agr-material-ids-result/1` returns `status` (`pass` or `fail`), `scope`, `errors`, `faces`, `material_table`, `hashes`, and `approval_ref`. A face row carries `face_id`, `mesh`, `index`, `role`, `observed_working_id`, `working_id`, `library_id`, `source`, `disposition`, and `reason`. Readback faces that cannot be matched carry `disposition: unresolved`, null accepted IDs and a named reason; extra table IDs are named in `errors`. A failure always has an empty `material_table` and null `approval_ref`. `hashes` is null if a complete initial snapshot cannot be read. The consumer must call the shared verifier for its current scope and check `schema`, `status`, scope and exact digest identities at use time; do not accept a caller-supplied JSON result or an earlier pass as authority to start scheduling or UV.

- Isolated positive example: the two measured `shell:0` and `shell:1` faces of `floor-A`/`v002` both have working ID 21, explicitly matched to fixture library ID 71 and a separate reference for each. The fixture's resolver returns whole project acceptance for the exact five hashes. Expect `pass`, both face IDs, and one planner row for library ID 71. No project data is involved.
- Negative examples: switch scope to `floor-B`, add a single byte to the displayed PNG, remove `shell:1`, change the reply to `local`, or omit the resolver. Expect `fail`; even a newer syntactically valid local receipt cannot unblock the next stage.

Executable witnesses: `tests/test_material_ids_2375.py` (core, CLI, MCP and a fresh-process CLI). File hashes and file identities are compared before and after verification; this detects changes observed at the snapshots, not changes that occur and revert between observations. No files or job state are written by this stage, on success or failure.
