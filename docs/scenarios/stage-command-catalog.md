# Scenario stage command catalog (v1)

Consumers read [stage-command-catalog.json](stage-command-catalog.json), not the command examples in Markdown.
The catalog is an inventory of callable entry points, not an executor, gate verdict, or substitute for the
[VPM contracts](INDEX.md) and [NPM contracts](INDEX-npm.md). Read the current contract and stop at unresolved prerequisites, including the
explicit product choice for a fresh FBX. A command can succeed while awaiting a human decision.

- `scenarios` follows [scenarios.json](scenarios.json) order, including its ordered `stage_contracts`. A
  scenario is `contracted` (OKS), `planned` (skeleton route), or `frozen` (OKS NPM-lite, D405).
  An empty `stages` array never indicates passing coverage. Every contracted stage is `available` or
  `missing`. A `missing` stage points to its individual open issue under [#2369](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2369)
  and can still list partial calls (e.g. `inspect` cannot clear Gate 1).
- `commands` is keyed by command ID. The exact invocation is `argv` followed by the ordered `bindings`.
  Validate the named JSON object against `input_schema` (Draft 2020-12); append each present positional
  value or `option` and value as separate argv entries, without shell interpolation. `kind: flag` emits
  only its option when true; `kind: repeat` emits one option/value pair per item. No extra options,
  commands, or host executable overrides are inferred. The catalog describes scenario argument subsets,
  not every alternate CLI mode.
- `mcp_name` is the tool-name contract for #2384, not proof of server registration. Expose **only**
  `access: agent` in the agent inventory; missing/unknown access never grants admission. `human_reply`
  and `operator` are not agent tools. In particular `stage_decision` is an authenticated adapter relay
  under [D468](../agents/stage-sheet-adapter.md), bound to the displayed sheet bytes, returned stage,
  selected job, real user's verbatim reply and current session. It cannot create project approval.
  `delivery-export` is `human_reply` too (#2423): its CLI never exits 0 because the delivery export
  needs 3ds Max, so the stage is a named operator stop (`answer:delivery-export`), not a missing command.
- `exit_codes` maps decimal strings to outcomes. Keep the actual exit code, including nonzero outcomes
  that produce a diagnostic proposal. `result.codes` identifies which exits guarantee a JSON result
  accepted by `result.schema`. For `stdout`, parse exactly one JSON value. For `json_file`, resolve
  `parameter` from the validated input: read `relative_path` inside a new output directory, or append
  `suffix` to the complete output filename. Consume only a fresh file from the completed invocation,
  never a pre-existing report, and do not infer a pass from schema validity. Refuse unsupported channels
  rather than scraping CLI logs or silently presenting a different output.

## Inspect a planned route

Use `agr scenario-plan ground-npm --stage validate` or MCP `scenario_plan` to look up a step.
The seven planned routes follow the order in [skeletons.json](../agents/skeletons.json), including
optional package triangulation. Check `prerequisites`, the route's `trail` and its `decisions` before
acting. The questions come from [decision-trees.json](../agents/decision-trees.json) with per-route
overrides. The same stage name can require different evidence across routes.

- An `operator` row requires an external handoff. It may expose a typed operator command. Read
  `guidance` as descriptive text only. Never execute it or infer arguments from it.
- A `blocked` row records a gap in the shared tools. Its `reason` explains what is missing.
- `advisories` lists independent read-only checks. A successful check leaves the stage stopped.
  The auxiliary tools in `auxiliary` are also available outside a stage.
- The dry pass executes only contracted scenarios. For Ground, retain the site Gate 1 decision
  before construction. SINTEZ repairs require an explicit request. The MAF plan cannot pass QA.
  NPM ID recovery is operator-only and restricted here to facade intake in a fresh directory.
  Keep an existing ID table as the authority.
- Include the [site layout source](../../routes/site.md#site-npm-uv-layout) when packaging NPM Ground.
  The Ground validator takes its FBX-bound sidecar and `ground=PATH` master. Keep the OKS atlas
  argument with the building validator.

## Staged geometry and manual decisions

The launcher sets `AGR_INTAKE_ROOT`. Put the request and its dependencies under its ordinary
`inputs/` directory. Every file descriptor below is a pin of the form
`{"path":"inputs/a.json","sha256":"<64 lowercase hex digits>"}`. Use operator-staged trusted
inputs. The commands copy and recheck the pinned bytes, never read paths embedded in checker
reports, and leave Gate 1 and operator ownership unchanged.

### Twin review

Run `agr twin-review inputs/request.json --sha256 HASH`. An operator can append
`--out /absolute/staging/previews/review.html` for a new standalone map under the existing
`previews/` directory. Red is missing area, blue is extra area. Each component uses one scale
across three views. Exit 0 means within the requested checks, 1 flags differences for review,
2 refuses incomplete evidence or output conflicts.

```json
{
  "frame": "site-local",
  "tolerance_mm": 10,
  "reference": {
    "file": {"path": "inputs/a.dwg", "sha256": "<drawing hash>"},
    "selection": {"path": "inputs/selection.json", "sha256": "<selection hash>"},
    "ids": {"south": "wall", "south/2A": "opening"}
  },
  "candidate": {
    "file": {"path": "inputs/b.fbx", "sha256": "<model hash>"},
    "ids": {"wall_0": "wall", "window_0_0": "opening"},
    "kinds": {"wall_0": "wall", "window_0_0": "window"}
  }
}
```

- Use one declared metre frame. Align coordinates upstream unless explicitly requesting
  a rigid alignment proposal. Optional `ids` maps source IDs to common IDs one-to-one. Use the actual
  measured panel and panel/opening IDs. Unpaired parts stay visible, including occluded parts.
- DWG, DXF, RVT and IFC use the existing hash-bound `agr facade --measure` selection.
  CadCraft uses `DT_CADCRAFT`, RVT uses `AGR_RVT_IFC`. Inspect `sources` for converter
  limitations. Only selected elevations are in scope. Optional wall and reveal material IDs in
  the selection correspond to FBX labels such as `ID_01`. FBX uses Blender readback
  (`AGR_SCENE_BLENDER`), excluding UCX. Use one render mesh per logical part by default.
- For snapshots supply an `agr-building/1` measurement or JSON with `schema` equal to
  `agr-review-mesh/1`, `units` equal to `m` and a nonempty `parts` list. Each part has
  `id`, `kind`, XYZ `vertices`, zero-based triangular or planar quad `faces` and one
  `materials` label per face. Snapshots carry their own evidence scope. Repeat the native
  measurement when checking the original drawing.
- An optional `library` uses the same descriptor as a source. The reference supplies the
  default inventory. Prototype keys retain local geometry rounded to nine decimal metres,
  oriented faces, kinds and materials. An undeclared FBX type needs a unique labelled shape
  in the library. Near dimensions, ambiguous matches and material conflicts remain suggestions.
  A search never authorizes replacement or publishes a component.
- Bounds, per-material centroids, closure changes and discrete projected boundary distances
  supplement area overlays. A change in the square root of material area over twice the
  linear tolerance also flags review. Projections and aggregate measures can miss internal
  changes. An opening compared with a model constrains only its outer envelope and host
  depth. Inspect the frame, glazing, UVs, topology and checker results separately.

#### Spatial pairing without an ID crosswalk

To compare renamed or reordered components, set `matching` to `spatial` and omit `ids` on
both sides. This opt-in mode ignores all source names during pairing, even identical names.
With the field omitted or set to `id`, the original ID comparison and full library ranking apply.

```json
{
  "frame": "site-local",
  "tolerance_mm": 10,
  "matching": "spatial",
  "reference": {"file": {"path": "inputs/source.rvt", "sha256": "<source hash>"}, "selection": "auto"},
  "candidate": {"file": {"path": "inputs/export.ifc", "sha256": "<export hash>"}, "selection": "auto"}
}
```

`selection: auto` runs the read-only closed-plan exterior proposal on each IFC or RVT
snapshot before measuring it. Check `sources.*.proposal`, the proposed selection digest,
omissions and converter limitations. An empty proposal stops the command. Supply pinned
facade selections for open plans, DWG and DXF. Selection specifies which geometry to measure.
Pairing then relates the measurements across sources. An FBX mesh with unknown type may
be located geometrically and still require a type check. No stage decision follows from a pair.

The pilot assumes one shared coordinate frame in metres and one part per component.

- The grid uses 500 mm cells. Search the 27 adjacent and containing cells. More than 256
  local candidates defers the neighbourhood for review. Incompatible known types, centre
  distances over 500 mm and dimension changes over 500 mm are excluded. For a measured
  opening and a mesh, compare the width and height in the host axes and check depth spill.
- Rank eligible pairs by centre shift plus half the largest dimension change. Require
  reciprocal first choices with more than 2 mm separation from each runner-up. These search
  limits are independent of `tolerance_mm`. A paired part can still fail the comparison.
  Never infer identity from a label, adjust the origin or overwrite a component.
- Read `components[].correspondence` for original reference and candidate IDs, status
  and the paired score in mm. Use both IDs for traceability. `id` is a display key.
  `missing` or `extra` means no eligible local counterpart. `ambiguous`, `conflict`
  and `crowded` require inspection. The last three describe unresolved endpoints, so both
  sides can contribute rows. Large moves can appear as a removal plus an addition.
- The separate `match` field proposes a library analogue. Spatial mode returns a single
  exact prototype when available, otherwise same-kind dimensions within tolerance.
  A dense dimensional search neighbourhood returns `crowded`. Library matches neither
  decide correspondence nor authorize reuse. The comparison uses the declared target frame. Identical
  coordinates, face order and materials allow skipping redundant projections on triangles
  or an axis-aligned plane without HTML.

#### Propose a common frame and assemble split parts

The following optional request fields apply to spatial mode. They can be used separately
or together. Omission preserves the existing shared-frame and one-mesh behaviour.

```json
{
  "frame": "site",
  "matching": "spatial",
  "alignment": "auto",
  "assemblies": true,
  "tolerance_mm": 10,
  "reference": {"file": {"path": "inputs/design.rvt", "sha256": "<hash>"}, "selection": "auto"},
  "candidate": {"file": {"path": "inputs/render.fbx", "sha256": "<hash>"}}
}
```

- `alignment` defaults to `none`. With `auto`, frame names the target metre frame.
  The pilot estimates one translation and a rotation around Z. Units and vertical direction
  must already agree. There is no CRS conversion, scale fitting, reflection or deformation.
  Registration uses minimum-area horizontal rectangles and heights. Physical landmarks
  require compatible types and unique dimensions in both directions within 2 mm. The
  pilot tests pairs from up to 32 seeds against all eligible landmarks. At least three
  non-collinear XY landmarks and two-thirds support are required. A 250 mm minimum
  baseline and a minimum second singular value of 250 mm exclude poorly constrained fits.
  Ambiguous, unstable or unsupported frames stop with exit 2.
- Inspect `alignment.candidate_to_reference` (4×4 matrix applied to column vectors),
  `landmarks`, raw centre offsets and residuals in the report. The fit limit is 2 mm,
  independent of `tolerance_mm`. All parts use one transform, including excluded landmarks
  and opening bases. Any nonidentity proposal keeps exit 1 even when geometry agrees.
  Confirm it against independent survey controls. Geometry alone cannot distinguish a
  changed coordinate frame from displacement of the entire building.
- `assemblies` defaults to false. Enable it to compare a single reference with two to
  64 candidate meshes whose vertices fit its extent (padding capped at 10 mm). An opening
  takes priority over the containing wall. Competing owners, partial extents and complete
  existing copies are left separate. Dense or contested searches fall back to ordinary
  matching with an explicit review. `correspondence.candidate_ids` preserves original member
  names. The synthetic assembly ID is local to the report.
- `same-faces` checks a one-to-one match of oriented faces with material labels. Coordinates
  for this proof allow at most 0.01 mm of export noise per axis, also bounded by the
  requested tolerance apart from floating point slack. `planar-diagonal` accepts a change
  of one triangulation diagonal on a convex planar patch with the same directed perimeter
  and material. Measurements always use the actual vertices. An unproved surface,
  conflicting type or aperture-only comparison needs operator review. Distinct component
  shapes can share an envelope. Inspect internal faces, textures and UVs separately.
- After alignment a previously validated convex quad may appear folded when projected
  nearly edge-on. Only such candidate projections with a width bound up to 0.01 mm use
  two triangles for that view. `triangulated_views` gives the affected face indices.
  The mesh and original face checks remain unchanged.

In spatial JSON comparisons repeated rectilinear pairs reuse projected metrics in memory.
The cache retains up to 256 pairs of at most 128 faces per side. Keys include both sets
of vertices under the same integral translation and preserve displacement, order and
winding. No tolerance-based rounding is used. Each component retains its own type,
placement, material and surface checks. HTML always rebuilds the actual view overlays.
No cached decision or measurement is transferred to another request.

#### Compare facade systems at different levels of detail

For spatial matching with `assemblies: true`, optionally set `facade_depth_mm` to a
positive distance up to 250 mm on **each** side of a flat vertical wall, panel,
window or facade. Zero disables this search. This is a search distance, independent
of the survey tolerance. AGR projects the members onto the host elevation, including
oblique facades. It requires unique ownership and matching outer width and height.
The existing 2–64 member limit and crowded-search fallback still apply.

A `facade-elevation` group is a review proposal. Inspect its original member IDs,
types, maximum plane offset, missing and extra area. Covered area counts glass
behind rails only once. Overlap is the sum of member silhouettes minus their union
and can include intentional layering. Even full coverage cannot prove internal
construction, depth, materials or UVs. Ambiguous parts remain separate.

#### Compare revisions and protect a working scene

Add a third source to the same pinned request. Supply three snapshots in one
metre frame, with stable original IDs and vertex order. The two source revisions
also accept the standard CAD, BIM and FBX descriptors above. Use a separate
spatial study first if names or coordinates changed. Revision mode rejects
ID remapping, automatic alignment, library matching and the spatial assemblies flag.

```json
{
  "frame": "local",
  "tolerance_mm": 10,
  "facade_depth_mm": 120,
  "reference": {"file": {"path": "inputs/base.json", "sha256": "<previous design>"}},
  "candidate": {"file": {"path": "inputs/new.json", "sha256": "<new design>"}},
  "working": {"file": {"path": "inputs/working.json", "sha256": "<working snapshot>"}}
}
```

Run `agr twin-review inputs/request.json --sha256 HASH` and retain its stdout as
a JSON report. Use `--out` for a separate HTML decision table. Both CLI and MCP
review only. Exit 1 includes proposed changes as well as unresolved items.
Inspect `components`, `counts`, `unresolved` and the source hashes. A component's
`source_changes` and `local_changes` compare it with the previous design.
Only geometry, face order, kind, host data and material labels are compared.
Unchanged source components retain all local work, including local deletions.

- A rigid translation larger than tolerance can produce `translate` when current
  geometry is exactly the old geometry and only local material labels differ or
  nothing changed locally. Smaller translations remain visible in the report.
  Without a stationary source component, inspect the frame before proceeding.
- Local vertex edits, additions, removals, unsupported deformation, source material changes,
  locked parts and uncertain kinds require review. No automatic deletion, rebuild,
  retopology or source material transfer occurs. A hand-edited part already at
  the new coordinates is left alone.
- Setting `facade_depth_mm` also searches the original design against the working
  snapshot. Potential host/member contacts are protected, even if no full group
  is proven. This search only sees tagged parts contained in the search envelope.
  Lock any other dependent details explicitly. Review decisions concern incoming
  edits only. They do not certify a scene or advance a gate.

**Optional dimensional changes and dependencies.** Add these fields alongside
`working` for a level, facade panel and window with stable IDs. Omit `parametric`
to keep the translation-only policy.

```json
{
  "parametric": {
    "level": {"axes": ["z"], "uv": "preserve"},
    "wall": {"axes": ["x", "z"], "uv": "preserve"},
    "window": {"axes": ["x"], "uv": "preserve"}
  },
  "dependencies": {"wall": ["level"], "window": ["wall"]}
}
```

- The new design supplies the vertex positions. `axes` authorises changes along
  the named world axes in that component only. The old and working geometry must
  agree exactly. Each old coordinate must map to one new coordinate, in strictly
  increasing order. Uniform stretches along each axis may be combined. Segmented
  stretches require rectangular, axis-aligned quads throughout the mesh. E.g. a
  1 m window with stations 0, 0.125, 0.875, 1 m can grow to 1.5 m with stations
  0, 0.125, 1.375, 1.5 m. Both frame strips retain their original width.
  Mirrors, shear, topology changes and arbitrary replacements remain for review.
- `uv: "preserve"` keeps loop coordinates and the working material assignments.
  This applies to existing atlas and baked UV layouts. The operation neither
  repacks nor rebakes. `edge_density_ratio` gives the minimum and maximum old
  edge length divided by new length. At fixed UV length a ratio of 0.6 implies
  40% lower linear texel density along that edge. Review stretched textures and
  any baked lighting separately. External image contents, nested node groups,
  procedural mapping and rendered appearance are outside this check.
- Each dependent lists its prerequisites. The graph merges request edges with
  `depends_on` lists from the working snapshot. In Blender set `agr_depends_on`
  to a JSON string such as `["level"]`. Snapshotting also records dependencies
  between managed objects found through Blender's data users, including Boolean
  operands. Untagged dependencies can still lock an object. Model conceptual
  relationships explicitly. Geometric proximity alone does not establish them.
- Inspect `graph.edges` (prerequisite first), `impacted`, `local_risks`, `held`,
  `cycle_blocked` and `order`. Incoming changes propagate to descendants. If a
  descendant lacks a coordinated change, a prerequisite was moved locally or a
  cycle prevents ordering, the affected chain stays on hold. Independent changes
  remain eligible. No movement is inferred from a dependency alone. Without a
  graph, the normal per-component rules apply.

**Operator-only Blender pilot** (tested with 4.4.3). Use a trusted, local, single
metre scene. Set custom properties `agr_id` and `agr_kind` on managed meshes.
Use `agr_lock` for manual protection. Untagged objects are outside the comparison.
Keep original masters and dependencies. Use isolated copies and absolute paths.
Call the repository runner from an AGR Python environment, first to snapshot,
then separately after reviewing the report and its SHA-256.

```python
from pathlib import Path
from dt_ai.core.blender_runner import run_blender

tool = Path("tools/blender/twin_revision.py").resolve()
# src, snapshot, report, dest and blender are absolute paths.
run_blender(tool, [src, snapshot], executable=blender, outputs=[snapshot])
# Run twin-review with this snapshot and review every proposed translation and resize.
run_blender(tool, [src, dest, "--report", report, "--sha256", reviewed_sha256],
            executable=blender, outputs=[dest])
```

The second call applies **all** eligible translations and resizes to a fresh sibling
`.blend`, leaving conflicts in place. Use only a trusted, unmodified report.
The digest pins reviewed bytes and does not establish authorship. Blender
checks the source file and snapshot, rejects stale plans and reopens the draft
before publishing. It checks object transforms and moved world vertices within
0.001 mm. Translation changes object location. Resize edits vertex coordinates
after detaching a shared mesh from other instances. Custom split normals and
scale locks stop the resize batch. Reopening checks face orientation, UV layers,
seams, slots, direct texture links and packed image bytes on edited objects.
A failed check prevents publication of the entire copy. Float rounding may
produce a conflict on a later revision. Re-snapshot the reviewed baseline. Parents, children, modifiers, animation, constraints, shape
keys and detected object dependencies lock affected parts. External libraries
are unsupported. Review indirect rendering effects, connections and collisions
separately. See `tests/test_twin_revision_blender.py` for a complete smoke test
with shared mesh data, UVs, custom properties and a Boolean cutter. The
`tests/test_twin_parametric_blender.py` example includes an embedded texture,
two UV layers, a segmented window, a held dependency chain and a precision refusal.

#### Preserve a measured VPM repeat on resize

Use `"uv": "auto"` in a component's parametric rule only for an isolated
rectangular panel, wall, floor or facade with a dedicated repeatable diffuse
tile. On the Blender object set the integer `agr_repeat_udim` to the tile number
before snapshotting. This declares that extending the UV footprint in this
tile is appropriate. Never declare a shared unique atlas or a baked image
as a dedicated repeat. For existing artwork leave `"uv": "preserve"`.

The pilot requires one quad, one material slot, one UV layer and a direct
image-to-Principled Base Color connection. The working snapshot records
`repeat_udim` with `layer`, `size`, `tile` and four ordered `uv` pairs.
AGR reads the VPM diffuse density, map sizes and padding from the locked
profile. It keeps the first UV corner and scales both edge vectors by the
corresponding measured length changes. The result must stay inside the
same tile with a conservative border equal to the profile's inter-island
padding. A mirror, unsupported binding, missing source, out-of-band density
or insufficient space results in review or refusal. No fallback stretches
the image or allocates a new UDIM.

Inspect `texture.before_px_m`, `after_px_m`, `target_uv` and
`preserved_uv_ratio` (the estimate if UVs were left untouched). Blender
rechecks the edited layer and edge densities after reopening the copy.
Inspect external images, tile ownership, seams across components, shader
effects, ERM and Normal separately. This is a geometry and diffuse mapping
pilot. It cannot certify a VPM package.

#### Prepare adaptive NPM facade textures

Run `agr facade-texture building.json mesh.json recipe.json NEW_FOLDER --cache-dir CACHE`
on an admitted NPM facade. Use a separate trusted cache and a fresh target.
Existing explicit `atlas` and `bake` recipes remain available. Example for one
measured wall with a VPM window projection, using the actual panel and opening IDs:

```json
{
  "method": "auto", "size": 512, "px_per_m": 64, "trim": "edge",
  "panels": {"south": {"wall": "brick", "windows": {"window-1": "pane"}}},
  "regions": {
    "brick": {"image": "finish.png", "repeat_m": [0.5, 0.25]},
    "edge": {"library_id": 57}
  },
  "bake": {"building": "vpm/building.json", "views": "views/views.json"}
}
```

The panel mapping is explicit. For repeatable finishes AGR derives region
dimensions from the measured metres and `px_per_m`. It reserves an extra
partial pixel when necessary and maps only the measured span. The actual
finish period in metres is the constraint for NPM buildings. Ground relief
density bands do not apply. A library solid retains its approved swatch.
A named image needs matching `size_m` and a `glass` mask for a window.
An unassigned region uses the matching VPM capture supplied under `bake`.
Captures keep their camera resolution. Missing evidence, conflicting
assignments and insufficient space stop preparation.

To keep unchanged placements add `"previous_layout": {"path": "old/layout.json",
"sha256": "<digest>"}`. AGR reserves same-name, same-size rectangles before
placing changed regions. The square size must match. Supply a new plan
if the reserved layout cannot accommodate a change. Inspect `adaptive` in
`layout.json` for strategies, retained placements and measured densities.
Placement retention alone does not establish texture equivalence.

With caching, inspect `atlas-region` and `texture` stages in `build-profile.json`.
The first reuses individual RGB regions, including validated wall and
window crops. A wall-only edit need not invalidate a window bake. The
second reuses encoded PNGs based on complete channel pixels. Source
validation, mask preparation, atlas assembly and UV mapping still run.
This is not a partial rewrite of an existing PNG or a replacement for
the upstream VPM capture. Use `--blender PATH` for export and isolated
FBX readback. Review the result before any delivery.

#### Reproduce the spatial benchmark

Run from the checkout with the project dependencies. Each invocation measures a fresh
process. The benchmark checks the expected correspondence for every renamed part.
Peak RSS includes both constructed inputs. The elapsed time covers pairing alone for
`pair` and `crowded`, or geometric comparison including pairing for the other workloads.
It excludes file conversion, fixture construction, serialization and HTML rendering.

```sh
uv run python tools/qa/twin_bench.py pair 100000
uv run python tools/qa/twin_bench.py repeated 10000
uv run python tools/qa/twin_bench.py unique 5000
uv run python tools/qa/twin_bench.py noise 1000
uv run python tools/qa/twin_bench.py crowded 10000
```

### Stage study

Use `agr stage-study inputs/request.json --sha256 HASH` with this envelope.

```json
{"scenario":"maf-npm-to-vpm","stage":"maf-segments","data":{
  "radius_mm":100,"deviation_mm":1,"current":8,"triangles_per_segment":2,"copies":3
}}
```

Exit 0 returns evidence, including any findings. Exit 2 refuses the request. These stages stay
blocked for the corresponding human decision. Use the current route prerequisites, including
explicit activation for SINTEZ. The following fields go inside `data`.

| Scenario and stage | Evidence |
| --- | --- |
| Both Ground routes, `quads` | `mesh` pin to Ground arrays with per-triangle level, material and UVs, plus `cell_m`. Returns candidate pairs by original face index. No surface budget saving. |
| `ground-npm`, `optimise` | `current`, `limit` and two or three named `options`. Each count record has `ground`, `flora`, `maf`. D167 reserves the split decision. |
| `ground-vpm`, `zero` | `plan` pin with `citation`, `datum` equal to `project-zero`, `units` equal to `m`, `absolute_m` and a `boundary_xy` polygon. Supply `fbx_zero_m`, `tolerance_mm` and `points` rows of X, Y, exported Z, absolute relief Z. Only these controls are measured. |
| MAF, `maf-segments` | Example above. Full circle sagitta bound and triangle delta before editing. |
| MAF, `maf-texture-class` | `diffuse` PNG pin. Only uniform RGB8 gives a conditional stub candidate. Retain alpha. |
| MAF, `maf-atlas-strategy` | Even `padding_px` and `regions` with `id`, `group`, `maf`, `width_px`, `height_px`, `width_m`, `height_m`, boolean `seam` and `repeat`. Compares rectangular fits after scaling. Verify actual UV derivatives and tile allocation. |
| MAF, `maf-stubs` | `tile` and a `record` pin with matching tile, citation, explicit integer emissive, roughness and metallic levels and `flat_normal` true. Returns RGB and PNG hashes only. |
| MAF, `maf-sheet` | Triangle counts `before`, `after`, `views` mapping camera names to pairs of PNG pins, measured `min_px_m`, `max_px_m` and raw `checker` pin. Camera alignment and measurements are operator inputs. |
| SINTEZ, `sintez-recipe` | Raw `checker` pin, `side` (hp or lp), `req` and a complete active finding line in `message`. Unrecognised cases go to the owner. |
| SINTEZ, `sintez-sheet` | `side`, raw checker report pins `before`, `after` and triangular Blender captures `before_readback`, `after_readback`. Inspect missing rules. Zero drift covers supplied indexed surfaces only. Verify ZIP membership and texture bytes separately. |

## Resume a confirmed OKS import

After Step 0, keep the original FBX digest separate from the corrected scene digest. Use the
[operator readback and modelling recipe](../procedure/oks-modelling-plan.md) for the accepted split.
Keep the proposal and a local reply out of project approval. Once the project confirmation exists,
recheck it without creating another sheet. Use a new report path and the original census. For example,
for NPM the input format is

```json
{
  "schema": "agr-dry-pass-fixture/1",
  "scenario": "oks-npm",
  "calls": {
    "inspect": {"manifest": "{workspace}/split/census.json", "source_sha256": "{sha256:inputs/source.fbx}"},
    "gate1_check": {
      "job": "JOB-ID", "scenario": "oks-npm", "stage": "body",
      "parts_sha256": "<confirmed parts.json SHA-256>", "sheet_sha256": "<shown stage-3 PNG SHA-256>"
    }
  }
}
```

Use the exact job ID under this checkout's jobs directory and the approved lowercase digests. For
VPM select oks-vpm in both places. No answers or writer arguments are accepted in this mode.

```bash
uv run python -m dt_ai.intake.dry_pass resume.json --workspace "$INTAKE_ROOT" --out "$NEW_REPORT" --resume-gate1
```

Only inspect and gate1-check receive arguments. A successful checkpoint has `resume.verified=true`
and stops at the first missing body input (overall exit 1). It does not certify earlier intake stages
or run a model writer. A refusal stops at inspect. Keep the full report to distinguish those outcomes.
Operator stages require their own evidence outside the dry pass. A fixture answer cannot satisfy them.
For the checker the JSON result is exactly the path of its output parameter. The NPM catalog describes
the handoff commands only. The [production trail](../../routes/npm-oks.md) retains the detailed gates.

## Maintenance

Update the registered stage contract and [explicit bindings](stage-command-bindings.json) as appropriate.
For planned routes reuse the skeleton, its decision nodes and the [handoff bindings](stage-plan-bindings.json).
When promoting a route to a full contract, remove its planning entry in the same change.
Do not duplicate the gap checklist or infer undocumented stages. Give new commands a synthetic CLI test
and recheck issue state before publication. Generate to stdout and compare with the checked-in file:

```bash
uv run python tools/state/stage_command_catalog.py --check
uv run python tools/state/stage_command_catalog.py > tmp/stage-command-catalog.json
```

Replace the checked-in artifact only after successful generation. `--check` reads, but never writes, any
file. The `test_stage_command_catalog_2383.py` tests read the *checked-in* artifact, run real `agr --help`
and invoke each declared command with synthetic data. Set `AGR_TEST_BLENDER` and `TWINQA_BLENDER` to the
approved test Blender executable for native fixtures, and `AGR_CHECK_LIVE_GAPS=1` with authenticated `gh`
for the fresh issue audit. The routine offline run never queries GitHub; it cannot verify live issue state.
