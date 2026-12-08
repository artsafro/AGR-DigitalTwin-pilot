# UCX — cross-cutting collision requirement index

Profiles: **VPM only**; `n/a` in NPM means no UCX requirement, not a failed check.
In scope: OKS Main and Ground surface collision, including target exclusions, hulls,
clearances, names and budget. Out of scope: render geometry, textures, lighting design,
Unreal integration and customer-specific additions to NPM.

Readiness today: OKS **L2-partial**, Ground UCX **L1 with one real case** (Vatutino Ground v015, below); the
[roadmap §4 and §7.6](../../research/capability-roadmap.md#4-coverage-matrix-upstream-main-ea7ecce) snapshot still says L0.
This sheet adds the L1 requirement index, not a skill, pattern, benchmark or L3 acceptance.
Rows are navigation/check keys, not replacement rule text. `none` means no automatic
check for the complete row today; a manual gate does not count as L2 coverage.
Job-local checks below are static code evidence, not newly executed DCC checks or
shared delivery validation. [Image verification and PR acceptance evidence](ucx-evidence/review.md).

| Requirement | reg page | NPM | VPM | How it is checked | L2 coverage | Detail in |
|---|---|---|---|---|---|---|
| R01 OKS target | reg p.36 §13.2 | n/a | Main: every OKS; existing OKS inside site if present; preserve arches, courtyards and major projections | V016 manual overlay and walkthrough; check target inventory | none | [Collision targets](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec) |
| R02 Ground target | reg p.36 §13.2 | n/a | Ground surface, especially perimeter | Compare collision to approved site surface; one real case: Vatutino Ground v015 (coverage not measured) | none | [Collision targets](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec) |
| R03 Excluded targets | reg p.36 §13.2-13.3 | n/a | MAF, lighting, vegetation: none; lighting FBX exempt | Inspect target inventory and lighting FBX separately | none | [Targets](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec), [lighting](../npm-vpm.md#vpm-lighting-fbx-architectural-light-design) |
| R04 Thin-element exception | reg p.36 §13.2 | n/a | Canopies, fences, railings <= 5 cm thick: no UCX; MAF fences and canopies: no UCX at any thickness [D298] | Measure source thickness before applying exception | none | [Collision exceptions](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec) |
| R05 Per-file collision | reg p.36 §13.3 | n/a | Own UCX in each non-lighting geometry FBX | V010 `UCX present` on the scene readback of each VPM FBX except `_Light`; target completeness stays R01-R03 | V010; tests/qa/test_scene.py::test_vpm_geometry_fbx_without_ucx_fails_r05 | [V010 implementation limits](../validation.md#implementation-status-inventory-static-audit), [implementation](../../../src/twinqa/scene.py) |
| R06 Hull geometry | reg p.36 §13.1 | n/a | Convex closed Mesh pieces without holes; a body within 1 mm of its face planes counts as convex [D436] | KPP1 convex_closed checks convexity and edge closure locally; general V010 shape remains not_run | KPP1 vpm_ucx.py:convex_closed (job-local only) | [Rule](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec), [local check](../../../jobs/KPP1/scripts/vpm_ucx.py) |
| R07 Material slots | reg p.36 §13.1 | n/a | No material slots on UCX | V010 `UCX material slots` reads the exported mesh slots back; an empty slot counts; slots missing from the readback are not_run | V010; tests/qa/test_scene.py::test_ucx_with_material_slot_fails_r07 | [Collision hull contract](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec), [implementation](../../../src/twinqa/scene.py) |
| R08 Collision names | reg p.34 §4.2 | n/a | UCX_SM_{Address}_{Main\|Ground}_{001..999} | V012 scene readback: every `UCX_` mesh against the mask with the Address from the FBX stem, index exactly three digits 001..999, <= 254 characters, A-Z a-z 0-9 _; Address not derivable from the FBX name -> review | V012 "UCX names" — `scene_findings` via twinqa/naming.py; tests/qa/test_mesh_names.py | [VPM names](../geometry.md#naming---vpm-reg-p33-36), [grammar](../../../src/twinqa/naming.py), [tests](../../../tests/qa/test_mesh_names.py) |
| R09 Mutual intersections | reg p.36 §13.4 | n/a | Pieces must not intersect | V010 scene readback: SAT runs only on closed convex non-degenerate hulls, numerical epsilon 0.01 mm (float32); nesting counts as overlap; unsupported neighbour pairs are reported as "UCX intersections coverage" not_run and never hide a proven overlap; touch is not an intersection; job-local KPP1/PSU275 checks are prior art | V010: scene_findings "UCX intersections"; tests/qa/test_scene.py | [Rule](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec), [KPP1](../../../jobs/KPP1/scripts/vpm_ucx.py), [PSU275](../../../jobs/PSU275/scripts/vpm_ucx.py) |
| R10 Collision-piece gap | reg p.36 §13.4; [D098] | n/a | 2 mm - 1 cm inclusive, project rule; regulation's 0.02-1 cm treated as a typo; confirmed 2026-11-27 with the [D339] band report, Codex 0.2 mm / 6 mm not adopted [D437] | V010 advisory "UCX piece gap (advisory)": review for touch, < 2 mm or 1 cm - 10 cm neighbour gaps, never fail | V010 advisory: scene_findings; tests/qa/test_scene.py | [C15 / D098](../conflicts.md#a-inside-the-regulation), [decision](../../decisions.md), [ADR-0002 §3 (historical)](../../agr/decisions/ADR-0002-source-discrepancies.md#3-зазор-ucx--рекомендация) |
| R11 Ground deviation | reg p.36 §13.5 | n/a | <= 10 cm model surface -> UCX, especially perimeter, one-sided [D134] (confirmed [D434]) | V016 manual one-sided surface overlay and maximum model -> UCX deviation by target | none | [Shape tolerances](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec) |
| R12 Pedestrian-zone deviation | reg p.36 §13.5 | n/a | <= 30 cm model surface -> UCX at pedestrian-reachable lower OKS floors, stylobates and bridge/platform approaches [D134] | V016 manual one-sided height-zone overlay and walkthrough | none | [Shape tolerances](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec), [V016](../validation.md#implementation-status-inventory-static-audit) |
| R13 Other OKS deviation | reg p.36 §13.5 | n/a | <= 1 m model surface -> UCX elsewhere on OKS [D134] | V016 manual one-sided overlay outside pedestrian zones | none | [Shape tolerances](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec) |
| R14 Entrance stairs | reg p.36 §13.6 | n/a | Truncated-pyramid collision shape only; a sloped body per flight with railing shells (Codex K27) is not a separate accepted form [D435] | Inspect stairs against source; job simplifications do not waive this rule | none | [Stair collision](../geometry.md#collision--ucx-vpm-only-npm-has-none-unless-customer-spec) |
| R15 Triangle budget | reg p.36-37 §13.7-13.8; [D012] | n/a | n < 50,000: 15,000; otherwise min(ceil(n * 0.05), 100,000); n excludes UCX. May be exceeded when the form needs it; the file fits by raising render-mesh triangles (subdivide, `dt_ai.ops.densify`) [D433] | V010 with scene readback, UCX present; C3, decided by the user, overrides historical ADR open status | V010; tests/qa/test_scene.py::test_ucx_budget_is_checker_formula_conflict_3 | [C3 / D012](../conflicts.md#a-inside-the-regulation), [ADR-0002 §2 (historical)](../../agr/decisions/ADR-0002-source-discrepancies.md#2-лимит-ucx--открыто), [implementation](../../../src/twinqa/scene.py) |
| R16 Applied transforms | reg p.29 §3.18 | n/a | Apply/reset transforms including UCX | V004 scene readback checks rotations and scale of all meshes | V004: scene_findings | [Transforms](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [implementation limits](../validation.md#implementation-status-inventory-static-audit) |
| R17 UCX pivot exemption | reg p.33 §9.4; [D018] | n/a | Collision pivot placement is free; exempt from shared-pivot check | V013 excludes UCX when checking shared origins | V013; tests/qa/test_scene.py::test_origin_at_zero_and_ucx_exempt_from_shared_pivot | [Pivot decision](../conflicts.md#b-regulation-vs-local-yaml--docs), [test](../../../tests/qa/test_scene.py) |
| R18 Export triangulation | reg p.29 §3.17 | n/a | Triangulated collision meshes in exported FBX | V003 scene readback includes UCX polygon degrees | V003: scene_findings | [Export geometry](../geometry.md#regulation-geometry-rules-both-profiles-unless-noted), [implementation](../../../src/twinqa/scene.py) |

R11-R13 are one-sided [D134] (user 2026-10-19, #166): measure from the model surface to UCX;
exposed UCX farther from the model is not a tolerance failure. Reverse distance and footprint
overhang remain diagnostics, not pass/fail gates. This does not waive R01/R02 target coverage
or preservation of arches, courtyards and functional voids.

K3's +11.1 m typical-floor collision v004 is accepted [D478] (three pieces, 416 triangles).
The decision does not extend to V016 or the rest of the building.

For a typical OKS floor band [D477] refines [D440]: propose one closed convex hull first, and split only
to preserve functional voids or to keep the hull within the floor envelope's zone limit, using as few
pieces as possible. This is not a default-method change for arbitrary `Main` buildings. On the FBX
readback, report uncovered render-surface area, overshoot p95 and maximum per piece, the differences
against the scene, and all [D339] gap bands. Overshoot guides the design but does not turn [D134]
into a two-sided delivery rule. Check every `UCX_<name>_<index>` against the exact render object
name in the readback. These collision pieces are not the render capsules behind glass.

The sampled OKS scorer drops only points strictly below the local facade ground [D444]. It
applies the existing 6 m pedestrian proxy relative to that ground, not the project zero or the
model bottom [D445]. Supply `facade_ground_z_m=<world metres>` to `agr ucx … Main` for a verified
flat datum; the scorer API accepts one local ground elevation per sample on varying grade. Where
ground evidence is absent, the UCX bottom can only screen underground points; it cannot assign a
height zone. The unfiltered build maximum remains a separate diagnostic, not an R12/R13 verdict.

## Command

`agr ucx MODEL OUT Main|Ground [key=value ...] [--blender EXE] [--gap-m M]` (#1404, [D330]): one command for a
VPM body and for Ground. It builds with `ucx_build` (Blender driver `tools/blender/ucx_build.py`, options unchanged),
reads the written FBX back in a fresh Blender process, measures every pair with `ucx10_core.plan` (the AGR Tools
`ucx.gap` core: a pair under the gap fails; the fix is `ucx.gap` in Max on an export copy) and runs V010. It never
overwrites OUT or its reports and never writes the model. Gap bands [D339] (#1607, observe week): `ucx10_core.pair_census`
measures EVERY pair of UCX pieces, same-family and cross-family (AABB pre-filter at `REACH_M` = 1 m), and the report
`steps.gap_check` carries `gap_bands` (counts per scope: overlap / lt_2mm / 2_10mm / 10_100mm / 100mm_1m / gt_1m),
`gap_pairs` (every pair within 1 m with its SAT gap), `warnings` (cross-family pairs under the gap,
`ucx_cross_family_gap`) and `gap_not_measured`. A band never fails the command; only the same-family rule above does.
A plane cut that yields an open hull is the finding `ucx_cut_failed`, never a crash. Etalon readbacks (KPP1, Skolkovo,
Mashi; `G:/Мой диск/AGR-evidence/1607-ucx-gap-bands/`, SHA256SUMS.txt): same-family 2-10 mm / 10-100 mm / 100 mm-1 m =
KPP1 48/1/6, Skolkovo 496/52/501; Mashi keeps exactly 8 overlaps. Parity: Vatutino Ground v014 rebuilt by the command has
the delivered UCX geometry (715/715 pieces, 8 788 triangles, max vertex deviation 0 m).

For `Main`, `steps.passages` is an OBSERVE metric on the exported FBX (#2052). In horizontal sections
every 0.5 m through the first 5 m above the render mesh minimum Z, a sampled cell is a passage candidate
when render geometry covers it from above and at least one pair of opposite horizontal rays is clear.
Face-connected cells across sections make one candidate passage, with estimated total and UCX-blocked
volumes in m³ and their ratio. The occupied volume uses the union of UCX shells (odd crossings
per shell, even when several shells share an object, so overlapping shells of one object are not
cancelled by parity). Before sampling, the observation checks that each UCX mesh has finite,
non-degenerate, non-duplicate triangles with two triangles per edge, matching exactly coincident
vertices without snapping gaps closed; shells are then the edge-connected parts of each object.
This is a closure prerequisite, not a convexity or self-intersection check.
If a mesh fails it, `steps.passages` is `not_measured` with names and reasons in `rejected_ucx` and
no volume estimates, not a measured zero. Sampling may miss curved or narrow passages or count
openings in incomplete render walls; it is not a walkthrough or a delivery gate. FBX readback
also records `body_count` for each UCX object; V010 reports
multiple disconnected shells as advisory `review` because Unreal may build one hull over them.
The existing V010 shape check is independent and unchanged.

`agr ucx FBX REPORT.json Main|Ground --simplify-report` (#2097, OBSERVE, [research](../../research/ucx-skill-pack-codex-2097.md)):
the two simplification passes of the Codex skill pack on an existing FBX (render mesh + UCX).
Exact clipping of full source triangles by each convex body (control margin 10 mm) lists `delete` (no coverage, or
zero unique coverage, deleted one at a time), `absorb_rebuild` (`merge` across a seam, `plane_shift` of a neighbour
face <= 0.30 m Main / 0.10 m Ground) and `keep` with the measured reason, plus the ported checks of
`twinqa.geometry.ucx_seams` (seam gap over the whole facing face, source surface showing through an open seam,
winding, slivers). A hypothesis list for a rebuild, not a gate. `source_meshes` lists the render meshes in
the supplied FBX; the report warns that coverage excludes other files, including a separate OKS Glass FBX.
Check those meshes before acting on the candidates. If there are no render triangles, the CLI writes
`status: not_measured` with no delete or rebuild candidates and exits 2 (#2108).

`agr ucx MODEL OUT Main --resolve [--gap-m M]` (#1540): MODEL already holds its UCX (a delivered archive). The
Blender driver `tools/blender/ucx_resolve.py` runs `ucx10_core.resolve`: every pair of UCX pieces under the gap
(any family; default 3 mm, [D098] band) gets its SMALLER convex piece cut by the plane of one face of the larger
piece moved out by the gap (the plane that removes the least volume and leaves >= 2 cm); a convex piece cut by a
plane stays closed and convex, pieces only shrink, so a resolved pair stays resolved. A pair no face plane can
resolve (nested) is ambiguous and not cut; a non-convex input piece is reported, not touched. The report
`OUT.ucx_resolve.json` lists per pair the plane, gap before/after and volume removed, the [D012] file budget and
the model -> UCX distance [D134] before/after (only for a whole set of closed convex pieces: a set with an open or
non-convex piece reports the distance and `within_D134` / `D134_not_worse` as null and names the piece in
`D134_unmeasured`, #2186); steps readback / gap check / V010 then run on OUT. Method source:
retro of elv-tc-vpm v008 (`docs/cases.md`).

Budget and convexity [D433] [D436] (#2050): the [D012] budget is a reported number, never a refusal. The builder,
the resolve driver and the command write `budget_D012` / `budget_line` ("over D012 budget by N tris, allowed by
[D433] when form needs it" or "within D012 budget (u / limit tris)") and `agr ucx` prints it as `AGR_UCX budget:`;
an over-budget file does not fail any step (in `agr ucx` the V010 "UCX triangle budget" finding is that line; the
delivery validator keeps it until the render mesh is raised). Main method [D440] (#2115): `method=section-boxes`
(default; level sections, faces seated on the main wall / roof plane so protrusions stand out of the collision by
at most R12 0.3 m / R13 1 m [D441], `seat=none` disables the seating) or `method=kernel-boxes` (voxel boxes, strict
budget). Check the job's mandatory passages (R01) before relying on the default. No triangle ceiling triggers a
fallback: `budget_D012.ratio_to_D012` is reported [D442]. Builder option `budget=fit|form` (kernel-boxes): `fit` (default) grows the cell
toward the budget and keeps the coarsest attempt when none fits; `form` keeps the given cell. Only the 999-piece cap
refuses. The gap check and V010 count a body within 1 mm of its face planes as convex; the frozen AGR Tools core
[D393] keeps 0.1 mm, so `agr ucx` measures such a body's gaps on the hull of its vertices and lists it in
`steps.gap_check.convex_within_D436`.

Codex reference cases (ACCEPTED-BY-CODEX, #2042/#2050): 02 Garibaldi K2, 10 Polyani, 06 Geo_019 slope, 07 + 08
Geo_004 arches are `held_out` entries `ucx-codex-*` of the trainer bank (`docs/trainer/etalons.json`); scenes in
`G:/Мой диск/AGR-evidence/ucx-etalons-codex/` + `SHA256SUMS.txt`, each with its caveat (research
`docs/research/ucx-cases-codex-2042.md`, branch `research/issue-2042-ucx-cases-codex`).

### Insert a local Main passage (#2051)

This explicit Blender operation is separate from `agr ucx` build, gap resolution and the sampled passage observation.
Use it on a source-bound working copy, with a **convex clearance solid** covering the full opening from entry to exit
(an arch profile can have sloped or faceted sides). No opening, floor or world placement is inferred by the driver.

```bash
blender --background --factory-startup --disable-autoexec --python-exit-code 1 \
  --python tools/blender/ucx_cut_passage.py -- SOURCE.blend SPEC.json NEW.blend
```

The JSON inputs are `source_sha256`, `frozen_objects` (explicit scene names), `name_prefix` (`UCX_<target>_Main_`),
`clearance` (`verts`, `tris`), optional `fill` (closed convex frame cells with unique `handle`, `verts`, `tris`),
optional `partitions`, optional `exclude_objects` (named UCX authoring/reference inputs to omit from this copy), and
optional `gap_m` (default 0.004 m, target between 0.002 and 0.010 m [D098]). Coordinates are world metres; use a Blender
scene with `scale_length=1`. All conventionally named UCX objects must be in the declared scope. An input body is an
indexed loose part; its ID is `<object>/<first loop-triangle index>`. `partitions` maps a nonconvex blocking body ID to
lists of triangle triples on that body's original indices after local reindexing in ascending source-index order.
Interior faces must cancel in opposite directions and convex cells must not overlap; the oriented boundary is checked.

Only frozen bodies occupying the clearance volume are eligible for replacement. Cut the clearance from those convex
cells and optional frame cells; clip generated pieces against retained bodies and earlier generated pieces, never
shifting or trimming unrelated frozen bodies. Use a conservative enclosing proxy for a retained nonconvex body.
Verify the complete clearance volume and all pairs involving generated cells after quantization, before publishing.
The gap is a certified lower bound, not closest-surface distance. The numerical construction margin is 0.1 mm;
geometry not representable within the storage precision bound is refused. `NEW.passage.json` binds input, recipe and
output SHA-256, maps replaced IDs to new object names and records retained triangle fingerprints, scoped pair metrics,
triangle delta inputs and per-source hull volumes. Generated slivers below the shared UCX minimum volume are counted
and omitted. The driver writes both files only at new paths; it does not overwrite the source.

The 07/08 recipe and fresh Blender readback are reproducible with `tests/blender/run_ucx_passage_2051.py`: pass
`07|08 SOURCE.blend NEW_SPEC.json` after the Blender `--` to derive the recipe, then pass
`07|08 SOURCE.blend SPEC.json OUTPUT.blend NEW_COMPARISON.json` to compare. The native fixture uses only hash-pinned
copies and reads `UCX_ADD` jamb edges, minimum elevation and depth extrema; its working frame cells close only the
bottom circuits. Reference additions and unchanged-base defects are reported separately. This is not a render-surface
deviation check, whole-file V010/V016 pass, or an Unreal walkthrough. Complex nonconvex apertures and input scenes with
ambiguous loose-part boundaries need separate authoring rather than automatic hull inflation.

## Current limitations

[Pipeline stage #10](../../pipeline.md) is "partial" (UCX shipped inside accepted KPP1, PSU275, ELV TC and Vatutino Ground v015 models; no package passed): the shared builder
[`ucx_build.py`](../../../src/dt_ai/geometry/ucx_build.py) (Blender driver `tools/blender/ucx_build.py`,
#166) builds Main and Ground UCX from an accepted mesh; its Main output was measured on four etalon meshes
(PR evidence), Ground only on synthetic surfaces. The builder's own deviation figures are construction
self-measurements, not an L2 check of an arbitrary delivery, so R11-R13 coverage above stays `none`.
[KPP1](../../../jobs/KPP1/scripts/vpm_ucx.py) and [PSU275](../../../jobs/PSU275/scripts/vpm_ucx.py)
keep their job-local scripts (not re-delivered; [D330] lists them as superseded). PSU275 explicitly omits
stair collision and fills parapet wells: script existence is not blanket compliance.
V010 checks UCX presence per non-lighting VPM FBX, material slots, triangle budget, mutual intersections and
closed convex shape. The coverage/offset finding names the missing V016 overlay evidence; a benchmark pass on
the automated subset is not a V016 pass. The recorded Mashi delivery exception [D446] applies only to the
benchmark, on its exact FBX digest and eight measured R09 pairs; V010 still reports the failure. The Codex reference cases above are unscored held-out keys. TOW02 export-v005 is not a UCX etalon; it stays a missing-UCX negative example [D451].

## Ground UCX case: Vatutino Ground v015

VPM Ground v015 was accepted by the user with its UCX on 2026-11-04 [D193] (PR #906; `docs/cases.md`). Blender audit of
the delivered VPM: 727 pieces, 8,904 triangles (R15 limit 15,000 for 46,479 model triangles), 0 mutual overlaps (R09),
minimum gap 3.99 mm (inside the R10 band) — `jobs/VATUTINO-SITE/ground-v015-route-a-session-20261104.md`, "UCX, placement,
review render". v014 UCX came from the shared `tools/blender/ucx_build.py` + `ucx_audit.py` (715 pieces,
`ground-build-v014.md`); the v015 session report does not name its builder run. Not measured on v015: R02 coverage and
R11 model -> UCX deviation (<= 10 cm), so their L2 coverage stays `none`. The acceptance is a review acceptance, not
a SINTEZ pass.
C3 is decided by the user [D012]; C15 is decided by the user [D098]: 2 mm - 1 cm
inclusive is the project gap rule. V010 reports the gap as advisory review (never fail);
neighbours are pieces within 10 cm.

## L2 gaps

These are follow-up L2 ticket inputs, not newly filed issues. Job-local partial coverage
in R06 still needs shared readback and an etalon benchmark (T-UCX-2 / T-UCX-3).

- R01: Target completeness, arches/courtyards and passage preservation.
- R02: Ground surface target generation and coverage; real case Vatutino Ground v015 exists (accepted 2026-11-04), coverage not measured.
- R03: Exclusion audit for MAF, vegetation and lighting.
- R04: Thickness-based exception classification.
- R11: Ground maximum deviation and perimeter coverage.
- R12: Pedestrian-zone classification and maximum deviation.
- R13: Remaining OKS maximum deviation.
- R14: Entrance-stair collision shape.
