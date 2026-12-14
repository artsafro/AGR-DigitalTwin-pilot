# Validation, QA checklists, checkers, pitfalls

Keys: `reg p.N` = `Rasporyajenies19012026trebovaniya(2).pdf` page N. `local:` relative to the repo root (AGR knowledge base; AGR `docs/` lives in `docs/agr/`).

Check depth and visual-evidence limits: [worker check levels](../procedure/TASK_TO_MODEL.md#check-levels) [D273]. A level never certifies an incomplete delivery or waives a mandatory check below.

## Delivery validator specification and implementation status (V001–V017) — local: standards/DELIVERY_VALIDATOR.yaml

`tools/qa/validate_package.py` implements package checks; scene-dependent checks require FBX readback
(`--scene`), and V015-V017 require signed manual review. Missing evidence stays `not_run`/`review`.
`src/dt_ai/validate/bundle.py` validates synthetic development bundles (C001-C004), not customer
deliveries: its V001-V017 stages remain `not_run`/`review`. Neither partial tooling nor a synthetic
bundle pass is an accepted delivery; all mandatory checks and manual gates below still apply.

- V001 both: ZIP readable, no broken/extra files, size/composition per profile. reg NPM p.6-7, VPM p.26.
- V002 both: binary FBX 7.4/2014, 1 unit = 1 m. reg p.4, 24.
- V003 both: triangulated, triangle counts, object types, no empties/forbidden modifiers. reg p.6-8, 28-29.
- V004 both: duplicates, isolated elements, zero edges, applied transforms (rotation 0 after placement/reset for NPM and VPM [D135]). reg p.7-8, 29.
- V005 both: allowed shaders; maps/slots/transparency per profile. NPM scene readback also requires exactly one UV layer on non-UCX meshes, including glass (SINTEZ 4.1.6). reg p.8-9, 29-30, 32.
- V006 NPM: PNG embedded, allowed sizes, <= 3 MB, no alpha, 8 px padding, sets and names. reg p.9, 11-13.
- V007 VPM: external PNG, Diffuse+ERM+Normal for each used UDIM, 8 bit, sizes, DirectX normal, alpha rules, padding. reg p.23, 30-31, 34, 36.
- V008 VPM: one UV channel, UDIM 1001..1100 sequential, no mirrored islands, glass only in 1001. reg p.31, 39.
- V009 VPM: diffuse density 512..1706 px/m except allowed exceptions. reg p.31-32.
- V010 VPM: UCX per main FBX; convex closed non-intersecting, no slots, triangle limit. reg p.34, 36-37.
- V011 VPM: GeoJSON UTF-8, exact keys/types/values, imageBase64, Glasses, glass material names match. reg p.26-27, 51-55.
  Producing the file [D220]: the customer's GeoJSON is collected first and is the reference; our own tool or skill is
  built from it later, and until then AGR Tools `export.geojson_write` output is not delivery-ready. `FNO_code` comes
  from SINTEZ after the object is placed by the customer's DWG (not from the customer); the УКЭП signature is the
  customer's [D163]. V011 checks a file; it does not make one.
- V012 both: archive/FBX/mesh/material/texture names and continuous numbering. reg NPM p.11-13, VPM p.33-36.
- V013 VPM: local origin 0/0/0, shared pivot, rotation 0; GeoJSON MSK-77 matches insertion point. reg p.32-33, 55.
  Placing the object in MSK-77 by the customer's DWG is our work [D220].
- V014 NPM: geometry in Moscow project coords/heights; angles match plan. reg p.10.
- V015 both (manual): silhouette, floors, facades, materials, window types, ground floor, roof, landscaping match approved project. reg p.4, 7-8, 24, 28-29.
- V016 VPM (manual): passages/arches/courtyards free; collision offsets per height zone. reg p.36-37.
- V017 both (manual): insertion point, zero mark, georef vs approved DWG/SPOZU; VPM tolerance 0.5 m. reg p.10, 32-33, 55.
- Order: ZIP/PNG/names/GeoJSON first, then FBX geometry/UV, then visual overlays and collision. Every fail returns path in archive, object/material, measured value, PDF page. Compare NPM vs VPM composition (OKS, Ground) but never require same topology/UV. local: standards/DELIVERY_VALIDATOR.yaml#implementation_order.
- Pass policy: passed=true only with 0 blocking errors, all mandatory machine checks run, manual checks signed; unknown data = review/not_run, never pass; customer addendum kept separate with own source/version. local: standards/DELIVERY_VALIDATOR.yaml#pass_policy.
- Manual gates: sources_confirmed (CRS/units), materials_approved, master_geometry_approved, facade_and_windows_approved, placement_approved, collision_review_approved (VPM), delivery_approved; each records author/date/input versions; changed dependency resets gate to review. local: docs/agr/DIGITAL_TWIN_AI_PROJECT_BRIEF.md#9; local: docs/agr/workflow/pipeline.md.
- Pilot inputs needed: source FBX + units, facade/material/window album with sizes, DWG/SPOZU with insertion point/CRS/zero mark, reference accepted NPM/VPM package or screenshots, accepted GeoJSON sample, address naming, customer addendum. local: docs/agr/DIGITAL_TWIN_AI_PROJECT_BRIEF.md#10; local: docs/agr/READINESS_REPORT.md#8.

### Delivered-project dispositions

For readiness, the empty VPM `s_podz` on the delivered KPP1 and ELV projects is an
accepted exception [D377], not a customer-data request. This does not alter V011, apply
to other jobs or excuse a missing GeoJSON. See the [KPP1 v004 disposition](../../jobs/KPP1/lattice-1609/README.md#package-acceptance-disposition-1817)
for the exact report and package scope of [D382]. Use raw validator findings and user
dispositions separately; an exception or manual acceptance is not a machine pass.

### Implementation status inventory (static audit)

> [!IMPORTANT]
> **Static audit note**: This implementation inventory is a static codebase audit of verification tooling against [`standards/DELIVERY_VALIDATOR.yaml`](../../standards/DELIVERY_VALIDATOR.yaml). No live DCC session or actual delivery run was performed during this audit. Existing code is evidence of tooling coverage, not proof of delivery acceptance (`passed=true` remains forbidden while any mandatory machine check or manual gate remains open; see `docs/PROJECT_STATE.md`).
>
> **Two validator entry points**:
> 1. **Delivery package validator** ([`tools/qa/validate_package.py`](../../tools/qa/validate_package.py)): maps package findings to delivery stages V001–V017. Stages requiring the FBX scene have scene-dependent subsets left `not_run` unless `--scene` runs background Blender readback ([`tools/blender/fbx_readback.py`](../../tools/blender/fbx_readback.py)), rather than the entire stage necessarily (e.g. V008 archive UDIM sequence checks can fail before scene readback). Manual stages (V015–V017) always require signed review. In [`src/twinqa/report.py:ValidationReport.passed`](../../src/twinqa/report.py#L57), the property checks blocking machine stage statuses only and does not ingest manual signatures. Machine `passed=True` (and exit code 0) requires all blocking machine stages to have status `pass` (NOT merely all executed stages), and is not delivery acceptance; manual gate policy remains strictly separate.
> 2. **Development synthetic validator** ([`src/dt_ai/validate/bundle.py:validate`](../../src/dt_ai/validate/bundle.py#L23), CLI `uv run dt validate`): runs development checks `C001`–`C004` on synthetic fixtures only. In [`src/dt_ai/validate/bundle.py:finish`](../../src/dt_ai/validate/bundle.py#L179), it explicitly records **all** official delivery stages V001–V017 as `review` (for manual gates) or `not_run` ("Full customer-delivery check not implemented or not supported by synthetic evidence"). Synthetic fixture tests do **not** implement or satisfy official delivery V checks.

| Stage | Scope & Gate | Implemented subset (file:symbol) | Not implemented subset | DCC readback / manual review needs |
|---|---|---|---|---|
| V001 | Both · blocking | Safe ZIP reading without disk extraction, CRC check, path traversal / unsafe path rejection, duplicate member rejection, and uncompressed content size limits via [`src/twinqa/bundle.py:read_bundle`](../../src/twinqa/bundle.py#L14) (does not require flatness or reject foreign extensions); flat archive layout (no subfolders), foreign file rejection, main FBX presence, optional Light FBX allowed (extra FBX rejected), exact single GeoJSON `{stem}.geojson`, and PNG count bounds via [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py#L59); package composition (FBX only, Ground FBX presence, and FBX count 1 Ground + 1..20 OKS) via [`tools/qa/validate_package.py:validate_npm_zip`](../../tools/qa/validate_package.py#L114); binary archive size check via [`src/twinqa/bundle.py:size_status`](../../src/twinqa/bundle.py#L38). | Cross-archive OKS vs Ground composition comparison across multi-archive delivery sets; territory code validation against official registry. Light FBX is optional, not a required file. | None (pure archive-level inspection). |
| V002 | Both · blocking | Binary FBX 7400 (7.4/2014) header magic and version check via [`src/twinqa/fbx_header.py:check_fbx_header`](../../src/twinqa/fbx_header.py#L20) in [`tools/qa/validate_package.py:check_fbx_headers`](../../tools/qa/validate_package.py#L50). With `--scene`, units (`UnitScaleFactor` from FBX `GlobalSettings`, pure Python [`src/twinqa/fbx_header.py:fbx_units`](../../src/twinqa/fbx_header.py)) and local and effective (inherited) import scale 1:1 are checked in [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py). | Without `--scene`, units and scale stay `not_run`. Source control dimensions are not compared. | Local and effective (inherited) import scale 1:1 needs scene readback (`--scene`). `UnitScaleFactor` is read from the FBX binary in Python. Without `--scene`, units stay `not_run`. |
| V003 | Both · blocking | When `--scene` is passed, [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py#L96) checks polygon triangulation (mesh degrees == {3}), triangle counts against profile limits and project target ([`src/twinqa/scene.py:PROJECT_TRIANGLE_TARGET`](../../src/twinqa/scene.py#L22)), and rejects foreign non-mesh objects (lights permitted only in `_Light.fbx`); on an NPM Ground FBX [`src/twinqa/flora.py:budget_finding`](../../src/twinqa/flora.py) reports "Flora triangle share": `Flora`-token meshes vs the 70 000 project share [D097] (`review` above, never `fail`) with the Ground total vs 180 000. Readback rejects zero-polygon meshes ([`tools/blender/fbx_readback.py`](../../tools/blender/fbx_readback.py#L95-L97)). Quad master (DER-03): with `--scene --master <work FBX>` [D198], [`src/twinqa/master.py:master_findings`](../../src/twinqa/master.py) reads the work FBX back: `master quads` fails on any non-quad polygon, `master quad size` (VPM) fails above one tile 4.0 m, is `review` in (3.9375, 4.0] m and fails on degenerate faces — limits from `dt_ai.ops.inv_texel.VPM` [D021]; with `--scene` and no `--master` `master quads` is `not_run`. The same work FBX also gets the report-only look-finished checks `decor embed` [D199] (decor/attachments embed into the facade, never `fail`) and `edge loop continuity` [D200] (no T-junctions, never `fail`), both from [`src/twinqa/look.py`](../../src/twinqa/look.py). On a Ground FBX `ground skirt depth` fails when the perimeter drop (lowest perimeter Z versus the surface edge) is under 1 m (GND-03, reg p.7 §3.4, p.28 §3.7). | Triangulation, triangle limits, non-empty mesh check, non-mesh rejection and the quad master only; forbidden DCC modifiers (e.g. Edit Mesh, Smooth) and source-scene modeling history cannot be inspected on exported FBX meshes. | Requires DCC readback (`--scene` via [`tools/blender/fbx_readback.py`](../../tools/blender/fbx_readback.py)); without `--scene`, stage remains `not_run`. |
| V004 | Both · blocking | When `--scene` is passed, [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py#L123) checks applied object transforms (rotation Euler <= 0.001°, scale == 1.0 ± 0.0001): transform rotation must be 0 for NPM and VPM (reset after placement) [D135], and the regulatory topology defect count ([`src/twinqa/geometry/topology.py:count_defects`](../../src/twinqa/geometry/topology.py)): duplicates and self-intersections at the profile tolerance against the profile limit, isolated vertices, edges and polygons, and zero-length edges. With role ground, `maf_findings` adds GroundEl smoothing (> 40 degrees, configurable), flipped normals and supplied per-MAF dimensions (<= 10 cm per axis); invalid bounds fail (#185). Co-directional overlap clearance fails below the profile band minimum, reviews above its maximum, with no distance cutoff (`twinqa.clearance:co_directional_pairs`). | Opposite-facing pairs are not checked; geometry orientation not checked by V004, including against DWG contour. | Requires DCC readback (`--scene`); DWG contour alignment unrun. |
| V005 | Both · blocking | Under `--scene`, [`scene_findings`](../../src/twinqa/scene.py) checks exactly one UV layer (UV0) on each non-UCX NPM mesh, including glass (SINTEZ 4.1.6). On NPM Ground, [`Flora maps`](../../src/twinqa/flora.py) requires RGB with no alpha in the bound packed diffuse PNG and a distinct opacity map; missing maps, extra maps or diffuse/opacity payload aliases fail [D020, D406]. On VPM Ground, `Flora diffuse alpha` fails if the archive diffuse PNG bound to an identified Flora face by material and UDIM lacks alpha [D406]. No unbound or ambiguous PNG is used as evidence. | Full shader validation, alpha silhouette, cutoff and two-sided plane spacing are not covered. | Requires DCC scene readback; VPM channel evidence requires the paired Ground ZIP. `Flora role coverage` is `not_run` on the standard merged Ground mesh when faces lack a Flora identifier; slot number and alpha cannot establish role. Missing or ambiguous binding evidence is reported separately from measured violations. |
| V006 | NPM · blocking | [`npm_texture_findings`](../../src/twinqa/png.py) checks standalone PNG dimensions, size, alpha, bit depth, and the 128x128 placeholder rule. For a ZIP or FBX with `--scene`, [`scene_findings`](../../src/twinqa/scene.py) checks embedding, dimensions and each packed map's actual byte length against the inclusive 3 MiB limit (reg p.9 §5.3, SINTEZ 2.5.3, [D015]). | A byte-size pass is not PNG format, alpha, bit depth or padding certification. | The packed byte length comes from Blender's in-memory FBX readback; without `--scene`, embedded checks remain `not_run`. |
| V007 | VPM · blocking | [`src/twinqa/png.py:vpm_texture_findings`](../../src/twinqa/png.py#L92) in [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py#L59) checks texture naming regex, 8-bit RGB/RGBA, square allowed dimensions (and 256x256 placeholder), no alpha on ERM/Normal, ERM channel heuristic (R emissive black heuristic), normal map DirectX green channel heuristic via mixed-derivative correlation [`src/twinqa/png.py:normal_convention`](../../src/twinqa/png.py#L63), complete Diffuse+ERM+Normal map sets per slot/UDIM, and Diffuse resolution >= ERM/Normal. | Edge dilation padding (e.g. 16/32 px per tile) is not measured on external PNGs; full map semantics beyond heuristic checks remain incomplete. | Review required when heuristics return `review` (e.g. normal curl correlation undecided between -0.3 and 0.3, or ERM emissive R non-zero on >=95% of pixels). |
| V008 | VPM · blocking | Filename UDIM sequential continuity (1001..1100 without gaps) verified in archive by [`src/twinqa/uv.py:sequential_tiles`](../../src/twinqa/uv.py#L67) via [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py#L59). When `--scene` is passed, [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py) checks single UV channel, absence of mirrored UV triangles, and [tile inventory and polygon corners](../../src/twinqa/glass_uv.py) of meshes ending in `MainGlass` or `GroundGlass` against UDIM tile 1001 (reg p.31 §2.2; conflict #47 decided [D221]: glass only in 1001 whatever the number of glass materials, [D209] per-mesh numbering applies to the body). Texel density moved to V009. | A wrong glass tile or any corner outside [0,1] by more than `twinqa.uv.EPS` fails. Incomplete corner evidence gives `not_run` unless a violation is known. The glass finding reports triangle distortion in `data.stretch` (maximum ratio of principal scales on square maps, 1 is isotropic, no acceptance threshold). Glass material isolation in mixed meshes, fill and border clearance remain manual. | Requires DCC readback (`--scene`) for UV channel, mirroring, and glass tile inspection; without `--scene`, that UV subset remains `not_run`, while archive failure can make aggregate stage status fail. |
| V009 | VPM · blocking | With `--scene`, [`src/twinqa/scene.py:_texel_density_findings`](../../src/twinqa/scene.py) measures every polygon of every non-UCX, non-glass mesh: edge density `texture_side_px x abs(duv) / abs(dxyz)` ([`src/twinqa/uv.py:edge_densities`](../../src/twinqa/uv.py), reg p.32 §6.2) against 512..1706 px/m [D160]; the side is the archive Diffuse PNG of the polygon's own UDIM tile (`{(slot, udim): side}` returned by [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py); slot from the material's trailing `_N` when slots differ on a tile). Exempt: 256 px placeholder tiles (reg 2.6.2, [D013]) and `*Glass` meshes (no texture maps, reg 2.4.2). A tile without a Diffuse PNG is `not_run` (`texel density coverage`). Without `--scene` the stage is `not_run`. | Per-edge, not per-island; maps with alpha ("prefer higher density") are not graded; NPM Ground 10-40 px/m (TEX-17) is not V009. | Requires DCC readback (`--scene`) for polygon UV and world coordinates. |
| V010 | VPM · blocking | When `--scene` is passed, [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py#L96) fails a non-lighting VPM FBX without `UCX_` meshes (`UCX present`, reg p.36 §13.3; `_Light` FBX exempt) and any UCX mesh with a material slot, empty slots included (`UCX material slots`, reg p.36 §13.1; not_run when the readback lacks slot facts). When UCX meshes are present it checks total UCX triangle count against regulatory/SINTEZ budget via [`src/twinqa/geometry/ucx_audit.py:ucx_triangle_limit`](../../src/twinqa/geometry/ucx_audit.py#L36) (single [D012] owner, re-exported by `twinqa.scene`; 15k under 50k model tris, or 5% capped at 100k [D012]). Mutual intersection / nesting is `fail` and the advisory gap is `review` (never `fail`), both from the readback hull data. `UCX intersections coverage` is `not_run` when a neighbour pair cannot be evaluated and `pass` when every neighbour pair was evaluated; that `not_run` never hides a proven overlap. On a VPM Ground FBX with `_GroundEl`/`_Flora` meshes, `UCX vs MAF/Flora intersection` fails when a UCX hull intersects a MAF/Flora element above its 10 cm sunk band [D095]/[D100] (FLO-15/MAF-22, reg p.36 §13.2); a MAF/Flora mesh without measurable face geometry is `not_run` naming the mesh, never a silent pass. | UCX presence is per file, not per target: missing pieces for one OKS and thin-element exceptions are not checked. Only when UCX meshes are present is the shape/coverage placeholder explicitly recorded as `not_run` in [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py#L96); geometric convexity, watertight closure, facade coverage, and height zone clearances are not implemented. | Requires DCC readback (`--scene`) for UCX triangle budgeting and hull intersection / gap; shape, watertight closure, coverage, and height-zone clearance require independent geometric checks and manual review. |
| V011 | VPM · blocking | [`src/twinqa/geojson.py:geojson_findings`](../../src/twinqa/geojson.py#L86) in [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py#L59) checks UTF-8 encoding, valid JSON without duplicate keys, FeatureCollection structure, Point geometry, exact property key set, selected value checks (mandatory non-empty fields with profile-specific nullable rules: `other` and `act_AGR` for OKS, `ground_nullable_as_empty_string` for Ground; FNO digit format for OKS and, since 0.8.1, the OKS `FNO_code`/`FNO_name` pair against the FNO classifier `standards/data/fno_codes_utf8.csv` via `src/twinqa/fno.py`; coordinate precision), 256x256 JPEG base64 decoding via [`src/twinqa/geojson.py:_image`](../../src/twinqa/geojson.py#L73), and Glasses array structure/ranges via [`src/twinqa/geojson.py:_glasses`](../../src/twinqa/geojson.py#L37). | Does not perform exhaustive property typing, official registry validation of address/cadastre (FNO: classifier check since 0.8.1), or survey truth verification. Cross-validation is also incomplete: [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py#L59) calls `geojson_findings` without supplying `glass_names` (`glass_names=None`), leaving material name cross-checks with FBX unrun. | Standalone JSON requires no DCC; cross-validation with FBX glass materials requires DCC scene readback. |
| V012 | Both · blocking | [`tools/qa/validate_package.py:validate_vpm_zip`](../../tools/qa/validate_package.py#L59) and [`tools/qa/validate_package.py:validate_npm_zip`](../../tools/qa/validate_package.py#L114) check archive stem regex (`SM_{Address}[_Ground]` or `{code}_{Address}`), main/light FBX filenames, and texture prefix matching (`T_{Address}`). When `--scene` is passed, [`src/twinqa/naming.py:mesh_name_findings`](../../src/twinqa/naming.py) (called from `scene_findings`) checks internal mesh names per FBX: profile/role masks with the Address from the FBX stem, `UCX_SM_{Address}_{Main\|Ground}_{001..999}`, <= 254 characters, A-Z a-z 0-9 _. VPM OKS main FBX ([`src/twinqa/scene.py:main_glass_findings`](../../src/twinqa/scene.py), #1029): `SM_{Address}_MainGlass` present (absent next to `SM_{Address}_Main` is `review`: glass is mandatory only where the building has glazing, reg 2.8) and its materials named `M_{Address}_MainGlass_1..7` (reg 2.8.2, DER-19; names absent from the readback: `review`). | Archive/FBX/texture names partial; free-standing building index (`_001..`, conflict #20) leaves `review`; mesh names: Address not derivable from the FBX name -> `review`, UCX in NPM -> `review`, VPM word capitalization and the light FBX not checked; material slot names and continuous numbering across multi-building complexes are not checked. | Internal mesh/material names require DCC scene readback; multi-building continuous numbering requires multi-archive package inspection. |
| V013 | VPM · blocking | When `--scene` is passed, [`src/twinqa/scene.py:_pivot_findings`](../../src/twinqa/scene.py#L68) checks main mesh origin at (0, 0, 0) within 1 mm, geometric center bbox offset <= 10%, and shared pivot across all non-UCX meshes within 1 mm. | Scene pivot and rotation partial; match between GeoJSON MSK-77 coordinates and survey insertion point / project zero mark is hardcoded to `not_run` in [`src/twinqa/scene.py:scene_findings`](../../src/twinqa/scene.py#L96). | Requires DCC readback (`--scene`) for local origin and shared pivot; MSK-77 survey georeferencing requires manual review or DWG/SPOZU alignment. |
| V014 | NPM · blocking | None (unimplemented; remains `not_run`). | Entirely unimplemented: NPM placement in Moscow city project coordinates, absolute elevation heights, and orientation angles matching the master plan are not verified. | Requires survey DWG/SPOZU georeferencing and manual review. |
| V015 | Both · manual_review | Flora assist only, gate stays manual: under `--scene` on a Ground FBX, [`src/twinqa/flora.py:dimension_findings`](../../src/twinqa/flora.py) compares each placed-plant mesh named in a supplied schedule with its height (bbox minus 10 cm sinking [D100]) and crown (larger horizontal bbox side) at ±20 % [D099]; `validate_package.py` passes no schedule, so it reports `not_run` when Flora meshes exist. Otherwise none (strictly manual gate; constructed from standards spec via [`tools/qa/validate_package.py:build_stages`](../../tools/qa/validate_package.py#L38); [`src/twinqa/report.py:Stage`](../../src/twinqa/report.py#L28) only carries the gate attribute). | Manual only; automated image or geometry comparison against approved architectural album / facade passport is not implemented; no signed-review ingestion claimed. | Mandatory manual review against approved architectural albums (silhouette, floors, facades, materials, window types, ground floor, roof, landscaping). |
| V016 | VPM · manual_review | None (strictly manual gate; constructed from standards spec via [`tools/qa/validate_package.py:build_stages`](../../tools/qa/validate_package.py#L38); [`src/twinqa/report.py:Stage`](../../src/twinqa/report.py#L28) only carries the gate attribute). | Manual only; automated clearance verification of archways, passages, courtyards, and height-zone collision offsets is not implemented; no signed-review ingestion claimed. | Mandatory manual review of walkthrough clearances and collision boundary offsets. |
| V017 | Both · manual_review | None (strictly manual gate; constructed from standards spec via [`tools/qa/validate_package.py:build_stages`](../../tools/qa/validate_package.py#L38); [`src/twinqa/report.py:Stage`](../../src/twinqa/report.py#L28) only carries the gate attribute). | Manual only; automated alignment verification against approved DWG/SPOZU within 0.5 m tolerance is not implemented; no signed-review ingestion claimed. | Mandatory manual review against approved surveyor DWG/SPOZU drawings. |

### Broken input stays in the report (#751)

A ZIP member name that is not valid UTF-8 (`UnicodeDecodeError`) is a V001 `ZIP` fail.
A GeoJSON `imageBase64` value that raises `OSError` while Pillow opens it is a V011
`imageBase64` fail. The finding carries the rule id, the file or member, the exception
class and the message. The CLI prints that report and exits 1.

These other report-loss paths stay as pinned. They are outside #751:

| Path | Pinned by | This change |
|---|---|---|
| ZIP DEFLATE reserved block (`zlib.error`) | #690, `tests/qa/test_zip_deflate_end_state_controls.py` | Out of scope. Different exception; the read handler still does not catch `zlib.error`. |
| GeoJSON lone surrogate in a Glasses key (`UnicodeEncodeError` on stdout) | #695, `tests/qa/test_geojson_surrogate_legacy_controls.py` | Out of scope. The report object is built, then strict UTF-8 encoding of the finding drops stdout. |
| GeoJSON nesting | #694–#700, `tests/qa/test_geojson_nesting_legacy_controls.py` | Out of scope. Depths 32 and 2048 already return a V011 report; that corpus does not raise. |
| GeoJSON integer coordinate (`OverflowError` in `_decimals`) | #699, `tests/qa/test_geojson_integer_legacy_controls.py` | Out of scope. A 309-zero integer still escapes before a report. |
| GeoJSON `1e400` / `1e309` float overflow | #694–#700, `tests/qa/test_geojson_overflow_legacy_controls.py` | Out of scope. A report is written; the legacy schema pass is a separate finiteness decision. |

## Modelling gates (#1030)

Manual gates of every modelling job, outside V001-V017 (no validator stage covers them); the procedure is in
`.agents/skills/validate-delivery/SKILL.md`, "Modelling gates". Each stays open (`not checked`, delivery
`not passed`) until measured and signed by the user.

- **G1 Texture-joint continuity.** Joint and pattern lines continue across face borders and cassette joints, joint
  phase kept per facade plane (`docs/domain/uv-textures.md`: "keep ... joint phase", "lines must continue across
  cassette joints"). Measured with a lattice-crossing check where a texture spec exists (job-local reference:
  `jobs/elv-tc-vpm/scripts/joint_continuity_v008.py`; any unmatched crossing = fail) and with renders of the joints.
  A continuous element cut into pieces = fail.
- **G2 Decor embed.** Decor and attachments embed 10-20 mm into the facade ([D199], `docs/domain/geometry.md`
  constructive embed >= 10 mm); gap > 0 (floating) or a stand-off = fail; job exceptions only by a dated user
  decision ([D197]); the resulting V004 count is `review` per conflicts #44.
- **G3 Edge loops.** Loops and rings continue through the mesh, no loop stopping mid-run ([D200]).

### UCX budget: densify a detached part, never Main automatically (#1537)

When the file's UCX exceed the [D012] limit (V010), the model may need more triangles (n >= 50 000 ->
ceil(5 % n), cap 100 000). Use the kernel operation
[`src/dt_ai/ops/densify.py:densify_for_ucx_budget`](../../src/dt_ai/ops/densify.py) `(object, part, target_tris)`:
it computes the needed triangle count from [D012], subdivides ONLY the named part (every triangle -> 4, bulk, no
per-pair loop) and keeps the D108 invariants relative to the source [D201]: no new degenerate 3D face, zero-area or
mirrored UV face or open edge, bbox and UV bounds unchanged, other parts untouched; a break rolls back with a
question. Without a part it stops with the question which part to densify.
The user's practice (Artem, 2026-11-15) [D334]: detach an element - letters, a flat plate - and subdivide it;
never densify Main automatically (a Main part is refused unless confirmed). Bisecting edges and connecting midpoints
(session `0a21d4de`) left 296 zero-area faces
for SINTEZ and is rejected by `check_densify` (`tests/ops/test_densify.py`).

## SINTEZ 1.6.1 check-group mapping

[2026 requirements](requirements-2026.md) contains all LP 80 / HP 154 rows and the
LP 36 / HP 88 changed-vs-V4 editorial markers. Source inventory:
[`sintez_checks_1.6.1.json`](../agr/sintez_checks_1.6.1.json), researched in [PR #429](../research/sintez-agr-checker-dissection.md).
The 36 groups below reproduce that static mapping (17 LP + 19 HP), not new parity evidence.
`same` means the inventoried threshold agrees, not that a complete delivery is verified.
Missing/partial groups remain missing/partial; the detailed V001-V017 inventory above is newer
for package-level coverage. In particular, `bundle.py` and `tools/qa/validate_package.py` already
cover archive/file-count subsets that the SINTEZ research labelled missing in `src/twinqa`.

Policy resolved by #431: [D160] VPM 512-1706 px/m, NPM Ground 10-40 unchanged; [D161] OKS
150,000 project target vs 1,000,000 regulation ceiling; [D162] BOTH UCX too-close <0.2 mm
and D098 2 mm-1 cm inclusive band, separately reported. UCX parity code is not implemented here.

Per-polygon parity (#1732, recurrence of #432): with `--scene`,
[`src/twinqa/sintez_uv.py`](../../src/twinqa/sintez_uv.py) judges every polygon of the readback as SINTEZ 1.6.1 does,
thresholds unchanged [D160]. FBX readback preserves Blender's native UV and world-coordinate precision in
`face_geometry`; rounding to six decimal places can hide line-collapsed UV triangles.
VPM V008: `mirrored UV polygons` (2.5.2.1.4, fail), `UV outside UDIM tile`
(2.5.2.1.2, fail: corners in different tiles by the vendor formula, or a tile without a Diffuse PNG),
`unwrapped UV polygons` (4.1.3: UV collapsed to a point/line or zero 3D area, `review`). VPM V009:
`texel density per polygon` (2.6.2, `side * sqrt(uv_area / area_3d)` against 512..1706 px/m, <= 256 px tiles
exempt, fail). NPM V004: `unwrapped UV polygons` and `duplicate vertices` (2.3.7: 1..100 doubles at 0.002 m
`review`, > 100 fail). A SINTEZ recommendation is `review`, never `pass`; every finding carries
`data.sintez_req`. Not modelled: the opacity-tile split of mirrored polygons (2.5.2.1.4b; all mirrored polygons
fail here) and NPM Ground density 10-40 px/m (2.6.1).

[D163] UKEP verification is the applicant's responsibility; missing signature file is info only,
never a claim of cryptographic validity. No signature checker is added by this documentation task.

| Group | Profile | Requirement numbers | Our module / mapped subset | Research coverage / policy update |
|---|---|---|---|---|
| `lp_fbx_format` | LP | 1.1.1, 2.3.13, 2.9.1 | src/twinqa/fbx_header.py check_fbx_header | same |
| `lp_files` | LP | 2.1.1, 2.1.2, 2.10.1, 2.10.2 | missing (no archive/file-count check in src/twinqa) | missing |
| `lp_archive_structure` | LP | 2.1.1 | missing | missing |
| `lp_signatures` | LP | 2.1.1 | missing | not our verification responsibility (D163); missing file info only |
| `lp_naming_masks` | LP | 2.10.3.1, 2.10.3.2, 2.10.3.3, 2.10.3.4, 2.10.3.5 | src/twinqa/naming.py mesh_name_violation | same |
| `lp_transforms` | LP | 2.3.14 | src/twinqa/scene.py _v002_scale_bad | same |
| `lp_pivot` | LP | 4.1.5 | src/twinqa/scene.py _pivot_findings | same |
| `lp_polycount` | LP | 2.3.6, 2.3.11 | src/twinqa/scene.py PROJECT_TRIANGLE_TARGET | same |
| `lp_duplicates` | LP | 2.3.7 | src/twinqa/geometry/topology.py | same |
| `lp_texel` | LP | 2.6.1 | missing (D097 has values, no checker) | missing |
| `lp_fbx_objects` | LP | 2.1.2, 2.1.3a, 2.1.4, 2.1.5, 2.1.6, 2.3.5 | partial (src/twinqa/scene.py) | partial |
| `lp_materials` | LP | 2.1.5, 2.4.2, 2.4.3, 2.4.6, 2.5.11, 2.5.12, 2.5.13 | partial (src/twinqa/geometry/checks.py check_material_ids) | partial |
| `lp_texture_sets` | LP | 2.4.5 | partial (src/twinqa/png.py npm_texture_findings) | partial |
| LP texture weight | LP | 2.5.3 | src/twinqa/scene.py scene_findings (V006, per packed map) | <= 3 MiB from exact packed bytes under `--scene`; SINTEZ rounds MiB to two decimals before comparing; does not validate PNG encoding |
| `lp_uv` | LP | 4.1.3 | src/twinqa/uv.py face_issue | same |
| LP UV set count | LP | 4.1.6 | src/twinqa/scene.py scene_findings (V005, per-mesh UV layer count) | exactly one UV layer per non-UCX mesh under `--scene`; like SINTEZ, skips mesh names containing `ucx` case-insensitively |
| `lp_district_code` | LP | 2.10.3.1 | missing (geo_utils.find_district has no twinqa equivalent) | missing |
| `lp_height` | LP | 4.1.4 | missing | missing |
| `lp_color_attributes` | LP | 4.1.1 | partial (src/twinqa/scene.py color_attribute_finding, V005 review; readback tools/blender/fbx_readback.py color_attributes) | partial |
| `hp_images` | HP | 2.5.1.1 | missing | missing |
| `hp_udim_numbers` | HP | 2.5.1.2, 2.5.1.3, 2.5.2.1.3 | partial (src/twinqa/uv.py sequential_tiles) | partial |
| `hp_meshes_transforms` | HP | 2.3.18, 2.9.3 | src/twinqa/scene.py | same |
| `hp_polycount` | HP | 2.13.7, 2.3.17, 2.3.9 | src/twinqa/scene.py PROJECT_TRIANGLE_TARGET | stricter project target retained by D161 |
| `hp_duplicates` | HP | 2.3.11 | src/twinqa/geometry/topology.py | same |
| `hp_texel` | HP | 2.5.1.4, 2.5.1.8, 2.5.2.1.2, 2.5.2.1.5, 2.6.2 | src/twinqa/scene.py _texel_density_findings (V009, Diffuse side per tile from the archive) | partial (per edge, alpha preference not graded); lower bound resolved by D160 |
| `hp_naming_symbols` | HP | 2.10.1, 2.10.2 | src/twinqa/naming.py | same |
| `hp_naming_masks` | HP | 1.3.6, 1.3.7, 2.10.4.1, 2.10.4.2, 2.10.4.3, 2.10.4.4, 2.10.4.5, 2.10.4.6 | src/twinqa/naming.py | same |
| `hp_fbx_objects` | HP | 2.13.3, 2.3.1a, 2.3.2, 2.3.8, 2.8.1 | partial (src/twinqa/scene.py) | partial |
| `hp_glasses_uv` | HP | 2.5.2.2.1a | missing | missing |
| `hp_materials` | HP | 2.13.1, 2.4.3, 2.4.5, 2.5.2.1.1, 2.5.2.2.2, 2.8.2 | partial (src/twinqa/geometry/checks.py) | partial |
| `hp_material_links` | HP | 2.4.2 | missing | missing |
| `hp_lights` | HP | 2.15.2, 2.15.4, 2.15.5, 2.15.8, 2.15.9 | partial (D017 lights only in Light.fbx) | partial |
| `hp_collision` | HP | 2.10.4.2, 2.13.1, 2.13.4 | src/twinqa/geometry/ucx_audit.py | partial; both gap policies retained by D162, parity code separate |
| `hp_uv` | HP | 2.5.2.1.4, 2.5.2.1.4b, 4.1.3 | src/twinqa/uv.py | partial |
| `hp_height` | HP | 4.1.4 | missing | missing |
| `hp_json_properties` | HP | 2.2.1, 2.2.3, 2.2.5, 2.2.6, 2.2.7, 1.3.6 | src/twinqa/geojson.py geojson_findings | same |
| `hp_pivot` | HP | 2.9.4a, 2.9.5 | src/twinqa/scene.py _pivot_findings | same |
| `hp_png` | HP | 2.5.1.6, 2.5.1.9, 2.5.3.1, 2.5.3.3, 2.5.3.4, 4.1.2 | src/twinqa/png.py vpm_texture_findings | same |

## General QA procedure (project)
- Validate the actual exported files re-read from the ZIP (FBX/PNG/GeoJSON), in a separate clean process; scene-only checks insufficient. local: docs/agr/DIGITAL_TWIN_AI_PROJECT_BRIEF.md#4 (project decision).
- Check the saved and reopened file after last Attach: groups, face degrees, duplicate/near verts, duplicate/overlapping/intersecting faces, connectivity, boundaries, normals; compare contour/openings/sizes with source; list problem IDs. local: docs/agr/GEOMETRY_RULES.md#Проверка (project decision).
- Never claim "done/clean/compliant" with unrun checks; report unverified criteria explicitly. Import/readback/Mesh.validate success and zero exact duplicates do not prove absence of partial overlaps. local: docs/agr/GEOMETRY_RULES.md (project decision).
- Distinguish allowed >= 10 mm embeds from defective overlaps; bbox/SAT overlap alone does not prove a defect; coplanar overlap confirmed by 2D polygon intersection area; non-parallel faces by intersection line. local: docs/agr/GEOMETRY_RULES.md; local: docs/agr/case_studies/OBR22_ACCEPTED_WORKFLOW.md#math (project decision).
- Topology checklist used: quad %, degenerate faces, duplicate verts/faces, loose elements, edges with > 2 faces, T-junctions (20 um), coplanar partial overlaps (<= 2 mm plane distance, area > 1e-5 m2), interior crossings (> 20 mm, 3 mm border band excluded), normals/winding, open boundaries classified. local: archive/2026-11:jobs/MASHI-LP/MODEL_V002_REPORT.md (lesson).
- 5 mm near-parallel clearance check: |dot| > 0.999999, min projected area 1e-7 m2, both orientations; tests only parallel faces. local: archive/2026-11:jobs/GLB-NPM/CLEARANCE_RULES.md (lesson).
- Tight variant: intersection tol 5 um, area 1e-7 m2, surface vs source volume <= 0.005 mm; overlap < 1e-8 m2 per planar group = noise. local: jobs/OBR22-K02/STATE.md (lesson).
- Interior ray probe (e.g. 368 640 rays from inside, 0 front-face hits) proves no visible inner faces; not full QA. local: archive/2026-11:jobs/GLB-NPM/TOWER_STAGE_V022.md (lesson).
- Atlas/ID check: sample pixels at island centers vs assigned ID; check padding, mirroring, accidental overlaps; read PNGs back from ZIP (size, RGB/RGBA mode, equal opposite edges, seam step). local: jobs/OBR22-K02/STATE.md; local: archive/2026-11:jobs/FACADES-ATLAS/STATE.md (lesson).
- NPM vs VPM scale check: compare saved UVs at identical physical points (phase error, scale ratio ~1) + same-camera renders. local: docs/agr/decisions/OBR22_NPM_SCALE_V012.md (lesson).
- Visual review at same camera from front and at angle (overlay on approved facades) is mandatory; numeric pass != visual acceptance. local: docs/agr/DIGITAL_TWIN_AI_PROJECT_BRIEF.md#4; local: docs/agr/lessons/SKETCHUP_COMPOSITE_WINDOW_OPENINGS.md (project decision).
- Synthetic negative fixtures for validator: broken ZIP, extra file, PNG mode/size, swapped ERM, normal sign, UDIM 1001/1010/1011/1100 and out-of-profile, missing tile, material slots, FBX header, GeoJSON fields. local: docs/agr/inventory/INTEGRATION_PLAN.md (project decision).
- ZIP and texture sizes are checked in binary units (MiB/GiB), as the checker (conflict #12, decided 2026-10-07 [D015]); the earlier near-threshold review rule is retired. local: docs/agr/decisions/ADR-0002-source-discrepancies.md#4.

## Checker tools - how to interpret
- SINTEZ AGR Checker (Blender addon, v1.6.1 seen; also 1.5.0, 2.6.1 mentioned): Python checks of ZIP/FBX/UV/UDIM/UCX/GeoJSON; its findings must be mapped to PDF pages/V-codes; installed checker is not the norm. local: docs/agr/inventory/README.md (project decision).
- AGR Checker run on an isolated NPM component: 53 records 2 pass/9 fail/42 review; fails in FBX/object/texture/material naming, transforms (2.3.14), material count (2.5.11), map presence (2.5.6), OKS file set/landscaping - whole-package gates fail for components; naming/maps/transforms must be met at export. local: jobs/ORCH-OBR22-NPM/cli-runs/cursor-20261001-004/verdict.md (lesson).
- Wrapper "pass" status only means the checker ran. `CheckUtils._calculate_td({1001:4096}, True)` spot-check reports td_less/td_greater/margin failures - not a full run. local: jobs/ORCH-OBR22-NPM/.../verdict.md; local: archive/2026-11:jobs/UV-CONTINUOUS/STATE.md (lesson).
- SINTEZ `ucx_polycount_limit` implements its own 15k/5%/100k combination; agreement of two tools does not resolve the PDF ambiguity. local: docs/agr/decisions/ADR-0004-reuse-installed-toolchains.md. The user adopted this formula on 2026-10-07 [D012] (conflict #3).
- Blender CheckToolBox 1.5: doubles distance 5 mm applies to vertices; Intersection epsilon hard-coded 0.01 mm (1e-5 m); flags allowed embeds and unwelded source, cannot be green on embedded NPM; classify hits, don't claim pass. local: docs/agr/case_studies/GLB_AB_REFERENCE_AND_PLANES.md#v006; local: archive/2026-11:jobs/GLB-NPM/CLEARANCE_RULES.md (lesson).
- GeoAGR `ucx_check.exe`: exit 0 even with findings; misses fully nested volumes; treats face contact as finding; outputs names only. Check convexity/closure/coverage/gap/nesting separately. local: docs/agr/inventory/GEOAGR_13_63_REVIEW.md#GEN-11 (lesson).
- Max `Collizii.ms` precise test is bbox-only (returns true without tri test); `isConvex` true for < 4 verts; `UCX_Check.ms` misses nested volumes and doesn't measure gap; `UDIM Viewer` detects ERM/ORM but doesn't wire them, clamps negative UVs; MatID by average face UV. local: docs/agr/research/max-workbench/REVIEW.md; local: docs/agr/inventory/ZAVOD_AND_MAX_PLUGINS_REVIEW.md (lesson).
- Generic DirectX check of arbitrary normal map is not possible without context; RGB-only tests don't cover alpha/glass branches. local: docs/agr/READINESS_REPORT.md#4; local: docs/agr/decisions/ADR-0002-source-discrepancies.md#7.
- 3ds Max xView Overlapping Faces (5 mm) flags a face pair only when a vertex of one face (not shared) projects into the other within the tolerance and the normals are within 0.81 deg (|cos| >= 0.9999); it also flags zero-area contact and misses faces that cross edge over edge. Overlapping Vertices (2 mm) counts every index pair, so `convertToPoly` of a non-manifold mesh shows coincident split vertices. Deliverables are xView-clean [D152]; kernel invariant `xview_overlaps` reproduces it. local: docs/research/xview-parity-ground-v014.md (measured, #370). The same thresholds (vertices 0.002 m, faces 0.005 m; gap between polygons more than 5 mm) are the 3ds Max xView overlap reading [D173]; [D173] does not change [D152].

## Pitfalls (lessons)
- Zero face-clearance audit != no visible gaps (v006 0 pairs but light slits from wrong window depth). local: archive/2026-11:jobs/GLB-NPM/CLEARANCE_RULES.md.
- Volumetric embedding fixed horizontal coplanar contact but 523 side coplanar pairs remained. local: docs/agr/case_studies/GLB_AB_REFERENCE_AND_PLANES.md#v004.
- Simple remove_doubles left inner joint faces; delete both inner mating faces before welding. local: docs/agr/case_studies/GLB_AB_REFERENCE_AND_PLANES.md#v003.
- A weld at 0.002 m fixes overlapping vertices and does not fix overlapping faces [D178].
- Renaming UV map after Attach without updating material node broke opacity mapping. local: docs/agr/case_studies/GLB_AB_REFERENCE_AND_PLANES.md#v022.
- Ground density check wrongly applied to NPM-OKS and reported as pass. local: docs/agr/decisions/OBR22_NPM_SCALE_V012.md.
- Wrong composition (full Revit interior) fails regardless of clean mesh. local: docs/agr/case_studies/OBR22_ACCEPTED_WORKFLOW.md.
- Material ID selection by old number after renumbering selects nothing; check actual face counts per ID first. local: docs/agr/case_studies/GLB_A_MAIN_ATLAS.md.
- Save over a file erased previous readback evidence; snapshot versions, approved files frozen, new iterations to new paths. local: docs/agr/case_studies/GLB_A_MAIN_ATLAS.md; local: jobs/OBR22-K02/STATE.md.
- User praise/% ratings and renders are not QA metrics; ray coverage vs Revit is a completeness gauge, not tolerance. local: archive/2026-11:jobs/GLB-NPM/STATE.md; local: archive/2026-11:jobs/MASHI-LP/AUDIT_AND_PLAN.md.

- Team-script defaults are not delivery rules [D180]: UCX pads 0.04/0.035 (bbox-side fractions), hull merge 500 mm, 12 pieces, light index 001-050, A101 bitmap ladder 128-2048 with the 8-bit warning, Flora Atlas padding 2 px and size 8192, and team overlap angles about 11.5 deg / 8 deg do not override the values in this file.
