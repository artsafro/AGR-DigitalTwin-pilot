# NPM / OKS — accepted route template (#1296, #1317)

**Accepted route shape [D271]; not approval of any particular model or delivery.**
Only cell `oks-npm`; `oks-npm-lite` is FROZEN until Artem defines it [D405], VPM is
[oks-vpm](../docs/scenarios/oks-vpm.md), Ground -> MAF -> Flora is [routes/site.md](site.md). The router
[scenarios.json](../docs/scenarios/scenarios.json) points this ready cell here.
Call `agr --help` before writing a script. Milestone 1 is five thin dispatch aliases
and six fail-closed pointer stubs (11 named commands, correcting #1317's counting typo).
The stage table retains proposed future job/config flags, not executable syntax;
use the exact executable forms below. Existing tools retain their validation and job assumptions.

## Entry: narrow context, explicit contract

Passport first: `jobs/<ID>/passport.json` (K1, `schemas/ProjectPassport.schema.json`) for every task [D397],
then intake (`docs/agents/task-intake.md`), the cell block
(`uv run python tools/architecture/skeleton_guard.py --show oks-npm`) and the task's `jobs/<ID>/` files.
Each step below names its rule; read an area sheet at its step, not before: BODY sheet
`docs/domain/areas/body.md` at step 3, derivation `docs/domain/areas/derivation.md` at step 5, windows and
UV/atlas at those steps; gates in `docs/procedure/TASK_TO_MODEL.md`.
Step 0 (Revit FBX layer split proposed by the agent, corrected and accepted by Artem in Max) lands with PR #1872.
Do **not** preload Ground/MAF/Flora/UCX rules, all job histories, all tool schemas or
`docs/agr/` recursively. Read a cross-area interface only when the task actually needs it.
The required project state read is an index, not permission to load every linked area.

At intake: resolve source authority, dimensions, materials, protected geometry/UV/IDs,
placement/district/address, deliverable and pilot once. Missing facts/conflicts stop the
dependent step; no generic shell thickness, joint module or georeference is guessed.
`jobs/<ID>/job.yaml` holds gates; `passport.json` is mandatory on every route [D397] (supersedes [D247]).
The proposed CLI should consume that contract, not replace or silently amend it.

## Level and recipes

Use the accepted requirements of [#1280](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/1280)
and the merged [#1273 table](../docs/research/agent-step-waste-1273.md#4-draft-check-levels):
`standard` for a new job node; `fast` only for an accepted-model colour/minor change
with one machine readback; `full` for shared code/export changes or `passed=true` delivery.
Artem can override; raise the level when scope grows, never silently lower it.
This research PR follows its card's full-suite requirement, regardless of a future job level.

Recipes: accepted node recipes R1-R7 live in [NODE_RECIPES](../docs/procedure/NODE_RECIPES.md)
(R4 windows, R6 facade; #1281 done). The stage-1 body itself is not a recipe: it is the lattice [D373].

## Route by stage: proposal versus today's tool

| Step / gate | Proposed interface | Reuse today / boundary | Evidence required |
|---|---|---|---|
| 0. Scene prepare [D390] | `agr scene prepare SRC.fbx --out NEW_DIR` | агент предлагает раскладку -> Артём правит в Max и принимает -> агент работает по принятым слоям; later stages read only their accepted layer; Revit FBX only (#1867) | `census.md`, `sheet.png`, `split_PROPOSED.fbx`, 00_РЕШИТЬ_ЧЕЛОВЕКУ listed; Artem's accepted split file |
| 1. Sources / inputs | `agr inspect --manifest JOB.json`; source inventory remains separate | Source inventory; `tools/research/pdf_corpus/pdf_corpus_inventory.py` if applicable; job source census, not automatic interpretation | Original/copy hashes, units, revision, dimensions, source authority; no writes to originals |
| 2. Parts / user Gate 1 | Same inspect report into confirmed PartsList, no invented auto-approval | `dt_ai.core.models.PartsList`, job contract and checklist | User confirmation of exact parts hash before construction. Gate 1 also carries the **proposed material-ID scheme** of this project (table: ID, material/finish, window type; reveals as their own ID by default) for Artem's OK: no fixed ID template, the split differs per project with its window types and materials [D452]. Ask every finish and budget question in **one batch** at Gate 1, not one by one (PR #2223) |
| 3. BODY / operations | Stage 1 body: `agr body PLAN NEW_OUT` - lattice only [D373], every profile [D392]; never repair a mesh, fix the plan and rebuild. Accepted NPM body precedent: Sokolniki v006 [D409] (PR #1833) | Core `tools/methods/body/body_lattice.py`, plan `schemas/BodyPlan.schema.json`; stages 2-4 (windows, capsules, roof) AGR Tools 1.1.x [D393]; then `tools/qa/mesh_quality_observe.py stage` (observe) | Separate body/openings/decor per the OKS modelling split [D336] ([list](../docs/agents/SKELETONS-stages.md#oks-modelling-split-d336)), dimensions and source overlays; `uv run dt qa xview` on the written body |
| 3c. Closure gate (after the 3i insets, before 5) | `uv run python tools/qa/oks_trail_gates.py closure FACES.json [--openings O.json] --out NEW.json` (faces JSON: `blender -b --factory-startup --python tools/qa/oks_trail_gates.py -- faces IN.fbx OUT.json`) | Close every BODY opening with a window / door / curtain plane at reveal depth before NPM derivation. Probe detected facade apertures on interior scanlines (at most 50 mm pitch in each band and span), and explicitly listed openings at their centres. A ray with no face within 1 m reports a gap. Split T-junction edges before cancelling seams. Open chains and unresolved non-planar or sloped apertures fail as unclassified. This is a facade-shell check: refuse closed components, non-manifold welded edges, and open components whose Euler characteristic is still below 2 after virtually capping all residual loops (including horizontal rims). The latter can have a tunnel even with a missing cap. An unsupported component is not a measured sightline (#2240). The grid is not a proof below its sampling resolution; inspect sub-resolution details in the source overlay (#2229). | Closure report with 0 through-holes, 0 unclassified chains/loops and 0 unsupported components on the 3i output; a fail goes back to 3i, never on to 5 |
| 3d. Level contour (BODY, before 5) | `uv run python tools/qa/level_contour.py SOURCE.npy BODY.npy --out NEW.json` | Use the authority selected at Gate 1 (Revit FBX or accepted etalon) in the same registered metre frame as the BODY readback. Compare every reported setback/roof/typical level, not the mean silhouette. Keep this separate from 3c. | Record per-level IoU, sampled boundary Hausdorff, missing/extra outer loops and roof-zone height deviations, with source/model hashes. Typical-only results never certify roofs [D462]. See [BODY-Q/R](../docs/domain/areas/body.md#level-contour-2264) for input and scope. |
| 4. Facade detail | `agr brick-seams --config CONFIG --out NEW.json` only if approved source calls for brick seams | [Shared stdlib calculation](../docs/procedure/brick-seams.md): explicit source support pages or chart/fold candidate; no bitmap bake, native mutation or NPM conversion; never infer cassette cuts | Source module/phase/width, opening intersections, silhouette and unchanged protected IDs; fresh native readback remains separate |
| 5. NPM derivation / budgets | `agr vpm-to-npm [--blender BLENDER] ATLAS_ARGS --then-npm NPM_ARGS`; `unwrap-atlas` remains a pointer | `tools/derive/{export_npm,npm_atlas}.py`, `tools/materials/npm_atlas_udim.py`; KPP1 scripts are precedents, not portable executables | Master by task [D292]: VPM+NPM derives NPM from one VPM / mid-poly master; NPM-only builds NPM directly, no mid-poly master. Atlas path A (UDIM) or B (material IDs); profile-specific alpha/atlas, glass separated, NPM no UCX; limits from area sheets, not arbitrary raster density. Material IDs follow the scheme accepted at Gate 1: `uv run python tools/qa/oks_trail_gates.py id-scheme SCHEME.json FACES.json --map MAP.json --openings-count N [--atlas npm_atlas.json] --out NEW.json` fails when an accepted ID is missing or merged into another and compares the reveal area per opening with the opening count [D452]. The NPM is delivered in site coordinates, not centred [D453] |
| 6. Delivery / export_readback | `delivery-export` remains a pointer; right after each export `agr build-manifest record EXPORTED... --master MASTER --out NEW.json` (`dt derive npm` and the KPP1 `export_vpm.py` write it automatically into `<export root>/derivation/` and refuse an atlas not bound to the master: `atlas_unbound` / `atlas_master_mismatch` / `atlas_udim_mismatch`, #1505); package `agr package-npm PACKAGE_DIR` (one ZIP owner `adapters/max/agr_tools/package_core.py`, #1377; job-local packagers are historical); then `agr build-manifest build PACKAGE.zip --master MASTER --derivation REC.json|STORE_DIR... --transform-name NAME [--transform-file BRIDGE]` (FBX export owner readback + `<stem>.build.json`, #1423; a package with Ground members takes `--master oks=BLEND --master ground=SOURCE`, the Ground producer `tools/blender/ground_json_to_fbx.py` writes `<fbx>.derivation.json` with its mesh JSON as master, [D328]); `agr validate EXPORT --profile npm --scene --master MASTER --json` | Existing export/readback and `tools/qa/validate_package.py`; `uv run dt qa xview FILE --out NEW.json` after geometry writes and on export. **FBX export owner** (geometry, UV, materials, names, transforms; #1423): the exporter that wrote the FBX records its master revision; the readback that proves it is `build_manifest.readback_summary` over `tools/blender/fbx_readback.py` on the FBX members of the ZIP itself (dimensions, part positions, materials, UV, UCX-to-visual binding) | Fresh-process exported-file topology, UV, materials, transforms; hashes; defects with values/limits, not scene-only QA. V001 "build manifest" refuses two master revisions, a master changed since the build, hashes that differ, a required check not run/finished (skipped = not ready); no manifest = not_run; no `--master` = not_run `manifest_master_unchecked` (Max `qa.package` passes no master, so its V001 stays not_run, never pass). Completeness: `uv run python tools/qa/oks_trail_gates.py zip PACKAGE.zip --atlas npm_atlas.json --out NEW.json` fails a ZIP whose FBX references maps the ZIP does not contain (member or embedded), an FBX-only ZIP without maps, and a ZIP whose maps are not the passed stage-5 atlas (#2229) |
| 7. Report / visual | `agr open-review STAGE_OUTPUT --open-approved` (copy in `C:/x/review-<job>/`, new Max 2026 process; Blender if Max busy [D255], #1740) | `tools/open_review_scene.py`; reads the Max live lock only, never the bridge; never interrupt Artem's render | Open scene + absolute path when Artem online; otherwise one side-by-side per item + overview at standard; no gratuitous renders |
| 8. Checker / delivery decision | Existing installed SINTEZ route; `agr validate` does not add a `--checker` mode | Existing SINTEZ runner/installed checker; final AGR Tools-in-Max only when that required route is available | Final complete checker after human visual approval on the same export hashes; manual gates stay explicit |

For the OKS trail, prepare the [Step 3 modelling-plan sheet](../docs/procedure/oks-modelling-plan.md)
from the human-accepted Step 0 split and obtain picture acceptance before modelling.
Before repeating the pilot detail, follow the [first-detail gate](../docs/procedure/production-preflight.md#first-detail).
After an interruption, use [verified stage resume](../docs/procedure/production-preflight.md#verified-stage-resume)
before restarting the next stage [D460]. Neither changes existing STOP points or acceptance gates.

### Step 6: closure on the delivered FBX [D457]

After packaging, run this for **each** OKS FBX in the final ZIP (not Ground, not the master or an
adjacent standalone FBX). Use the same listed-opening schedule as step 3c if it was supplied.

```sh
uv run python tools/qa/oks_trail_gates.py delivery-facts PACKAGE.zip --member EXACT_OKS.fbx \
  --atlas npm_atlas.json --scheme ACCEPTED.json --map MAP.json --openings-count N --out NEW.json
```

Use the Gate-1 scheme and the step-5 mapping and opening count; add `--openings O.json` when using
the listed schedule. The report records the ZIP SHA-256, exact member and FBX SHA-256. The tool
imports a private copy with headless Blender (`--blender EXE` to select it), reuses step 3c's closure
algorithm and limits, and runs the existing exported xView check for that member. Missing or
unmeasurable facts are `unknown`, not `yes`. Exit 0 means all listed machine checks are positive;
exit 1 writes negative/incomplete facts; exit 2 is an invalid invocation with no new report.
Use this xView result for the step-6 export check on that digest; keep the checks after geometry writes.

Require `facts.openings_closed.answer = yes` on the current delivery bytes before step 7; if not,
stop and repair the model/route or recover the missing evidence. A positive sampled result does not
clear sub-resolution or design-intent checks. Start review with the per-member facts and their
scope, then the narrative. For atlas data, presence includes embedded map names; it is not a
certificate of embedded-map byte parity. Keep all mandatory package, provenance, source/visual,
manual and checker gates. A facts report is not human acceptance or a replacement for those gates.

### STOP points: exact ids and file names (#2229)

A STOP is a product choice only Artem makes. Write each question as `STOP-NN-<slug>.md` (NN = run order) with the
exact slug below, or record the protocol id in `run.json` (`stages.<stage>.stops_asked`); a topic slug outside this
table is not recognised. Finish and budget questions go together at Gate 1 (PR #2223).

| STOP id | Stage | File name | Question |
|---|---|---|---|
| `S0-split` | 0 | `STOP-NN-layer-split.md` | Step 0 layer split accepted in Max [D390] |
| `S1-authority` | 1 | `STOP-NN-source-authority.md` | Source variant, units, address and district |
| `S2-parts` | 2 | `STOP-NN-parts-list.md` | Parts list hash, proposed ID scheme, finish and budget batch (Gate 1) [D452] |
| `S3-lines` | 3 | `STOP-NN-lines-sheet.md` | Volume / lines sheet before the body [D375] |
| `S3-cuts` | 3 | `STOP-NN-local-cuts.md` | Local door / sill cuts and seam rules [D375] [D378] |
| `S3-openings` | 3 | `STOP-NN-openings.md` | Openings where Revit has glass but the lattice is blind [D408] |
| `S3i-plan` | 3i | `STOP-NN-modelling-plan.md` | Modelling plan picture (geometry / inset / texture / not shown) [D336] |
| `S3i-wells` | 3i | `STOP-NN-roof-wells.md` | Roof wells inside parapets [D410] |
| `S5-zoning` | 5 | `STOP-NN-finish-zoning.md` | Finish zoning and atlas layout on the accepted ID scheme [D412] [D413] |
| `S5-windows` | 5 | `STOP-NN-windows.md` | Windows / doors / curtain walls as texture or geometry [D417] [D418] |
| `S6-contacts` | 6 | `STOP-NN-delivery-contacts.md` | Inset-to-body xView contacts at delivery [D419] |
| `S6-scope` | 6 | `STOP-NN-scope.md` | Ground / UCX / GeoJSON outside the package |
| `S7-acceptance` | 7 | `STOP-NN-acceptance.md` | Artem's visual verdict per stage |

### Unanswered STOP: build the whole building (#2245)

An unanswered (UNRESOLVED / PROVISIONAL) STOP means: record the question, then BUILD THE WHOLE BUILDING on your
own recommendation and mark it provisional. Omission is not a recommendation: never skip, sketch or stop at a
diagnostic band, never deliver part of the envelope. "Do not invent openings" covers openings absent from the
source; every opening, window, door and curtain wall the source shows is built (geometry or inset per D336).
Time budget: do not finish before the whole envelope (every facade and the roof), all source openings and the
finishes exist; a run that ends earlier is a failed run, not a done one (cold swarm #2241: 5/5 builders gave up
in 21-39 min with 8-2 773 tris against 47-135k in the keys). Stage 3 needs one closed outer ring per level band:
`uv run python tools/methods/body/outer_contour.py contours CONTOURS.json NEW.json` (or `sections SECTIONS.json
NEW.json --levels ...` from `blender -b --factory-startup --python tools/methods/body/source_sections_blender.py
-- SRC NEW.json Z...`, Blender 4.4) closes multi-wing and curved plans; include the facade panels / glazing in
the sectioned geometry, a band of loose walls is refused, never closed to its largest fragment.

### Branches by task [D292]

The [route map](../docs/architecture/npm-oks-route.svg) draws these as branches inside a stage
(source: `docs/architecture/npm-oks-route.events.yaml`). Pick one per task and state it in the job report.

- **Master (step 3/5).** VPM+NPM: build the VPM or a mid-poly master and derive NPM from it [D010].
  NPM-only: build NPM directly; no mid-poly master is made.
- **Atlas (step 5).** Path A: unwrap the master to UDIMs, then build the NPM atlas from the UDIMs
  (`tools/materials/npm_atlas_udim.py`; no `agr`/`dt` command, `unwrap-atlas` stays a pointer).
  Path B: directly by material ID, each ID = a finish from the specification/sources; texture from the
  library (`library/materials/`), an existing diffuse, or a newly generated diffuse that is added to the
  library, then laid onto the atlas (`dt derive atlas`, the atlas half of `agr vpm-to-npm`).
- **Packaging (step 6).** VPM: `agr package-vpm`. NPM: `agr package-npm` (#1361).
- **Roof and openings (steps 3–4).** Roof inside a parapet per [R6](../docs/procedure/node-r6-oks-body-facade.md)
  step 4; windows per [R4](../docs/procedure/node-r4-window-glazing.md) step 1 (library window with a
  small inset if one fits, else the window generator).

The agent chooses **Blender or Max per step**, from the available toolset and task context,
and states why in one line; neither DCC is the default for every step (#1297).
Use the **Max 2026 quad acceptance view** for quad inspection; confirm version, document,
units and ownership before opening a copy. This does not replace exported-file readback.
Unknown write outcome: reconcile IDs/counts/hashes first,
never retry a write blindly. CLI is the portable entry; an MCP wrapper can dispatch the
same contract later. [#1292](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/1292)
batches guarded DCC operations, not source interpretation or acceptance gates.

## Executable milestone 1 [D271]

Discovery (no geometry): `uv run agr --help`, `uv run agr vpm-to-npm --help`.
Arguments after each single-step alias are forwarded unchanged, including `--help`:

| Alias | Existing implementation |
|---|---|
| `agr inspect --manifest JOB.json` | `dt inspect --manifest JOB.json` |
| `agr package-vpm ARGS` | `dt derive package ARGS` |
| `agr package-npm ARGS` | `dt derive package-npm ARGS` (route step 6 package; ZIP owner `package_core._write_zip`, #1377) |
| `agr validate ARGS` | `python tools/qa/validate_package.py ARGS` (not development-bundle `dt validate`) |
| `agr ground site SPEC NEW_OUT` | `dt ground site SPEC NEW_OUT` (any site, D293 order, #1406) |
| `agr zero ARGS` / `agr ground zero ARGS` | `dt ground zero ARGS` (h_relief D279 + export Z check, #1406) |
| `agr ground ARGS` / `agr ground v015 ARGS` | `dt ground v015 ARGS` (frozen Vatutino record) |
| `agr vpm-to-npm [--blender BLENDER] ATLAS_ARGS --then-npm NPM_ARGS` | `dt derive atlas ATLAS_ARGS`, then `dt derive [--blender BLENDER] npm NPM_ARGS` only on exit 0, then the NPM UV readback `python -m twinqa.npm_uv <exported FBX> <ATLAS>/npm_atlas.json` (#1580: every face inside its atlas region, 8 px padding; a fail exits 1). The export refuses faces that cross UDIM tiles (`--allow-cross-tile` = legacy move, listed in `export_npm_meta.json`) |

For an authorized packet: `uv run agr vpm-to-npm --blender BLENDER SPEC NEW_ATLAS --master MASTER --then-npm MASTER SPEC NEW_ATLAS NEW_EXPORT PREFIX`.
For a procedural spec declaring `kpp_palette`, add `--kpp-spec KPP.json` to the atlas arguments.
The default route loads only shared Python owners. For frozen benchmark replay only, the atlas accepts
an explicit external `--recipe-dir` painter; checkout `jobs/` is not a recipe directory.
`--then-npm` is reserved as the argument-group separator (exactly once); `--blender`
must precede atlas arguments, or set `DT_BLENDER`. Paths are explicit; no inferred
config or job flags, rollback, or second implementation. The facade preserves the caller's cwd;
existing `dt derive` / `dt ground` launch their tools from the repository root. Prefer absolute paths.
If NPM fails after atlas success, the atlas remains; use fresh authorized output paths.
Units, placement, path safety, inputs and job dependencies remain the existing tool's
contract, not new guarantees from this facade. Missing/partial group syntax starts no tool.

`unwrap-atlas`, `delivery-export`, `open-in-max`, `contact-renders`
and `ucx` always exit nonzero with today's tool/document pointer, including with `--help`.
`brick-seams --help` describes the shared JSON calculation; its output is a candidate, not a native QA pass.
PDF discovery stays `dt index-pdf --help`; topology discovery stays `dt qa xview --help`.
No authorization is implied by these examples.

## Worked continuation: KPP1, not a new fabricated run

[STATE.md](../jobs/KPP1/STATE.md) records a VPM/master + NPM pipeline, historical
`make_npm_atlas.py` / `export_npm.py`, and current rerun blockers. A worker first loads
current `TASK.md`, `job.yaml` and exact rerun receipts; the historical v002 is not today's acceptance.
Keep approved R1 geometry, run the approved master through today's NPM atlas/export
path on a new copy, then fresh readback, xView and NPM validator diagnostics.
The `agr vpm-to-npm` alias reuses that chain; `unwrap-atlas` and `delivery-export`
remain pointers, not new automation. No district code/address/coordinates are invented
and deferred Ground is not marked complete.
Historical KPP1 2048 atlas / 4.096 m region / about 97 px/m are **job-specific** config,
not an NPM OKS density rule. KPP1's outstanding human/Max/checker items remain outstanding;
this documentation update performs no DCC call and produces no model.

## Definition of done

For a node: source-matched geometry/materials, exported-file readback and measured applicable
checks, a versioned artifact/path and Artem's visual verdict. For a complete delivery:
all eight TASK_TO_MODEL gates, every mandatory machine/manual check and final checker closed
on the same inputs/parts/exports; only then `passed=true`. Unsupported, missing, review,
not_run and partial results are not passes. Technical QA != user acceptance != publication.
Fail closed on missing inputs/material maps, NaN/inf, aliases among input/output/report/temp,
changed sources and stale receipts. These remain production-tool requirements;
milestone 1 delegates and does not claim those guards already exist in every wrapper.

## Accepted scope and remaining benchmark gate [D271]

The route shape is accepted as the template; VPM/Ground comes later. First `agr`
milestone is aliases over existing commands, not a rewrite. First benchmark is a
repeatable NPM-derivation microbenchmark; the $10 full VPM+NPM target is the second,
gated track. Neither benchmark is run by #1317. An immutable accepted master/source
packet still needs authorization; do not spend the $10 or choose material/joint values.
