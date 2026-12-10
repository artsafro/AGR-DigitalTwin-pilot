# OKS BODY — L1 requirement sheet

Area: exterior surface, roof, terraces, parapets and inset slabs. Profiles: NPM / VPM;
`npm_min` / `mid` are engine profiles, not interchangeable delivery certificates.
Out: window/door construction, decor, UV/atlas and texture production, UCX construction,
Ground, derivation and packaging. Their interfaces appear only where they constrain BODY.

How stage 1 is built: only the lattice, `agr body PLAN NEW_OUT` (`tools/methods/body/body_lattice.py`) [D373],
in every profile [D392]; a bad mesh is rebuilt from a fixed plan, never repaired. Older body methods cited below
(shell, kernel prisms, VARIANTS R14) are superseded for stage 1. Sokolniki NPM body v006
was accepted [D409] (PR #1833), satisfying the archive condition in [conflict 51](../conflicts.md).

Readiness: [roadmap §4 and §7.1](../../research/capability-roadmap.md#4-coverage-matrix-upstream-main-ea7ecce)
records BODY at **L3** through user-accepted cases, not official AGR acceptance. L0 means no
operational coverage; L1 is rule knowledge, L2 is self-checking, L3 is user acceptance on a real
object ([definitions](../../research/capability-roadmap.md#3-readiness-levels-and-the-definition-of-done)).
This sheet adds the missing L1 index; it does not complete the BODY skill or close L2 gaps.
B01/B02/B02t cover bounded etalons; K01 remains partial. See [cases](../../cases.md) and
[current state](../../PROJECT_STATE.md). No model is built or certified here.

This is an index, not a replacement rulebook: short profile cues below route to the authoritative
text in **Detail in**. Sources use physical PDF pages, counted from one, in the
[regulation](../../../standards/source/Rasporyajenies19012026trebovaniya(2).pdf).
Project decisions are indexed in [docs/decisions.md](../../decisions.md); the task's
`docs/domain/decisions.md` does not exist. `L2 coverage` names implemented checks, not merely
planned validator stages. `none` means the complete row has no automatic check today;
manual gates remain required. Partial coverage is explicitly qualified.

| Requirement | reg page | NPM | VPM | How it is checked | L2 coverage | Detail in |
|---|---|---|---|---|---|---|
| BODY-A — Architectural fidelity | reg p.4 §1.3; reg p.24 §1.3 | Approved source controls exterior | Same source and composition | Source overlays and signed V015; benchmark comparisons are not architectural sign-off | none | [Profile baseline](../npm-vpm.md#common-to-both), [manual gates](../validation.md) |
| BODY-B — Exterior scope | reg p.6 §1.3; reg p.28 §3.1; reg p.29 §3.12; [D028] | Exterior shell; visible-interior exception in BODY-L | Exterior with simplified enclosing walls/floors | Compare source inventory with output; exclude internal services and unrelated objects | none | [Geometry scope](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [Body](../../../GLOSSARY.md#body) |
| BODY-C — Usable roof belongs to OKS | reg p.7 §1.5, §3.2; reg p.28 §3.5 | Keep with owning OKS, not Ground | Keep with owning OKS | Review roof/terrace ownership and assembly before export | none | [Profile terms](../npm-vpm.md#terms), [geometry assembly](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| BODY-D — Physical scale | reg p.4 §2.1, §4; reg p.24 §2.1, §4 | 1 unit = 1 m; 1:1 | 1 unit = 1 m; 1:1 | V002 scene readback checks declared system units (UnitScaleFactor 100) and local and effective (inherited) import scale 1:1; compare source control dimensions manually | V002 (`src/twinqa/scene.py:scene_findings`, requires scene readback; source control dimensions stay manual) | [Units](../geometry.md#units-coordinates-pivots), [V002 status](../validation.md#implementation-status-inventory-static-audit) |
| BODY-E — Silhouette economy | reg p.7 §3.1; reg p.28 §3.3 | Silhouette first; atlas for minor detail | Silhouette first; allow UV-driven splits | Compare silhouette to etalon; minimality still needs manual review | `src/twinqa/geometry/checks.py:check_silhouettes` (partial: shape only), B01/B02 | [Geometry](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [benchmarks](../../../benchmark/README.md) |
| BODY-F — Regulatory triangle budget | reg p.7 §3.6; reg p.28 §3.9; [D010] | ≤ 150 000 per OKS FBX including usable roof | ≤ 1 000 000 per OKS FBX including usable roof, excluding UCX | Count triangles after export readback; C1 table/figure discrepancy already decided by the user [D010] | V003 (`src/twinqa/scene.py:scene_findings`, requires scene readback) | [Budgets](../npm-vpm.md#vpm-appendix-2), [C1](../conflicts.md#a-inside-the-regulation) |
| BODY-G — Shared project target (mid-poly master) | [D010]; reg p.7 §3.6 | Mid-poly master ≤ 150 000 triangles per OKS FBX (user 2026-10-15, [D010]); NPM derived from it keeps ≤ 150 000 (regulatory) | VPM derived from the same master stays ≤ 150 000 by project target; 1 000 000 is the regulatory hard limit | VPM above target but within hard limit is review, not fail; follow linked fallback | V003; `tests/qa/test_scene.py::test_vpm_oks_triangles_project_target_and_hard_limit_conflict_1` | [D010 / C1, decided by the user](../conflicts.md#a-inside-the-regulation) |
| BODY-H — Perimeter below terrain | reg p.28 §3.6 | No transferred VPM OKS mandate | OKS perimeter extended down ≥ 1 m | Inspect exported perimeter against Ground; no general automatic extension check | none | [Perimeter rule](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| BODY-I — Visible faces and normals | reg p.8 §3.8; reg p.29 §3.15 | Outward, complete visible exterior | Same | Orientation checker plus reachable-view inspection; geometry alone cannot certify all views | `src/twinqa/geometry/checks.py:check_orientation` (partial); `tests/qa/test_orientation.py` | [Visibility](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [QA](../validation.md#general-qa-procedure-project) |
| BODY-J — Topological defect ceiling | reg p.8 §3.7; reg p.29 §3.11 | ≤ 100 duplicates/self-intersections at 0.002 m; no isolated elements or zero edges | Same | Counted per mesh after FBX readback: duplicates + self-intersections inside one piece at 0.002 m against the profile limit (crossings between separate pieces are reported with counts, not failed [D443]), isolated vertices/edges/polygons and zero-length edges must be 0; definitions in the module docstring | V004 (`src/twinqa/scene.py:scene_findings` via `src/twinqa/geometry/topology.py:count_defects`, requires scene readback); `tests/qa/test_topology.py` | [Topology](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [V004 limits](../validation.md#implementation-status-inventory-static-audit) |
| BODY-K — Co-directional face clearance | reg p.8 §3.9; reg p.29 §3.13 | 5 mm–2 cm | 5 mm–2 cm | FBX readback: co-directional overlapping faces, distance distribution | V004 (`src/twinqa/scene.py:scene_findings`, "co-directional clearance": fail < 5 mm, review > 2 cm, no distance cutoff); `tests/qa/test_scene_clearance.py` | [Clearance rule](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [QA caveats](../validation.md#general-qa-procedure-project) |
| BODY-L — Interior visibility and wall thickness | reg p.8 §3.12; reg p.29 §3.12 | Simplified interior only where seen through translucent parts | Simplified walls/floors; wall thickness ≥ 10 cm | Inspect sightlines and sections; C23 shell-policy disagreement remains for the user, not resolved here | none | [Interior rule](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [C23](../conflicts.md#c-between-local-sources-project-decisionslessons) |
| BODY-M — Smoothing | reg p.8 §3.15; reg p.29 §3.14 | Project-controlled polygon smoothing | Same | Inspect normals/shading against real angles after readback | none | [Smoothing](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| BODY-N — Export triangulation | reg p.8 §3.11; reg p.29 §3.17 | Triangulated export | Triangulated export | Read back exported polygon degrees, not editable-master topology | V003 (`src/twinqa/scene.py:scene_findings`) | [Export geometry](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [export/import](../export-import.md) |
| BODY-O — Applied transforms | reg p.8 §3.14; reg p.29 §3.18 | Applied; placement follows NPM rules | Applied; placement follows VPM rules | Readback rotation/scale checks; georeferencing is a separate manual gate | V004 (`src/twinqa/scene.py:scene_findings`, transforms only) | [Units and placement](../geometry.md#units-coordinates-pivots), [profile placement](../npm-vpm.md) |
| BODY-P — Geometry assembly | reg p.7 §3.3, §3.5; reg p.28 §3.8 | Indivisible OKS units remain separate; no geometry hierarchy | No geometry hierarchy | Inspect object graph and object ownership; type checking alone is insufficient | none | [Assembly rules](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| BODY-Q — Walls follow level contours | [D023]; [D028] | Use full-storey exterior contour | Same contour basis | Compare storey sections, areas and silhouettes; source classification still needs review | `src/twinqa/geometry/checks.py:check_floor_areas`, `check_silhouettes` (partial); B01/B02 | [Wall](../patterns/wall-from-contour.md), [niche](../patterns/contour-niche.md), [pattern index](../patterns/INDEX.md) |
| BODY-R — Roof plane and parapet | [D024] | Roof datum and parapet read from source | Same datum; attachments carry detail | Extractor roof confirmation; compare levels and roof/parapet to etalon | `src/dt_ai/spec/mesh.py`; `src/twinqa/geometry/checks.py:check_levels`; B01/B02 (bounded coverage) | [Parapet](../patterns/parapet.md) |
| BODY-S — Floor steps and soffits | [D043] | Build actual ledges/soffits | Same | Per-storey area, silhouette and mesh checks; preserve exterior overhang undersides | `src/twinqa/geometry/checks.py:check_floor_areas`, `check_silhouettes`, `check_mesh`; B02 | [Floor step](../patterns/floor-step.md), [slab-soffit lesson](../geometry.md#job-level-rules-and-lessons-jobs-mostly-one-project-each) |
| BODY-T — Terrace and parapet | [D041]; [D042] | Spec-driven ledge, parapet and walkable part | Same | Compare walkable/cap area, silhouette and mesh to terrace etalon | `src/twinqa/geometry/checks.py:check_floor_areas`, `check_silhouettes`, `check_mesh`; B02t | [Terrace](../patterns/terrace.md), [B02t](../../../benchmark/bench-b02t-terrace/README.md) |
| BODY-U — Inset slabs | [D038]; [D039]; [D068] | Required inset joint where surrounded; solid roof exception without parapet | Same | Match hole/plate loops and spec gap/embed; reject missing joints, invalid loops and off-spec plates | `src/twinqa/geometry/checks.py:check_mesh` (`slabs_not_inset`, `plates_off_spec`); B01/B02/B02t | [Inset slab](../patterns/roof-inset-plane.md) |
| BODY-V — Opacity-plane interface / C7 | reg p.8 §3.13; reg p.36 §12.3; [D019] | No opacity-plane thickness or offset duplicate | For both-side visibility: flipped duplicate offset 0.003–0.01 m | Inspect profile-derived plane geometry; C7 shared-tool policy awaits user confirmation, not chosen here | none | [Geometry](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [C7 — user decision pending](../conflicts.md#a-inside-the-regulation), [open choice](../conflict-choices-2026-10-09.md#c7--two-sided-alpha-planes) |
| BODY-W — Alpha interface / C8 | reg p.9 §5.5, §5.8; reg p.30 §5.1.4, §5.1.6; reg p.36 §12.2; [D020] | Separate opacity map, no image alpha | Cut-out mask in Diffuse alpha; no ERM/Normal alpha | Inspect material/plane pairing; PNG helpers alone cannot verify the complete interface; C8 confirmation stays with user | none | [UV/textures](../uv-textures.md), [C8 / C21](../conflicts.md), [open C8 choice](../conflict-choices-2026-10-09.md#c8--alpha-in-textures) |
| BODY-X — UV-driven BODY splits / C10 | reg p.31 §2.1.2; reg p.32 §6.2; [D021]; [D160] | Follow NPM OKS atlas rules, not VPM density | Density-driven cuts; formula discrepancy is C10 | V009 checks VPM exported polygon edge density (partial), not BODY split policy; compare splits to page image manually; C10 remains a user decision | none | [UV rules](../uv-textures.md), [bounded V009 coverage](uv-atlas.md#v009-current-coverage-and-limits), [C10 — user decision pending](../conflicts.md#a-inside-the-regulation), [open choice](../conflict-choices-2026-10-09.md#c10--texel-density-formula), [cut policy](../geometry.md#project-modeling-rules-user-decisions-not-regulation) |
| BODY-Y — Scene collection ceiling | reg p.28 §3.2 | No transferred VPM layer mandate; cleanup under BODY-B | At most 1 default layer/collection | Inspect source scene collections; FBX mesh-only checks do not establish the source layer count | none | [Scene organization](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| BODY-Z — Roof screen enclosure | [D067]; [D086] | Silhouette enclosure via the linked pattern; source-module top follows source | Closed shell of the screen's thickness inward (spec v0.7 `thickness_m`, #91); bounded draft-pattern support, not official VPM certification | Check marked screen outline, roof boundary classification and the shell's thickness/closed-solid guards; a profile other than `npm_min`/`mid` still stops | `tests/test_spec_extract.py` (screen extraction); `tests/qa/test_from_spec.py` (mid/VPM shell build, thickness fallback, grid/closed-solid guards, touch/overlap stop); `src/twinqa/geometry/checks.py:check_mesh` (partial: enclosure boundary classification) | [Roof screen enclosure](../patterns/roof-screen-enclosure.md) |

KPP1 NW only [D380]: scope of the selected contour A is a square exterior corner, without a chamfer.
The selection does not define the back reveals or post seat and is not mesh acceptance.

## Level contour (#2264)

Use two independent, registered, world-metre FBX/BLEND readbacks. Select the same outer BODY scope
before comparing. Record the source file, object selection and Blender version from each `TRIANGLES`
receipt (including excluded service objects); retain both receipts beside the metric JSON.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python tools/methods/body/source_sections_blender.py -- SOURCE.fbx SOURCE.npy --triangles
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python tools/methods/body/source_sections_blender.py -- BODY.fbx BODY.npy --triangles
uv run python tools/qa/level_contour.py SOURCE.npy BODY.npy --out NEW.json
```

Use `--exclude REGEX` at extraction only for documented scope exclusions (e.g. `^Ось сетки` for K3).
A candidate must not determine the levels or registration. The automatic level plan uses source horizontal
patches as event candidates and probes contour changes on both sides, band interiors and below the highest
source cap. For a reviewed source plan, `--plan PLAN.json` takes `source_readback_sha256`, `section_levels`
and optionally `roof_points` (XY); `typical_scope` (two Z bounds) means roof **out of scope**, not pass [D462].
The v006 upper roof target [D467] is a Sokolniki calibration-only exception; it does not replace Revit heights generally or authorize the +13.22 m contour.
For full BODY, `roof_zones` compares the highest model surface throughout exposed source roof zones
(minimum connected zone area 0.5 m²). Flat zones use a constant datum; sloped facets use the source
plane at the same XY (#2290). When the source includes slopes, clip flat and sloped zones at their
plane crossings and use the same projected triangles for coverage and height cuts. Numerical
noding uses a 1 nm XY grid with one source-derived origin for both meshes, to avoid stepping
oblique boundaries at different subdivisions or losing precision at georeferenced coordinates.
The report restores world XY; no registration or Z datum changes. Round-off slivers do not
supply heights or count as uncovered roof. The flat-only path keeps
the 0.1 mm grid. Report maximum and minimum absolute model top, maximum absolute Z deviation
from the local datum, and uncovered area. For sloped facets,
`source_top_m` is the maximum source Z on the facet's visible footprint; `abs_dz_m` is not a
difference of the two maxima. Sub-grid projected widths are not sloped surface evidence.
The minimum is bracketed by testing complete projected coverage above successive heights; sloped
deviation uses the same test after subtracting the local source plane. A numerical
Z margin of 0.1 µm keeps the strict height limit fail-closed. `roof_points` add diagnostic `roof_probes`;
they cannot replace coverage. `roof_envelope` also flags excess height beyond the strict Z limit or
projected upper geometry outside the source plan (source top minus 0.02 m, 0.1 mm XY margin).
This is an upper-envelope comparison, not a surface continuity or topology certificate.
Coplanar faces at cut height contribute area. Loop counts refer to outer components, not interior voids.
`--gap-m` is an explicit plan-opening approximation (default zero); it does not certify closed openings.
Unusable geometry or missing coverage must not substitute for a pass; investigate the flagged Z and keep
the figure and metric values in the fact-first review. Exit 0 is within the measured scope, 1 is a failed
comparison, 2 is invalid input. A later export needs its own readback, not reuse of old hashes.

## Master topology before export [D312]

The editable master prefers quads; unavoidable triangles are allowed and reported
(count and face share per object). Any polygon with >4 sides fails. Run
`uv run python tools/qa/master_topology.py MASTER.blend --out NEW.json` (or a
non-triangulated work FBX), or `agr_tools_runtime.master_topology(nodes)` in Max,
next to xView **before** export triangulation. Checked Max export invokes the same
core before taking a triangle snapshot. This is separate from BODY-N's exported
triangle rule and does not certify that each triangle was unavoidable. Read-only
ELV/KPP1/PSU275 evidence: [report](../../../jobs/master-topology-1420/REPORT.md).

OKS modelling split [D336]: which parts are inset elements (windows, stained glass,
roof, flashings, posts), which are texture (panels, with a seam), the per-project
plinth choice and the `Modelling split [D336]:` job-report line are listed in
[SKELETONS.md](../../agents/SKELETONS-stages.md#oks-modelling-split-d336). The check above is
per object: inset elements pass or fail on their own; no check may require
welding them into the body. K3 +11.1 m only: [D482] requires the 20 sloped ACP panels to share
lattice vertices with the body, without retaining the hidden flat backing. This decision does not
change how window openings or other parts join the body. Require zero new open edges at these
junctions; count the existing module cuts and rear reveal edges separately, without adding a closed volume.

## Clean body grid research [D337] [D338]

Follow [BM-01..BM-14](../../research/body-modelling.md#5-правила) for the OKS body stage.
Rounded corners use a 2 cm chord sagitta, then snap to the texture step [D337]. Edges only on finish-zone
borders and window lines; the panel step and loops without a material/opening reason are texture; dark/light
cladding zones get separate material IDs with a vertical at the joint [D344]. The body outline is the outer
envelope only: sealing openings by their filling applies only to the computed section, with no face inside or
facing inward; the G22 relief threshold (< 0.4 m is texture, a deeper niche stays geometry only where the
object's own etalon or agreed reference has it) applies to facade relief, never to window/door openings; zones
keep the 4 atlas IDs [D341]. Typical-facade
thresholds are quads >= 95 %, slivers <= 0.5 % [D338]: WARN-only (OBSERVE) for the first week,
not a blocking gate or a waiver of [D312]. Posts remain inset geometry by default [D336];
panels are texture with a seam. Training-polygon validation is still open, not certified here.

## Image verification and review evidence

The supplied PDF has 56 physical pages. Rendered with PyMuPDF 1.28.2 at scale 1.5 and
visually inspected: pages 4, 6, 7, 8, 9, 24, 28, 29, 30, 31, 32, 36 and 40. Reproduction:
`uv run --extra pdf-review python -c "import pymupdf; d=pymupdf.open('standards/source/Rasporyajenies19012026trebovaniya(2).pdf'); d[27].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5)).save('body-p28.png')"`.
The repository declares `pdf-review` as an optional extra, not a dependency group;
`--group pdf-review` fails before rendering. Use the equivalent declared extra above.

The table has **26 requirement rows**. All physical quantities and the layer-count ceiling
printed in it were checked on those images, not inferred from OCR. Project-only slab dimensions and roof-classification thresholds are deliberately left
in their linked decisions/patterns: they are not numbers prescribed by the PDF.
Five numeric evidence samples (short primary-source quotes transcribed from the rendered pages,
not copied from existing rule files):

- **BODY-D**, reg p.24 §2.1: “одна условная единица измерения соответствует одному метру”; §4: “в масштабе 1:1”.
- **BODY-F**, reg p.7 §3.6: “модели ОКС и его эксплуатируемой кровли ... 150 000”; reg p.28 §3.9: “не включая объекты геометрии коллизии ... 1 000 000 треугольных полигонов”. Page 40's conflicting figure was also inspected; C1/[D010], not this sheet, selects the table.
- **BODY-H**, reg p.28 §3.6: “выдавлены вниз на расстояние не менее 1 метра”.
- **BODY-K**, reg p.29 §3.13: “не менее 5 мм и не более 2 см”.
- **BODY-L**, reg p.29 §3.12: “Толщина стен зданий должна составлять минимум 10 см”.

C10 evidence: page 32's rendered formula visibly uses division, while the OCR discrepancy is
recorded in C10. This observation does not fill the still-empty user decision in the choices
file. Likewise C7/C8 remain profile-interface references, not newly approved shared-tool policies.
No new conflict entry was needed; C1 and C23 also remain linked with their existing statuses.

## Drawing-only source intake

Use the `analyze-architectural-source` skill's 2D branch: [`dwg_to_dxf.py`](../../../tools/methods/body/dwg_to_dxf.py)
converts a hashed DWG copy; [`plan_from_dxf.py`](../../../tools/methods/body/plan_from_dxf.py) census/extract
requires a sheet-specific role map and confirmed frame/levels. Facade parts use
[`facade_openings_from_dxf.py`](../../../tools/methods/body/facade_openings_from_dxf.py): explicitly mapped
rectangular outlines, dimensions and sill/head heights; depth and facade-to-plan placement remain manual.
These measurements do not close BODY-A or approve architectural interpretation.

## L2 gaps

Rows with `none` (11):

- **BODY-A** — approved-source architectural comparison (manual V015 today).
- **BODY-B** — complete semantic exterior/interior inventory.
- **BODY-C** — roof/terrace ownership and correct assembly with the OKS.
- **BODY-H** — OKS perimeter extension measurement.
- **BODY-L** — visible-interior scope and minimum wall thickness; retain C23.
- **BODY-M** — project-correct smoothing and shading.
- **BODY-P** — object hierarchy and indivisible-unit ownership.
- **BODY-V** — profile-aware opacity-plane geometry; retain C7.
- **BODY-W** — end-to-end alpha/material/plane pairing; retain C8.
- **BODY-X** — BODY split-policy verification remains manual; implemented VPM density does not verify splits or resolve C10.
- **BODY-Y** — source-scene default layer/collection ceiling.

These are L2 ticket candidates, not filed tickets. Partial checks in BODY-E/I/Q/R and the
bounded B01/B02/B02t coverage do not close their manual/generalisation gaps or K01's open checks.
BODY-Z has only partial NPM coverage; its VPM roof screen shell is built from spec v0.7 `thickness_m` (issue #91).
A source-level tool inventory is not a new benchmark run or an official validation pass.

V009 partial coverage: [`scene.py:_texel_density_findings`](../../../src/twinqa/scene.py)
checks VPM density at 512-1706 px/m [D160]; C36 is decided, not C10.
[`test_decision_checks.py`](../../../tests/qa/test_decision_checks.py) covers slot/UDIM
Diffuse sizes, bounds, exemptions and missing-data `not_run`.
[`test_texel_metric_divergence.py`](../../../tests/qa/test_texel_metric_divergence.py)
shows ring-edge versus area/directional metric limits; see [details](uv-atlas.md#v009-current-coverage-and-limits).
This does not cover NPM Ground density or manual applicability/split gates. [D193] is a
job-local Vatutino Ground v015 `texel_ready` exception, not a general V009 waiver.

## Documentation regression check

No code or persistent test is added: this issue changes an index, not engine behavior. On the
inherited draft, the existing scene/decision/roof tests passed (67 passed, 2 deselected);
there was no honest code-test RED. An inline document probe passed 6/8 checks before edits
(after correcting a separator-count bug in the probe itself):
exactly one table with the required header, seven columns per row, sources per row, complete
`none` gap listing, existing detail-link paths, distinct hard limit/target; it failed the
roof-screen pattern/decision index and VPM layer-ceiling index. Rechecking those same eight
properties after edits passed **8/8**. Exhaustive row probes: seven columns **26/26**,
source citation **26/26**, nonempty L2 coverage **26/26**, exact `none`/gap-list match **14/14**.
This does not test model compliance.

Affected tests, before and after: `tests/qa/test_scene.py tests/test_decisions.py tests/test_spec_roof.py`
— **67 passed, 2 deselected** each time. Full suite run once with
`env -u MSYS_NO_PATHCONV -u MSYS2_ARG_CONV_EXCL uv run pytest -q -p no:cacheprovider --basetemp=C:/x/pi-t_e0346c5c`:
**2708 passed, 9 skipped, 13 deselected, 48 warnings in 303.95s (0:05:03)**.
Independent docs review and user calibration acceptance remain pending.
Numeric limits, prohibitions and required joints remain requirements for future model checks,
not new guarantees implemented by this documentation-only change.
