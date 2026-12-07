# GroundEl / MAF — requirement sheet

**Area and profiles:** GroundEl / small architectural forms (MAF), NPM and VPM.
In scope: project-specified fences, railings, furniture, lighting-mast geometry and planters within
Ground; their geometry, texture, naming and placement interfaces. Out of scope: Ground relief,
Flora, OKS roof landscaping, light-source production and package production themselves; library
identification and manufacturer/specification matching (T-MAF-1 awaits the user's local paths).

**Readiness:** [roadmap §4 and §7.11](../../research/capability-roadmap.md#4-coverage-matrix-upstream-main-ea7ecce)
records L0. This sheet adds the L1 rule index, pending calibration-format/user and docs review;
area patterns are still missing; the modelling procedure is the [model-maf skill](../../../.agents/skills/model-maf/SKILL.md), so full L1 is not claimed. Generic validator
subsets do not constitute area L2 (no MAF benchmark/identified etalon); no user-accepted MAF case
establishes L3. This is not a delivery acceptance.

**Reading:** the table is an index, not replacement rule text. `reg p.N` is the one-based PDF page
of [the supplied regulation](../../../standards/source/Rasporyajenies19012026trebovaniya(2).pdf).
Section numbers follow the rule-table numbering used by the linked domain files. NPM and VPM
have identical project representation, **not identical texture or naming contracts**: GroundEl's
NPM atlas limit and mesh suffix must not be transplanted into VPM's Ground rules.
`L2 coverage` names only implemented checks today, with their limits; `none` includes manual-only
checks. Coverage was checked against [the implementation inventory](../validation.md#implementation-status-inventory-static-audit),
[`scene_findings`](../../../src/twinqa/scene.py), and [`png.py`](../../../src/twinqa/png.py),
not inferred from the V-code specification. All scene subsets require exported-FBX readback;
this research ran no DCC or delivery validation.

| Requirement | reg page | NPM | VPM | How it is checked | L2 coverage | Detail in |
|---|---|---|---|---|---|---|
| MAF-01 — Area membership and bounds | reg p.1–2 §2; reg p.21 §2 | GroundEl polygonal elements; exclude relief, Flora and OKS roof landscaping; current plot/stage only | Same project scope, represented within Ground | Manual project-plan inventory and boundary/roof classification | none | [Profile terms](../npm-vpm.md#terms) |
| MAF-02 — Approved design and profile completeness | reg p.4 §1.3; reg p.24 §1.3 | All specified MAF present | Same project elements, including lighting masts and greenery | Manual V015: approved drawings/specification and paired-profile comparison; not a topology-equality test | none | [Common profile contract](../npm-vpm.md#common-to-both), [manual QA](../validation.md) |
| MAF-03 — Silhouette and courtyard furniture | reg p.7 §3.1; reg p.28 §3.3; reg p.29 §3.19; reg p.32 §7 | Silhouette-led simplification; minor detail via texture | Silhouette-led simplification; retain specified courtyard/niche furniture; the 5 cm baking clause concerns details recessed into/protruding from the main building geometry (curbs excepted), not a blanket MAF simplification threshold | Manual silhouette views against the project, including urns, tables, chairs and planters; check applicability before using a building-detail baking threshold | none | [Geometry rules](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [courtyard scope](../npm-vpm.md#terms) |
| MAF-04 — Metric scale and dimension tolerance | reg p.4 §4, §2.1; reg p.24 §4, §2.1; [D094] | 1 unit = 1 m; scale 1:1; MAF overall dimensions may differ from the specification by <= 10 cm (user decision, not a scale change) | Same | V002 scene readback checks system units and local and effective (inherited) import scale 1:1; V004 compares supplied per-MAF overall dimensions under [D094] | V002 (`src/twinqa/scene.py:scene_findings`, partial: system units and local and effective (inherited) import scale 1:1) ; V004 — `maf_findings` via `scene_findings`, bbox vs a supplied per-MAF specification size, <= 10 cm per axis, overall size on every axis; non-finite, non-numeric or reversed bounds fail as invalid bounds; the 10 cm sink [D095] is a translation, not added to Z | [Units](../geometry.md#units-coordinates-pivots), [V002 limitation](../validation.md#implementation-status-inventory-static-audit) |
| MAF-05 — Scene structure | reg p.6 §1.3; reg p.7 §3.5; reg p.28 §3.1–3.2, §3.8; reg p.29 §3.11 | Clean scene; no geometry hierarchy/groups | Same; default collection only | Manual scene audit for hierarchy, animation, modifiers and collection structure; V003 object types reject only non-mesh objects | V003 "object types" — `scene_findings`, partial: any non-mesh object (empty, camera, light) outside the `_Light` FBX fails; hierarchy, modifiers, animation keys and collections are not read back (manual) | [Geometry rules](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| MAF-06 — Ground geometry/glass separation | reg p.6–7 §1.5; reg p.10 §7; reg p.28 §3.4–3.5; reg p.32 §8.1 | Ground FBX contains separate GroundEl and, when present, GroundElGlass; translucent glass has no texture set | Ground / GroundGlass contract, not an invented GroundEl suffix | Manual object/material inventory and glass classification | none | [NPM structure](../npm-vpm.md#npm-appendix-1), [glass geometry](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| MAF-07 — Shared NPM triangle budget | reg p.7 §3.6 | Ground + GroundEl + Flora total ≤ 180 000 triangles, not a per-MAF allowance | See MAF-08; do not reuse the NPM ceiling | Sum exported non-UCX triangles for the complete Ground FBX | V003 — `scene_findings`, NPM `role=ground` total only | [Profile budgets](../npm-vpm.md#npm-appendix-1), [implementation](../../../src/twinqa/scene.py) |
| MAF-08 — VPM Ground budget | reg p.28–29 §3.10; [D010] | See MAF-07 | Ground area-dependent table, excluding UCX; no separate per-MAF allowance | Manual site-area calculation; whole-Ground triangle sum on readback, V003 selects the band from `--ground-area-m2` (`tools/qa/validate_package.py`); without the area it returns `review` naming the missing operand | V003 "triangle count" — `scene_findings` → `ground_triangle_limit`, VPM `role=ground` non-UCX total against the reg p.29 band of the supplied `ground_area_m2`; the area (site minus OKS footprint) is not computed | [VPM budget](../npm-vpm.md#vpm-appendix-2), [C1, decided by the user](../conflicts.md#a-inside-the-regulation) |
| MAF-09 — Shared GroundEl atlas limit | reg p.10 §5.12; reg p.30 §5.1.2 | 1 texture set for all GroundEl; maps ≤ 512×512 px | VPM Ground texture contract instead; the NPM limit is not a VPM rule | Manual set grouping across all elements and image dimensions; generic NPM size helper does not enforce this cap | none | [NPM GroundEl textures](../uv-textures.md#npm-textures-app1), [VPM textures](../uv-textures.md#vpm-textures-app2) |
| MAF-10 — NPM density exemption | reg p.10 §6.2 | GroundEl exempt from relief-density requirements | No transfer of the NPM exemption; see MAF-17 | Manual target classification; do not grade GroundEl as NPM relief | none | [Density applicability](../uv-textures.md#npm-textures-app1), [C4, open for the user; relief units only](../conflicts.md#a-inside-the-regulation) |
| MAF-11 — Internal mesh naming and name syntax | reg p.11 §10.1–10.2; reg p.11–12 §3.3; reg p.33 §10.1–10.3, §4.2 | `SM_{Address}_GroundEl`, `SM_{Address}_GroundElGlass`; ≤ 254 characters; Latin/digits/underscore | `SM_{Address}_Ground`, `SM_{Address}_GroundGlass`; same length ceiling; VPM capitalization/separators | V012 scene readback: every mesh name against the profile/role masks with the Address from the FBX stem (NPM Ground: Ground, GroundGlass, GroundEl, GroundElGlass, Flora; VPM Ground: Ground, GroundGlass), <= 254 characters, A-Z a-z 0-9 _; Address not derivable -> review; VPM word capitalization stays manual | V012 "mesh names" — `scene_findings` via twinqa/naming.py, masks/length/characters; VPM capitalization not checked; tests/qa/test_mesh_names.py | [NPM names](../geometry.md#naming---npm-reg-p10-13), [VPM names](../geometry.md#naming---vpm-reg-p33-36), [Address](../npm-vpm.md#common-to-both) |
| MAF-12 — Texture/material naming | reg p.12–13 §3.4–3.5; reg p.34 §4.3–4.4 | GroundEl texture/material masks and matching editor/PNG names | Ground texture/material masks and UDIM filename convention | Manual exported material/image inventory; package-level prefix validation is not internal-name validation | none | [NPM names](../geometry.md#naming---npm-reg-p10-13), [VPM names](../geometry.md#naming---vpm-reg-p33-36) |
| MAF-13 — NPM embedding flag | reg p.9 §5.1 | PNG atlases embedded in Ground FBX | Not applicable; external PNG contract in MAF-14 | Readback of packed-image flags; pixel extraction remains separate | V006 — `scene_findings`, embedding flags only | [NPM textures](../uv-textures.md#npm-textures-app1), [implementation limits](../validation.md#implementation-status-inventory-static-audit) |
| MAF-14 — Image-format checks | reg p.9 §5.2–5.3, §5.5; reg p.30 §5.1.1–5.1.4, §5.1.6–5.1.9; [D015], [D020] | Generic atlas dimensions, byte size and alpha policy; special GroundEl cap remains MAF-09 | External PNG dimensions, map triplets, bit depth and alpha policy | NPM helper requires separately supplied PNG bytes; VPM archive validator checks external maps; normal/ERM semantics include heuristics, not proof | V006 — standalone `npm_texture_findings` only, not embedded-pixel extraction; V007 — `vpm_texture_findings`, partial | [Texture rules](../uv-textures.md), [C12/C21, decided by the user](../conflicts.md), [PNG implementation](../../../src/twinqa/png.py) |
| MAF-15 — Materials, map semantics and padding | reg p.8–9 §4, §5.4, §5.6–5.10; reg p.29–30 §4; reg p.30 §5.1.5; reg p.31 §3.1–3.5; [D013], [D014], [D020] | NPM shader/map-pair/placeholder/glass rules; no normal delivery map | VPM shader/slot/glass rules, external paths cleared, map semantics and padding | Manual material-network and island-edge review; V005 checks NPM material binding only, V006/V007 do not measure padding | V005 "material assignments" — `scene_findings`, NPM opaque meshes: every polygon has a valid material slot whose diffuse resolves to a readback image (glass excluded); V005 "color attributes" — `review` when present; shader network, map semantics, placeholders, VPM slots and padding manual | [Materials](../materials.md), [UV/textures](../uv-textures.md), [C5/C6/C21, decided by the user](../conflicts.md) |
| MAF-16 — Basic VPM UV contract | reg p.31 §2.1.1, §2.1.3–2.1.4 | NPM atlas contract, not UDIM | Single UV channel; sequential UDIM; no mirrored islands | Exported UV readback plus archive tile sequence; does not establish correct island stacking, seams or margins | V008 — `scene_findings` channel/mirroring; `uv.sequential_tiles` filename sequence | [VPM UV](../uv-textures.md#vpm-uv--udim), [UV implementation](../../../src/twinqa/uv.py) |
| MAF-17 — VPM density and remaining UV quality | reg p.31 §2.1.2, §2.1.5–2.2, §6.1; reg p.32 §6.2 | NPM exemption in MAF-10 | Diffuse 512–1706 px/m, formula texture length / polygon length; exempt ERM/Normal/placeholders; splitting, stacking, seams, margins and GroundGlass UV rules | Metric UV density on readback (V009); manual inspection and render for the rest; V008 glass-name check covers MainGlass, not GroundGlass | V009 "texel density" / "texel density upper" — `scene_findings`, VPM non-UCX meshes 512–1706 px/m from readback UV and the archive Diffuse PNG side per tile; missing UV or PNG side is `not_run`; GroundGlass UV, splitting, stacking, seams and margins manual | [VPM UV/density](../uv-textures.md#vpm-uv--udim), [C10, image/OCR discrepancy](../conflicts.md#a-inside-the-regulation) |
| MAF-18 — Export triangulation | reg p.8 §3.11; reg p.29 §3.17 | Triangulate derived FBX geometry | Same | Inspect exported mesh face degrees, not the editable master | V003 — `scene_findings` triangulation | [Geometry rules](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted) |
| MAF-19 — Applied transforms | reg p.8 §3.14; reg p.10 §8.1; reg p.29 §3.18; reg p.32 §9.1 | Apply transforms with project-plan rotation contract; manual angle comparison remains | Apply transforms with zero-rotation contract | Exported rotation/scale check; validator zero-rotation test is not NPM plan-orientation verification | V004 — `scene_findings`, VPM rotation/scale subset; NPM plan comparison unimplemented | [Coordinates/transforms](../geometry.md#units-coordinates-pivots), [implementation](../../../src/twinqa/scene.py) |
| MAF-20 — Topology and visible-surface quality | reg p.8 §3.7–3.10, §3.15; reg p.29 §3.11, §3.13–3.15; [D096] | General topology, spacing, normals and smoothing rules | Same profile-specific geometry rules; faces below the Ground surface (sunk MAF bottoms) are not 'open polygons' under [D096]; visible holes remain defects | Manual mesh audit and views through/around furniture, classifying sunk bottoms against Ground; V004 delivery checks transforms, not this topology contract | V004 — `maf_findings`, NPM GroundEl only: soft edges above 40° (configurable) without split normals and flipped/inward faces (bottom-anchored volume, sunk bottoms allowed); undetermined orientation or unmeasured facts are not_run, never pass; other topology manual | [Geometry rules](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [QA procedure](../validation.md#general-qa-procedure-project), [C38, decided by the user](../conflicts.md#c-between-local-sources-project-decisionslessons) |
| MAF-21 — Cut-outs and two-sided opacity geometry | reg p.8 §3.13; reg p.9 §5.5, §5.8; reg p.36 §12.1–12.3; [D020] | Separate opacity map; no duplicated-offset thickness | Diffuse alpha and profile-specific duplicated-offset geometry when seen from both sides | Manual profile-specific geometry/map inspection; do not resolve the difference by sharing one export | none | [Geometry](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [C7/C8 profile differences and C21, decided by the user](../conflicts.md) |
| MAF-22 — MAF/lighting/fence collision exclusion | reg p.6 §1.2; reg p.36 §13.2–13.3 | No UCX requirement in NPM | MAF, lighting elements and vegetation excluded from Ground collision; no collision for canopies, fences and railings ≤ 5 cm thick; do not omit the Ground-surface collision; every FBX except lighting FBX carries collision | Manual collision-target overlay: find excluded geometry (incl. MAF embedded in Ground), check Ground UCX does not intersect it and covers the Ground surface; measure thickness where the exemption applies (project practice: D298 below) | V010 "UCX vs MAF/Flora intersection" — `scene_findings`, VPM `role=ground` with UCX: checks only meshes suffixed `_GroundEl`, `_GroundElGlass` or `_Flora`; MAF-11 masks cannot separate MAF embedded in `_Ground`: a finding is not evidence that embedded MAF were checked. A proven intersection above the 10 cm sunk band fails; unresolved geometry is `not_run`; no candidates = no row, not a pass. V010 "UCX present" checks presence, not Ground-surface coverage. | [Collision targets](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec), [NPM package boundary](../npm-vpm.md#npm-appendix-1) |
| MAF-23 — Placement and shared pivots | reg p.10 §8.1–8.2; reg p.32–33 §9.1–9.5; [D018], [D095] | Moscow project coordinates/heights and plan orientation; MAF placement pivot at the lowest point raised by 10 cm, projected onto the Ground surface: the MAF sinks 10 cm and its bottom faces are deleted [D095] | Same MAF seating operation; then Ground-local origin/shared pivots, project zero and paired GeoJSON placement; the temporary MAF placement pivot is not the final shared FBX pivot | VPM pivot subset via readback; manual seating/deleted-bottom inspection under [D095], manual V017 for survey/project-zero truth and NPM georeferencing | V013 — `_pivot_findings`, local/shared/centre subset only; V014 and survey alignment unimplemented | [Placement](../geometry.md#units-coordinates-pivots), [C19, decided by the user](../conflicts.md#b-regulation-vs-local-yaml--docs) |
| MAF-24 — Lamp geometry versus light emission | reg p.4 §4; reg p.24 §4; reg p.33 §4.1; reg p.37 §14, §15.3; [D017] | Mast/fixture geometry retained; scene light sources removed | Fixture appearance in model, glow via ERM; environmental light sources in separate Ground Light FBX | Manual appearance/emission and file-assignment review; V003 non-mesh rejection checks light-source removal only | V003 "object types" — `scene_findings`: lights and empties fail in every FBX except the `_Light` FBX ([D017]); fixture appearance, ERM glow and the Light FBX content manual | [Lighting boundary](../npm-vpm.md#vpm-lighting-fbx-architectural-light-design), [C14, decided by the user](../conflicts.md#a-inside-the-regulation) |

## Project practice

**Project practice, not regulation.** Sourced from user Artem grilling notes (`C:/Users/artsafro/hermes_kanban/docs/grill/maf-2026-10-15.md`) with grilling round provenance recorded in issue [#181](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/181) and decision provenance in [#180](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/180) for [D094], [D095], and [D096]. Atlas and smoothing links to #181 cite user practice, not decision IDs. The 2026-10-21 grilling rounds (lego decomposition, no substitution, naming, budget split, no MAF collision, material IDs, review showcase) are quoted inline below and logged as [D164], [D165], [D166], [D167] and [D168].

- **New form.** Start new geometry in Forma [D459] after checking the catalogue. See the [MAF modelling route](../../../routes/maf.md) for the headless handoff, complex Blender fallback and silhouette/bend observation. The Forma triangle exception is for the working geometry, not an exception to export or acceptance checks.
- **Library and audit plan.** Today the MAF library is used only as one Max scene with visual selection across clusters of reused models. The planned automated audit will run in headless Max on copies, leaving the original untouched, splitting models into per-MAF .max files alongside a catalogue with previews.
- **Specification and matching.** Overall dimensions tolerance allows deviations of [<= 10 cm](../../decisions.md) [D094] per axis = the same MAF; up to ±10 % = a VARIANT shown to Artem, more = model a new one [D403]. Standard models match manufacturer information, picture showing colour and material layout, and physical construction. Individually made elements are reconstructed from an attached reference or drawing legend scheme, each receiving a separate verify line for user review.
- **NPM light versions.** The same mid-poly model serves NPM and VPM; a light NPM version (fewer segments, simpler round details) is made only when the site budget needs it, never as a substitution [D164]. The Ground/Flora/MAF budget split is Artem's decision [D167]: the agent brings a table with 2-3 options and their savings and never deletes Flora or MAF itself. This is planned for later across every library asset, not already implemented.
- **Smoothing.** Hard edges by angle [30-45 degrees](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/181) define surface shading, before material IDs and the atlas. Above 45 degrees is allowed when low-poly cylinders sit at the limit: take the angle from a gap in the dihedral-angle histogram (49 degrees for 8-segment cylinders), after clearing custom normals imported from FBX [D259]. Faceting that no angle removes is topology (fan "needle" triangles), not a threshold problem: rebuild that part (Butovskaya lamp poles, `docs/cases.md`).
- **Atlas and material list.** One prepared set or an atlas assembled in Photoshop from a material list covers wood, plastic, metal, and signs. Texture maps are sized [512 x 512 px](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/181); solid colour patches occupy [64 x 64 or 128 x 128 px](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/181), whereas patterned textures receive larger area; [approximately 15 material IDs](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/181) serves as an authoring example, not a hard cap.
- **Atlas ID numbers.** Every atlas cell carries its material ID number, small, in the bottom-right corner; UV islands keep clear of that corner (Artem 2026-10-21, issue [#524](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/524)). Project practice, not regulation.
- **Placement and sinking.** Position is taken from SPOZU authoring. The placement pivot is set to the horizontal centre, moved to the lowest point of the geometry, then raised [10 cm](../../decisions.md) [D095] and projected onto Ground to achieve fixed sinking. Deleted bottoms remain below surface and never exposed on relief; under [D096] only sunk bottoms are exempt, not visible holes. This temporary placement pivot is not final FBX shared pivot.

- **Library pick and manufacturer search.** Agents search `library/published/catalogue.json` (index `library/assets/maf_unified.json`) [D402]; `library/maf/catalogue.json` is a legacy source only. When the catalogue does not reach, ask Artem first — he names the library object. Only when he cannot find it either does the agent search by specification / manufacturer on the web and send links for his approval: the photos must match the specification AND the DWG contour. No model substitution [D164]: «когда модель не облегчается, используем ее и на NPM, и на VPM. Нет замены модели».
- **Lego decomposition and inserts.** Every MAF decomposes «lego»-style [D165] into vertical posts, horizontal bars and hung parts; fasteners are not modelled («крепежи мы обычно не отображаем»). Joined parts are one mesh with inserts (врезки) so the mesh does not multiply: «ступеньки врезаются в направляющие, делаются единым с ними мэшем; горка отдельным мэшем врезается в платформу; стойки врезаются в платформу, а поручень врезается в стойки». Modelled as mid-poly quads, xView-clean (no overlapping vertices or faces).
- **Naming and material IDs.** MAF scene objects are named `<spec position>_<catalogue id>_GroundEl` [D166]. One library-wide material ID list (light wood, dark wood, black cap, grey cap, solid colours, patterned wood, ...) is approved once [D168]; MAFs are assigned these IDs and a site composes its 512 set from the IDs it uses; new IDs only with Artem's approval. v005 (31 IDs) is the first working version [D181]: corrections only from project use, and each change is a new version with a changelog line. v006 adds ID 32 `wood_hpl_satin` (HPL satin wood); v007 adds ID 33 `wood_pine` (WOOD2) [D240] and is the active list [D401]; one ID has one colour across a site set [D229].
- **Visualisation-only MAF.** A MAF set made only for renders may skip the NPM/VPM route (atlas, triangulation, sinking): mid-poly in Blender, one shared Multi/Sub for the whole set (same slot list on every object, slot N = ID N), box UV 1 m; job IDs beyond the library list still need Artem's approval — Silikatny added 32 `paint_ral2003` and 33 `paint_ral5012` [D189]; that list stays job-local although library v006 gives ID 32 to `wood_hpl_satin`, so a Silikatny model remaps 32/33 before it enters the library [D263]. A schedule row whose article card disagrees with its name is modelled per Artem's pick [D190].
- **Library colours vs project spec.** The colour zones of the 13 Vatutino positions are the accepted library baseline; in a real project library MAF colours are reconciled against that project's specification and, where they differ, the library entry is updated toward the spec - no per-project colour forks [D230].
- **No collision.** MAF carry no UCX: collisions are built only for Ground and the building. Artem: «Для МАФ коллизии не делаются.» (matches MAF-22). Fences and canopies of MAF get no UCX at any thickness, the ≤ 5 cm reading of reg p.36 §13.2 notwithstanding [D298].
- **Review showcase.** User review is one showcase scene per type/site: NPM/VPM pairs side by side, with a text object to the right of each MAF stating what it is by the specification.

### Moskovsky NPM GroundEl (job-specific)

At MAF authoring, close the affected one-sided fence panels as solids, make one body per affected thin slab of
touching boards, and add segments to the affected 8–9-segment round profiles; leave the V004 threshold at 40° [D464].
This is not a change to package cleanup, opacity rules, or the global MAF route. See the
[bounded follow-up plan](../../research/autoresearch-v004-groundel.md#approved-maf-stage-follow-up-d464-plan-only).

**R254 OBSERVE copy only [D476].** For positions 35/39, restore the existing opacity mask instead of closing the
panels as solids or adding thickness. At Bunker position 32, preserve the measured 1 mm board gap: do not join
that pair, and check only independently confirmed contacts. This is not delivery approval or a V004 exception;
see the [mask-only result](../../research/autoresearch-v004-groundel-r254.md#mask-only-package-result).

## Source-image evidence

All numbers, units and limits stated in the table were visually checked on PyMuPDF-rendered PDF
pages, not accepted from OCR alone. Local renders: `C:/x/l1-evidence/groundel-maf/pNN.png` (outside
the repository, not committed, not required to follow this sheet). PyMuPDF 1.28.2; render matrix
`(1.6, 1.6)`, no alpha.
The repository declares `pdf-review` as an optional extra, not a dependency group; the working
command is `uv run --extra pdf-review python`, using `pymupdf.open(...)` and
`page.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6), alpha=False).save(...)`.
Visually inspected pages: 1, 2, 4, 6–13, 21, 24, 28–34, 36–37.
Decision-specific interpretations remain attributed to the user, not to the page image.
In particular, **MAF-05's VPM modifier/animation audit cites reg p.29 §3.11** (not only
the scene rules on p.28). On `tmp/issue-132/pdf-v003/p29.png`, the visible list headed
“Объекты геометрии не должны содержать” includes “ключей анимации” and
“дополнительных модификаторов”. VPM placeholder applicability is on p.31 §3.1–3.5.
A fresh PyMuPDF render of pages 4, 7, 10, 11, 12, 29 and 32 matched the inspected PNGs
byte-for-byte (7/7); no OCR extraction was used for this follow-up check.

Six independently reviewable row anchors (English translations of visible page wording; the
original images/PDF are authoritative):

- **MAF-04, reg p.4 §4 and §2.1** (`p04.png`): “scale 1:1”; “one conventional unit of measurement corresponds to one metre”. VPM repeats both on p.24.
- **MAF-07, reg p.7 §3.6** (`p07.png`, bottom): “for landscaping, its elements and vegetation elements in total — 180 000” triangular polygons. The number is shared, not per asset.
- **MAF-09, reg p.10 §5.12** (`p10.png`, top): “one texture set for all elements, no larger than 512 × 512 pixels”.
- **MAF-11, reg p.11 §10.1 and p.12 §3.3** (`p11.png`, `p12.png`): “must not exceed 254 characters”; visible masks `SM_Address_GroundEl` and `SM_Address_GroundElGlass`. VPM's Ground masks are on p.33, not the NPM masks.
- **MAF-22, reg p.36 §13.2** (`p36.png`, middle): collision is built only for Ground “(ground parts: MAF, lighting elements and vegetation in it are not taken into account)”; “for canopies, fences and railings not exceeding 5 cm in thickness, collision is not built”.
- **MAF-17, reg p.32 §6.2** (`p32.png`, top): “from 512 to 1706 px/m”; the rendered formula divides texture-side length by polygon length. C10 records the OCR discrepancy.

## L2 gaps

The table contains **24 requirement rows**: **8** with `none` and **16** with implemented partial
coverage. #1409 named the existing repo checks for MAF-05, MAF-08, MAF-15, MAF-17, MAF-22 and MAF-24
(previously `none`). Every `none` row is listed below with the reason no repo check covers it; these are
L2 ticket candidates, **not filed tickets**:

- **MAF-01:** No repo check: semantic membership, plot/stage boundary and roof exclusion need the project plan; readback has no plot or roof classification.
- **MAF-02:** No repo check: approved-source completeness and paired NPM/VPM representation need the specification (no spec reader; T-MAF-1 identification open).
- **MAF-03:** No repo check: silhouette/minimal-detail judgement, building-only baking-clause applicability and courtyard-furniture preservation are visual judgements against the project.
- **MAF-06:** No repo check: GroundEl/glass grouping and profile-specific mesh/material composition; V012 checks only the mesh-name grammar (MAF-11), not glass classification or the texture-free glass set.
- **MAF-09:** No repo check: all-elements shared-set count and special GroundEl atlas ceiling; V006 "texture dimensions" enforces only the generic NPM ≤ 2048 px side.
- **MAF-10:** No repo check: exclusion of NPM GroundEl from relief-density grading; no NPM density check exists to exempt from (C4 open, relief units only).
- **MAF-12:** No repo check: internal material/image names and editor-to-PNG correspondence; `twinqa/naming.py` states material/texture names are not checked.
- **MAF-21:** No repo check: profile-aware cut-out and two-sided-opacity geometry validation; readback does not classify duplicated-offset planes.

Partial rows also leave work: MAF-05 hierarchy, modifiers, animation keys and collections;
MAF-08 the site-area (site minus OKS footprint) calculation; MAF-15 shader network, map semantics,
placeholders, VPM slots and padding; MAF-17 GroundGlass UV, splitting, stacking, seams and margins;
MAF-22 Ground-surface collision coverage, collision-target classification (including the ≤ 5 cm
regulatory exemption; see D298 for project practice), and manual review of Ground UCX against MAF
inside `_Ground`; MAF-24 fixture appearance, ERM glow and the Light FBX content;
MAF-13/14 embedded PNG pixel extraction and full semantics;
MAF-11 VPM word capitalization (reg p.33 §10.2); MAF-16 UV quality beyond its implemented subset; MAF-19 NPM plan-angle comparison;
MAF-23 NPM georeferencing, project-zero, survey alignment and 10 cm sinking/bottom deletion [D095];
MAF-04 the specification-size source (`agr validate` does not supply `maf_sizes`; compared only
when supplied explicitly; parts with no schedule row, e.g. Moskovsky fence positions 35/39, stay `not_run: no source`, never sized from names [D449]);
MAF-20 open/visible holes, overlap/spacing and below-Ground classification [D096], VPM `_Ground` meshes (MAF merged into Ground are not separated) and the per-MAF dimension check inside one merged GroundEl mesh.
No complete MAF L2 is claimed.
The [Maf Tools review](../../agr/inventory/ZAVOD_AND_MAX_PLUGINS_REVIEW.md#2-andrew-maf-tools-matidudim-плотность-и-упаковка--max-31)
is static prototype evidence, not a running validator or a MAF benchmark. Its MatID-to-UDIM
mapping is not a regulation rule. T-MAF-4 still needs identified user etalons from T-MAF-1;
no library identity, article, manufacturer dimensions or specification convention is invented here.

C38 records the user-decided below-Ground open-geometry interpretation [D096]. Existing C1/C19
and other decided entries retain their user attribution; open C4 remains unresolved and is not
used to impose density on NPM GroundEl.

## Follow-up verification

The supplied partial sheet already contained the p.29 §3.11 citation. Its unchanged baseline
passed **6/6** in-memory documentation checks: single table/exact columns; 24 sourced,
seven-cell rows; MAF-05 modifier source; complete 17-row gap inventory; five image-evidence
anchors; eight numeric/unit tokens matched to visually reviewed pages. There is no observed
historical RED on the supplied sheet, and none is claimed.

For the regression negative control, only `; reg p.29 §3.11` was removed from MAF-05's
source cell **in memory**, leaving the prose evidence untouched. The same six checks produced
**1 assertion failure, 5 passes**, specifically the missing modifier source. Restoring the
original string gave **6/6 GREEN**. This is a reconstructed omission, not a pre-fix revision run.
No test or tool file was added, preserving the sheet-only, documentation-only scope.

Exhaustive documentation probes: every row must have a source → blank each source cell →
**24/24** omissions rejected; every `none` row must appear in L2 gaps → remove each gap entry →
**17/17** omissions rejected; modifier attribution → remove only the p.29 citation → **1/1**
omission rejected. Numeric/unit assertions cover **8/8** tokens: 5 cm; 1 unit = 1 m; 1:1;
≤ 180 000; 1 texture set; ≤ 512×512 px; ≤ 254 characters; 512–1706 px/m. These are sheet
consistency/source checks, **not** generated meshes, image-limit validators or area L2 coverage.
The corresponding missing production probes remain in L2 gaps.

Full-suite command (run once):
`env -u MSYS_NO_PATHCONV -u MSYS2_ARG_CONV_EXCL uv run pytest -q -p no:cacheprovider --basetemp=C:/x/pi-t_3a9764bf`.
The process timed out after **400 seconds**, with progress last labelled **68%**; no final
pytest counts were produced. Final runner line: `Command timed out after 400 seconds`.
The full suite is therefore **incomplete, not GREEN**. Calibration-format/user and docs review
also remain open.

- MAF «Верона» Vatutino: ряды 2-10 приняты; материалы v006: доски `larch_light_oak_boards`, стальная рама `paint_ral7016` [D226].
