# Working material ID review contract (#2375)

This is the read-only OKS VPM material-ID evidence consumer. It does not enumerate a live DCC scene, draw or show a sheet, assign IDs, edit a library, confirm a review, or start texture scheduling or UV. The scenario registry remains a gap until the producer and the trusted authority are wired into both public entry points. No project acceptance is asserted here.

## Inputs

`MaterialIDsRequest` has `scope` and five input paths: `scene`, `inventory`, `table`, `sheet`, `library`. It accepts no authority file, approval flag, output path or defaults. `scope` is the exact tuple of nonempty strings `job_id`, `run_id`, `object_id`, `selection`, `version`. Paths should be absolute or relative to the invoking process's working directory. `library` names an exact version of the AGR Tools library, not its moving pointer. `sheet` is the PNG shown for this review. Digests are lowercase SHA-256 of the actual bytes; the existing library loader additionally validates its own LF-normalized and any pinned dependent library digests.

| Document | Required fields |
|---|---|
| `agr-material-id-inventory/1` | `schema`, `scope`, `scene_sha256`, `status: complete`, nonempty `faces`: `{face_id, mesh, index, role, working_id}`. `index` is object-local in the producer's native readback; `face_id` is stable for this snapshot. Role is `main`, `glass`, `frame` or `capsule`. `working_id` is the integer read from the scene, or null if absent. |
| `agr-material-id-table/1` | `schema`, `scope`, `scene_sha256`, `faces`: `{face_id, disposition, working_id, library_id, source, reason?}`. A `matched` face has its observed positive working ID, an **explicit** library ID, and an exact source reference, with no reason. `unresolved` carries null IDs and a reason; its source may be null. The working ID is not the library ID or UDIM. |
| `agr-material-id-project-review/1` | Trusted resolver output: `schema`, `scope`, `status`, `decision`, `coverage`, `approval_ref`, `hashes: {scene, inventory, table, sheet, library}`. Only `project` + `accept` + `whole` with exact scope and hashes can pass. |

The inventory must be complete native readback, separate from the table; reusing the table as an inventory is not evidence. The **trusted host** resolves current authority for the scope independently of all caller-supplied files. It must verify that the inventory is the actual DCC readback, the sheet was shown, and an authoritative decision confirms that whole set on that current version. `ProjectReview` is a normalized adapter return type, not a new project registry or approval format to write. A JSON document claiming `status: project`, matching hashes, an actor name, or a local reply cannot supply that trust. Without an available resolver, no result can pass. The module only reads evidence and delegates the table calculation to `matlib_core.table_plan`; it does not call `matlib_max`, apply a preview or move adapter tools.

## Result consumed by #2376

`agr-material-ids-result/1` returns `status` (`pass` or `fail`), `scope`, `errors`, `faces`, `material_table`, `hashes`, and `approval_ref`. A face row carries `face_id`, `mesh`, `index`, `role`, `observed_working_id`, `working_id`, `library_id`, `source`, `disposition`, and `reason`. Readback faces that cannot be matched carry `disposition: unresolved`, null accepted IDs and a named reason; extra table IDs are named in `errors`. A failure always has an empty `material_table` and null `approval_ref`. `hashes` is null if a complete initial snapshot cannot be read. The consumer must call the shared verifier for its current scope and check `schema`, `status`, scope and exact digest identities at use time; do not accept a caller-supplied JSON result or an earlier pass as authority to start scheduling or UV.

- Isolated positive example: the two measured `shell:0` and `shell:1` faces of `floor-A`/`v002` both have working ID 21, explicitly matched to fixture library ID 71 and a separate reference for each. The fixture's resolver returns whole project acceptance for the exact five hashes. Expect `pass`, both face IDs, and one planner row for library ID 71. No project data is involved.
- Negative examples: switch scope to `floor-B`, add a single byte to the displayed PNG, remove `shell:1`, change the reply to `local`, or omit the resolver. Expect `fail`; even a newer syntactically valid local receipt cannot unblock the next stage.

Executable witnesses: `tests/test_material_ids_2375.py`. File hashes and file identities are compared before and after verification; this detects changes observed at the snapshots, not changes that occur and revert between observations. No files or job state are written by this stage, on success or failure.
