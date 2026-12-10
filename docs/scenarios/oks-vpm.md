# Cell oks-vpm — OKS building, VPM

One OKS (building, its usable roof, its MainGlass) delivered as a VPM ZIP: FBX + optional `_Light.fbx` + GeoJSON +
external PNG UDIM sets. Ground, MAF and Flora of the same site are the `ground-vpm` cell. Router table:
[scenarios.json](scenarios.json); procedure: the `scenario` skill.

## Read first (in this order, only what the task touches)

1. [requirements-2026.md](../domain/requirements-2026.md) section «HP (VPM)» — the regulation rows (FBX, ZIP, GeoJSON,
   geometry, materials, UDIM, UCX).
2. [TASK_TO_MODEL.md](../procedure/TASK_TO_MODEL.md) — fixed gates and the evidence checklist.
3. Area sheets for the stages in play: [body](../domain/areas/body.md), [windows](../domain/areas/windows.md),
   [decor](../domain/areas/decor.md), [textures](../domain/areas/textures.md), [uv-atlas](../domain/areas/uv-atlas.md),
   [ucx](../domain/areas/ucx.md), [package](../domain/areas/package.md).
4. [AGR Tools OVERVIEW](../agr-tools/OVERVIEW.md) when the work runs in 3ds Max (stages 0–9).
5. The closest etalon below, its `jobs/<ID>/TASK.md` and case study.
6. GeoAGR (the team's legacy Max combine) only when a task names a GeoAGR tool: `C:\x\GeoAGR-private\docs\reference\README.md`
   (outside the repo, read-only).

## Rules that bind this cell

| Topic | Rule |
|---|---|
| Passport | `jobs/<ID>/passport.json` (K1) is required for every task, on any route; this supersedes the AGR-Tools-only scope of [D247] [D397]. |
| Budget | PartsList `triangle_budget` is the allocated project budget for NPM/VPM: ≤ 150 000 triangles per OKS FBX per profile [D010/D161]; not the regulation ceiling (VPM 1 000 000), which stays in budgets/QA [D276] |
| Texel | VPM diffuse 512–1706 px/m [D160]; AGR Tools grid 3.6 m per tile at 1000 px/m [D207] (adapter only); new work: 3.8-4.0 m per 4096, ~1.97 m per 2048 [D320] |
| UDIM | body numbered per mesh from 1001 [D209]; all glass UVs in 1001, no maps on glass [D221] |
| Windows | library first, types by form + size [D140]; families F100 / F73 / F58 [D204] |
| Modelling split | inset elements vs texture parts, plinth per project, reason line in the job report [D336]; list: [SKELETONS.md](../agents/SKELETONS-stages.md#oks-modelling-split-d336) |
| Topology | xView clean: vertices 2 mm = 0, faces 5 mm = 0 [D152]; continue loops and rings [D200] |
| Decor | embed 10–20 mm into the facade [D199] |
| Hand-off | a non-triangulated work FBX next to the ZIP [D198]; final export from Max or Blender, Max preferred [D212] |
| External data | MSK-77 by the customer's DWG (or the customer's GeoJSON point); FNO from SINTEZ; GeoJSON = the customer's file; УКЭП by the customer [D220], [D163] |
| UCX | gap 2 mm – 1 cm [D098], SINTEZ too-close < 0.2 mm checked separately [D162] |

## Route by stage

| Stage | Route today | Status |
|---|---|---|
| **0. Scene prepare** [D390] | `agr scene prepare SRC.fbx --out NEW_DIR` (Revit FBX; rules `library/scene_layers/revit_layers_v001.json`): агент предлагает раскладку -> Артём правит в Max и принимает (`<job>_split_ACCEPTED`) -> агент работает по принятым слоям; every later stage reads only its accepted layer | Revit FBX only; Max readback of the accepted file and the Site (DWG/DXF) variant are open (#1867) |
| Source intake | [`agr source-intake`](#drawing-intake-request) / MCP `agr_oks_source_intake`; skill `analyze-architectural-source`, 2D branch | explicit sheet maps/datums; rectangular facade outlines only, no inferred depth or world placement |
| Body (stage 1) | `uv run agr body PLAN NEW_OUT` — lattice only, every profile [D373], [D392] (core `tools/methods/body/body_lattice.py`); a bad mesh is rebuilt from a fixed plan, never repaired | real NPM body: Sokolniki v006 accepted [D409], PR #1833; this is not VPM delivery acceptance |
| Mesh quality (after body) | [Scoped, SHA-pinned OBSERVE contract](oks-vpm/mesh-quality/CONTEXT.md) (`agr mesh-quality` or `agr_mesh_quality`) | Diagnostic only; technical failures produce no report, and completed findings do not return work or approve the body |
| Windows, capsules, roof | [Window first-piece review](../agents/window-samples-adapter.md): `agr window-samples` on an accepted body, headless Blender deviation [D255]. Later production remains AGR Tools stages 2–4 (Max, frozen at 1.1.x [D393]); etalon job scripts are precedent, not an automatic fallback. | One sample per type and visual decision [D471]; no repetition, capsule, roof or export in the shared sample command |
| Floor assembly | [`agr floor-assembly` / `agr_floor_assembly`](#floor-assembly-request) | Shared DEC-06 substeps; stage 2–4 Max apply requires the operator [D231]; no subset unlocks repetition |
| Materials, UDIM, textures | AGR Tools stages 5–6; `tools/materials/` | partial; texel checked by V009 |
| Recolour an accepted master | [R1 — colouring](../procedure/node-r1-colouring.md) + the job's approved recipe. AC09 owner: the AC08 v010 recipe via [`recipe_adapter.py`](../../jobs/TEC26-OKS/AC09/recipe_adapter.py) (`execute`); [`run_building.sh`](../../jobs/TEC26-OKS/AC09/run_building.sh) shows the recipe stages, but running it end to end would rebuild UV and deliver both profiles. See the [AC09 build report](../../jobs/TEC26-OKS/AC09/BUILD_REPORT.md). | First map the specified side to its IDs and texture on a copy. If the existing recipe cannot isolate that side, stop and ask; do not introduce a second recolour script. Read back vertices, IDs and UV against the accepted master and compare the finish with the approved source (AC09: slide 53). For a VPM ZIP request, name both owners in the plan: this AC08 v010 → AC09 recipe for recolour, and `agr package-vpm` (`package_core`) for ZIP after matching `export_meta` and readback; otherwise stop before ZIP. |
| UCX | `agr ucx MODEL OUT Main` [D330] (`ucx_build` → FBX readback → `ucx10_core` gap check + V010); gap fix: AGR Tools `ucx.gap` in Max on an export copy | no Main UCX case accepted |
| Master QA before export | `runtime.master_topology(nodes)` in AGR Tools; `uv run python tools/qa/master_topology.py MASTER.blend --out NEW.json` for agents (also work FBX / JSON inventory); run beside xView **before** delivery triangulation [D312] | n-gons fail; per-object triangle count/share reported; quads pass; checked Max export refuses a failed master before its triangle snapshot |
| Export, readback | Max export [D212]; `tools/blender/fbx_readback.py`; `dt qa xview` | proven |
| Package and checks | `agr package-vpm` ([`tools/derive/package_vpm.py`](../../tools/derive/package_vpm.py) → [`package_core.py`](../../adapters/max/agr_tools/package_core.py)); AGR Tools stage 9; `tools/qa/validate_package.py`; SINTEZ AGR Checker | **STOP before ZIP** without matching `export_meta` for the new FBX. Use the job's export recipe (AC08 v010 [sidecar example](../../jobs/TEC26-OKS/AC08/pilot-v010/export_meta.json), not metadata to copy) and export readback; unpack and read back the actual ZIP for package QA. Validator V001–V013 partial; no package has reached passed=true yet. |

For the OKS trail, prepare the [Step 3 modelling-plan sheet](../procedure/oks-modelling-plan.md)
from the human-accepted Step 0 split and obtain picture acceptance before modelling.

For an operator-confirmed single-floor split, see the [measured wall-band and review contract](../agents/body-review-adapter.md) (#2286). The review receipt stops at `awaiting_decision`; it does not grant permission to model windows.

For “find the deferred window drawing”, use the [job-scoped drawing lookup](../../routes/revit-intake.md#deferred-drawing-lookup-2298)
before revising the sample. A file list or title match is not a checked detail.

The stage-1 body has no alternative route: the lattice [D373]; [D250] and VARIANTS R14 for the body are history
[D392]. For windows / roof, **after Gate 1**, when **Max is held**, a Max step may run in an agent-owned Blender
as `path: deviation` [D255]. Append the [deviation log](../procedure/TASK_TO_MODEL.md#free-path-and-deviation-log)
before continuing; all eight gates remain required, including before/after invariants, export readback,
visual acceptance and final SINTEZ. This route permission is not Gate 1 approval or a waiver of a failed check.

## Drawing intake request

Run `uv run --extra cad agr source-intake REQUEST.json --sha256 APPROVED_SHA --out NEW.json` from the
repository. For MCP, use `agr_oks_source_intake` with `request`, `sha256` and optional `out`; start the
server with `uv run --extra cad --extra agr-mcp agr-mcp`. This is not the Max preview tool `agr_source_intake`.

For all routes, `REQUEST.json` contains `route`, `approval_status: "approved"`, `approval_ref`, `source`
(the registered `.dwg`) and `source_sha256`. Take the SHA-256 of the exact request bytes from the recorded
review; do not compute a replacement when a request changes. `approval_ref` refers to existing project
evidence; the command consumes it, not authenticates a person or approves a gate. Input paths are relative
to the request file unless absolute. Use a fresh output with an existing parent directory.

- `convert` (AutoCAD lane, CLI only): use `--out NEW_DIR`. Wraps `dwg_to_dxf.py` with the installed
  `accoreconsole`, on a byte-checked copy. Produces `derivative.dxf` and `provenance.json`, not measurement.
- `census`, `plan`, `schedule`: also require `dxf`, `dxf_sha256`, `provenance` (the hash-bound conversion
  receipt), `sheet` (exact DXF layout name), `region` (reviewed name), `handles` (exact nonempty set of
  model-space entity handles associated with this sheet/region by the review), and `datum_m`.
  The command does not infer handle membership from paper-space viewports. `census` inventories only these
  model-space entities; it does not report paper annotations or viewport geometry.
- `plan` also requires `levels_m` (increasing, starts at `datum_m`), `origin_mm: [x,y]`,
  `frame_shift_m: [x,y]`, `contour_source` (`lines` or `hatch`), and `layers` (role map for exactly the
  selected layers, using `plan_from_dxf.py` roles). No opening depths are inferred.
- `schedule` also requires `mapping` (the `facade_openings_from_dxf.py` map: `facades`, `openings`, `drop`),
  covering every selected handle. Every facade frame uses the selected datum. Only rectangular 2D outlines
  are measured; no facade-to-plan registration or opening depth.

Require `status: "pass"` (CLI exit 0). For measurement routes, use `scope`, `derivative`, `evidence` and
`excluded` from the result. A `fail` stops the route; a pass is only evidence for the requested operation,
not acceptance of the source, a model, Gate 1, or a delivery. Inputs and earlier output versions stay read-only.

## Floor assembly request

Run `uv run agr floor-assembly REQUEST.json` or send the same JSON object as the
arguments to MCP `agr_floor_assembly`. Use absolute paths and a fresh version
directory (`out`) under an existing parent. Bind all evidence to the trusted,
current job/run, not to a similarly named sample or report.

| `operation` | Other request keys | Result |
|---|---|---|
| `decor-measure` | `source` (working `.blend`), `scope` (DEC-06 `strips`, `cladding`, `context`, source and plan SHA-256), `plan` (accepted ring plan), `out` | `sections.json` with each strip's measured disposition. `pass`/exit 0 only for the measured detached scope, never an assembly approval. Any unresolved strip (including the threshold band) returns `fail` and leaves the report for review. |
| `decor-apply` | Same keys, plus `body` (accepted `.blend`), `report` (exact `sections.json`), `decision` (trusted DEC-06 disposition with report/body digests, explicit reviewed/deferred IDs and decision reference) | The existing tool copies only measured, approved detached strips. `fail`/`awaiting_visual_review` with the new copy's receipt means stop and review the exact images; it does not certify completion. |
| `repeat`, `capsules`, `roof` | None; these requests identify the unavailable apply operation, not authorization evidence | `fail`/`needs_human`: `win.place`, `body.capsules`, `body.roof` apply is panel/dock only [D231]. No live Max call or automatic fallback. |

Use the structured result (`structuredContent.result` in MCP), not just transport
success. `assembly_accepted` and `serial_placement_allowed` are always false. In
particular, K3's 36/102 strip copy, a pending window proposal or a deferred drawing
do not authorize repetition (#2297, #2299, #2302). Render capsules behind glass
are not UCX. Missing/stale input or unavailable Blender returns a reason, not pass.

## Show the current stage [D468]

For «покажи предложение», if the job has `selection`, call `agr stage-sheet JOB 0`. It shows only the
confirmed diagnostic slice from the source index and selected measurements, not a split or Gate 1 approval.
Stop on an unconfirmed scope; do not fall back to a full import or to Step 3.

For an ordinary job without `selection`, call `agr stage-sheet JOB 3`. The scenario selects the current artefact:
without a human-accepted split it returns **Step 0, not accepted**, with the split proposal or an explicitly
scoped inventory proposal. With an accepted split it generates the Step 3 modelling plan and checks
it via #2280. `agr stage-sheet JOB readback` selects the existing saved-scene review renderer.
The receipt binds the picture, numbered Russian review criteria, exact question groups, and current
inputs. No question may be shown without its matching panel. A fallback plan is labelled as such.

Before the run, the executor reads `jobs/<ID>/TASK.md`, `STATE.md`, `PASSPORT.md` and `sources.json`
read-only (see `job_reads` in [scenarios.json](scenarios.json)). The adapter owns the job-local input selection,
inline display in the user's session, and forwarding the user's verbatim reply. See the
[stage-sheet adapter contract](../agents/stage-sheet-adapter.md) for the API, permissions and examples.

## Etalons

- `jobs/elv-tc-vpm` — VPM only from a Revit FBX + AGR booklet; accepted 2026-11-05 (geometry accepted, not delivered [#1441]); first passed=true attempt (D220).
- `jobs/KPP1` — VPM + NPM v005, [case study](../agr/case_studies/KPP1_VPM_NPM_V005.md).
- `jobs/PSU275` — [delivery v003](../agr/case_studies/PSU275_VPM_NPM_DELIVERY_V003.md).
- `jobs/skug26-k5-ac` — AC screens texture, [case study](../agr/case_studies/SKUG26_K5_AC_SCREENS_VPM.md).

## Checks

`tools/qa/validate_package.py` stages V001–V004, V007–V013 for VPM ([validation.md](../domain/validation.md)), `--scene`
for the UV, texel and UCX stages; `dt qa xview` [D152]; SINTEZ AGR Checker before the hand-off; manual V016, V017.

## Minimal contract (ask once, ≤ 5 questions, each with a recommendation)

- **Source**: which file is the geometry authority (Revit FBX, Max scene, album) and which wins on conflict.
- **Address stem** and OKS index (`SM_<Address>_NNN`, reg 1.3.x).
- **Placement**: customer DWG or the customer's GeoJSON point; the customer's GeoJSON file.
- **Etalon**: which accepted job this one should look like (texel, joints, palette) — in numbers.
- **Не трогать**: source files, geometry that matches the album, anything the user finished by hand.
- **Acceptance**: what passed=true means for this job (lights, signage, УКЭП in or out).
- **Pilot**: one facade end to end, a picture to the user, then the rest.

## Known gaps (do not assume a tool exists)

For a local exterior-finish comparison after **working ID acceptance**, OpenCode and DSH can call
[`agr finish-trial`](../agents/finish-trial-adapter.md). Do not schedule it before that acceptance;
a separately requested experiment leaves the ordinary route and all approvals untouched.

Before showing a BODY part (`standard`), run
`uv run python tools/qa/body_layout.py MASTER.blend --profile VPM-OKS --part BODY_OBJECT --out NEW.json`.
This invokes `twinqa.look.part_layout_report`: per-part wall diagonals, sliver strips,
triangle fans (face ids/positions; report-only [D227]) **and** independent `quad_dominance` [D129].
Thresholds are named orchestrator defaults, user may change; [definitions/evidence](../research/body-wall-layout-1446.md).
Decor embed [D199] and T-junction continuity [D200] also exist in `src/twinqa/look.py`.
No shared NPM↔VPM derive command (T-DER-2); `_Light.fbx` content has no validator stage;
the GeoJSON generator `export.geojson_write` is not delivery-ready until the customer examples are studied [D220].

## Detached strips — DEC-06 measurement and partial application (#2299)

Use a hash-pinned **decided source `.blend` copy** (the split upstream of `agr body`), its
BodyPlan, and the already accepted `body.blend`. Do not regenerate or edit the body.

```bash
uv run agr decor measure SPLIT.blend --scope SCOPE.json --plan BodyPlan.json --out NEW_MEASURE_DIR
uv run agr decor apply SPLIT.blend --report NEW_MEASURE_DIR/sections.json --body ACCEPTED.blend --decision APPLICATION.json --out NEW_COPY_DIR
```

- `SCOPE.json`: `source_sha256`, `plan_sha256`, `strips`, `cladding`, `context`. The last three
  are explicit scene object IDs from the decided floor inventory. `cladding` is the subset
  of `context` eligible as the facade reference; other context objects are tested as blockers.
  The BodyPlan supplies one counterclockwise outer ring in the same world frame (metres).
- `sections.json`: mid-band samples from nearby cladding level breaks. The closest ring edge
  seeds the outside direction; the outermost coherent plane must span the sampled strip width
  and shoulders. Each section records the support ID, contributing source IDs, normal and plane.
  Projection is measured to the outside edge; air gap to the rear edge, both in millimetres.
  A competing edge, side return, change of plane, or intervening context withholds a supported
  measurement or disposition. Candidate distances are diagnostic only. This is sampled evidence,
  not a continuous clearance or fastening certificate. Even exactly 50 mm never triggers baking.
- `APPLICATION.json` consumes, but does not store or infer, an approval: `reference` (existing
  approval evidence), `report_sha256`, `body_sha256`, `approved_ids`, `deferred_ids`. The caller
  authenticates the approval; the command verifies hashes and the exact partition, and transfers
  only explicitly approved strips with detached measurements.
- The new copy is reopened before publication to check unchanged body objects, strip coordinates
  and positive normal gaps at the approved sections. Show `overview.png` and same-camera
  `comparison.png`; `receipt.json` stops at `awaiting_visual_review`. This is not full-facade
  acceptance, permission to repeat this floor, or delivery.
