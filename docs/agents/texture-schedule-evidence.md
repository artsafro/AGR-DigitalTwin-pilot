# OKS VPM texture schedule contract (#2376)

This is the read-only OKS VPM texture-schedule stage. It is the #2302 v012 `inventory.py` route
(verify each listed source map against the job manifest, read it, derive the course scale and record
the phase) with every K3 value replaced by an explicit request field. It does not run a DCC, draw a
sheet, assign IDs, write the schedule file, approve anything, or start UV. No project acceptance is
asserted here; a worker agent never writes either receipt.

## Entry points (one core)

- CLI: `uv run agr texture-schedule SCHEDULE_REQUEST.json [--approval ACCEPTED_SCHEDULE_RECEIPT.json]`
  prints exactly one `agr-texture-schedule-result/1` JSON line. Exit `0` only for `status: pass`;
  `1` for `fail` or `needs_human`; `2` for an invalid request (it still prints one fail JSON).
- MCP: `agr_oks_texture_schedule` with `request` and optional `approval` (same paths, read-only,
  `offline` host). Both call `dt_ai.intake.texture_schedule.run_texture_schedule`, which calls
  `build_texture_schedule`. The accepted ID set is re-verified at the start and at the end through the
  shared #2375 core `run_material_ids` ([contract](material-id-evidence.md)); a caller-supplied ID
  result is never authority.

## Request

`TextureScheduleRequest` (unknown fields rejected; `ids.*` and `sources` resolve against the request
file's directory; map paths are the exact `files[].path` strings of `$JOB/sources.json`):

| Field | Meaning |
|---|---|
| `scope` | `{job_id, run_id, object_id, selection, version}`; must equal the ID review scope. |
| `ids` | `{request, receipt}`: the `agr material-ids` request and accepted ID receipt. |
| `sources` | `$JOB/sources.json`; its `job` must equal `scope.job_id`. |
| `rows[]` | `{working_id, library_id, finish, disposition: textured\|untextured, maps: {Diffuse, ERM, Normal}, tile, phase}` |

`tile` is null (missing) or one of
- `course`: `{basis, source, floor_height_mm, floor_course_count, tile_course_count, tile_unit_count, joint_px}` →
  `course_mm = floor_height_mm / floor_course_count`, `repeat_mm = course_mm * tile_course_count`,
  `pattern_width_mm = repeat_mm / tile_unit_count`, `joint_mm = repeat_mm * joint_px / map_px`,
  `pixels_per_m = map_px * 1000 / repeat_mm` (`map_px` = verified Diffuse width);
- `repeat`: `{basis, source, repeat_mm, joint_mm}`.

`basis` is `approved` or `local_trial`; a local trial is an unresolved row. Numbers must be finite and
positive. There are no defaults: K3's 38 courses / 3150 mm / 48-course tile are not rules.

## Result

`status` is `pass`, `needs_human` or `fail`; plus `scope`, `errors`, `ids` (`hashes`, `approval_ref`
of the ID review), `sources_sha256`, `rows`, `schedule_sha256`, `approval_ref`, `uv_allowed`
(true only for `pass`). One row per accepted working ID, with `library_ids`, `roles`, `face_count`,
`finish`, `maps` (path, sha256, size, mode per verified map), derived `tile`, `phase`, `disposition`
(`scheduled`, `untextured` or `unresolved`) and `reasons`.

A row is unresolved, and named in `errors`, when: there is no row or a duplicate row; the library ID
is not the accepted one; a mandatory map (Diffuse, ERM, Normal; reg p.30 §5.1.4) is null, not listed
in `sources.json`, differs from its listed SHA-256, is not a readable PNG, is not a 2048/4096 square,
has the wrong mode (ERM/Normal RGB, Diffuse RGB/RGBA) or ERM/Normal is larger than Diffuse; the tile
is missing or a local trial; the phase is missing; `untextured` is used for non-glass faces or carries
maps/tile. A row for an ID outside the accepted set, a file aliasing another input, a map with the
same bytes as an ID evidence file, or an input changed during the run is an error.

With no errors and no `--approval`, the complete schedule is `needs_human`: show it and record the
project decision as `agr-texture-schedule-project-review/1` `{schema, scope, status, decision,
coverage, approval_ref, schedule_sha256}`. Only `project` + `accept` + `whole` with the exact scope and
`schedule_sha256` gives `pass`.

Executable witnesses: `tests/test_texture_schedule_2376.py` (core, CLI, MCP, fresh-process CLI).
