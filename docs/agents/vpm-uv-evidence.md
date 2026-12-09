# OKS VPM UV stage contract (#2377)

`agr vpm-uv` exposes the existing VPM UV route for the accepted working IDs of one floor. It
projects and scales the scoped faces on a new copy of the accepted ID scene and reads the saved
master back. It does not number UDIM tiles, export or validate maps (vpm-udim stage, #2378), cut
texel quads, change geometry or materials, approve anything, or move AGR Tools code (D393: the Max
UV workflow stays the manual route).

## Entry points (one core)

- CLI: `uv run agr vpm-uv UV_REQUEST.json --out NEW_UV_DIR` prints exactly one
  `agr-vpm-uv-result/1` JSON line. Exit `0` only for `status: pass`; `1` for `fail`; `2` for an
  invalid request (it still prints one fail JSON).
- MCP: `agr_oks_vpm_uv` with `request` and `out` (same paths; not read-only: it writes the new
  directory; `offline` host, no 3ds Max). Both call `dt_ai.intake.vpm_uv_stage.run_vpm_uv`, which
  calls `build_vpm_uv`.
- Blender: `TWINQA_BLENDER` or the pinned 5.1 install (`dt_ai.core.blender_runner`). A missing
  executable is `fail` with `dcc: not_found` and writes nothing; it is never `pass`.

## Request

`VpmUvRequest` (unknown fields rejected; `scene` and `schedule.*` resolve against the request file's
directory):

| Field | Meaning |
|---|---|
| `scope` | `{job_id, run_id, object_id, selection, version}`; must equal the schedule and ID scope. |
| `schedule` | `{request, approval}`: the `agr texture-schedule` request and its accepted receipt. |
| `scene` | the native `.blend` whose bytes are the accepted ID evidence `scene`. |
| `uv_layer` | the UV layer to write; it must exist on every scoped object. |
| `working_ids` | nonempty, unique positive working IDs to project; every other face is out of scope. |

## Authority (re-verified at use time)

1. `run_texture_schedule(request, approval)` must be `pass` (`uv_allowed`) for this scope, at the
   start and again after the native run (a changed result is `fail`).
2. `run_material_ids` on the schedule's `ids` must be `pass` with the same hashes the schedule used;
   its faces (`mesh` = Blender object name, `index` = polygon index) give the native scope.
3. The scene file's SHA-256 must equal the accepted `scene` hash; request, scene and schedule
   files must not alias each other and must not change during the run.
4. Each requested ID must be a `scheduled` schedule row with a finite positive `tile.repeat_mm`.
   An unscheduled, `untextured` or unresolved ID, a duplicate, or two face IDs naming one native
   face is a named error.

Only then is `NEW_UV_DIR` created (it must not exist; its parent must).

## Native step (`tools/blender/vpm_uv_stage_blender.py`)

Opens the scene, refuses before any write when units are not METRIC/1.0, an object is missing or
not a mesh, its mesh is shared by several objects, a scoped object has modifiers or shape keys
(`object <name>: has modifiers [...]` / `has shape keys [...]`: UVs go into the base mesh, so
evaluated copies or mirrors would carry unproven UVs), the UV layer is missing, an index is out of
range, or a scoped face shares a UV-continuous edge with an out-of-scope face (`UV island crosses
the scope at faces a/b`). For each scoped face: world-metre `vpm_uv.project` (winding follows the
face normal) and `vpm_uv.period_local` with `S = P = repeat_mm / 1000` on both axes and no pad (a
whole-period shift keeps the phase; the shift is reported as `shift_m`). Saves
`uv_master.partial.blend`, reopens the saved bytes and checks: scoped loops equal the computed UV,
every other loop of the layer is bit-identical, and geometry, transforms, materials and every other
UV layer of every object are unchanged.

## Result

`status` (`pass`/`fail`), `scope`, `errors`, `schedule` (`schedule_sha256`, `approval_ref`),
`scene_sha256`, `uv_layer`, `working_ids`, `faces` (`face_id`, `object`, `index`, `working_id`,
`S_m`, `world_area_m2`, `scale_ratio` = sqrt(UV area * S^2 / world area), `shift_m`), `scope_seams`
per object (`shared_edges`, `seam_edges` between scoped faces), `out_of_scope_unchanged`, `master`
(`path`, `sha256` of `uv_master.blend`, only on pass), `dcc`, `udim_assigned: false`,
`next_stage: vpm-udim`. The core passes only when the native report is `pass`, the readback face set
equals the plan, every `scale_ratio` is strictly within 1e-4 of 1 (exactly at 1e-4 fails) and `out_of_scope_unchanged` is `true`;
only then is the partial master renamed to `uv_master.blend`. `NEW_UV_DIR` also keeps `plan.json`,
`native.json`, `blender.log` and `report.json` (the same result, written on pass and on fail).

Executable witnesses: `tests/test_vpm_uv_2377.py` (real Blender master, CLI, MCP, fresh-process CLI,
evidence gates and an injected native report that is never trusted).
