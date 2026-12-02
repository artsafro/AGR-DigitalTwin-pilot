# Autoresearch R245: where the D134 model -> UCX points over R12/R13 lie on accepted UCX etalons (C4, OBSERVE)

Pattern: new-case: docs/research/autoresearch-ucx-benchmark-r245.md - R245 OBSERVE round of the UCX benchmark night topic.

Card t_f22c7807 (standing #245), night topic 0-TEMP (Artem 2026-12-02 ~02:00). Continues R241 (C1 placeholder, PR #2199),
R242/R243 (C2 Mashi intersections, PR #2200), R244 (C3 TOW02 input role). Backlog R243 "next 2": locate the D134 >1 m
model points on accepted etalons BEFORE #2199 replaces the C1 placeholder by a measured R11-R13 finding.

## Russian summary

(filled after the measurement, see "Result")

## Contract (frozen before any measurement)

- **ONE number (topic):** count of the five UCX etalon cases (Skolkovo, Mashi, KPP1 v005, AC08 v010, TOW02 v005) whose
  benchmark status is not `pass`, median of 3 fresh Blender 5.1.2 readbacks. Arms:
  - `as_is` - unchanged `methods_metrics.ucx_check` (expected [5,5,5], C1 placeholder).
  - `cf_C1_D134` - R241 counterfactual (placeholder removed) plus a D134 finding with exactly the production R12/R13
    rule of `ucx_build.main_tolerance_report` (0.3 m below sample-min z + 6 m, 1 m above; any point over = fail).
  - `cf_C1_D134_R04` - the same, but over-limit points classed `thin_R04` (below) are not counted.
  Status merge: any fail -> fail; all pass -> pass; else open.
- **H245 (this round's cause):** on every accepted UCX etalon exercised for D134 (Skolkovo, Mashi, KPP1 v005, AC08 v010)
  all model points over R12/R13 are `thin_R04` (local material thickness <= 0.05 m, the R04 canopy/fence/railing
  limit). Confirmed if `thick` and `glass` over-points are 0 on all four in 3/3 runs; refuted if any is > 0 in 3/3;
  else inconclusive.
- **Localisation (the deliverable for Artem):** per case over-limit points by class (`thin_R04`, `glass` = non-thin on a
  `*Glass` mesh, `thick` = the rest), by zone (pedestrian / other), by distance band (lim-1, 1-2, 2-5, >5 m), and the
  top 5 connected model parts (vertex-welded islands, 0.1 mm) by over-points with bbox centre (relative to the model
  bbox min), bbox size, max distance and class mix.
- **Measurement (`locate_blender.py`, one fresh Blender process per case per run):** import FBX
  (`use_image_search=False`), world-space triangles; UCX = `UCX_*` meshes, model = every other mesh. Area-weighted
  surface samples, seed 245, target spacing 0.2 m (N = area / 0.04, capped 300 000). Distance: 0 if inside any hull
  (all face planes, outward from the hull centroid, 1e-6 m); else BVH nearest point on all UCX triangles (exact for a
  union of convex hulls). Thickness: BVH ray from the sample, offset 1e-4 m, along the reversed face normal, first hit
  of the model <= 0.05 m -> `thin_R04`; the +normal hit is recorded only as a sensitivity count.
- **Controls (frozen):**
  - Known-bad `Kbad_skolkovo_drop`: Skolkovo with its largest-volume hull removed in memory. Expected: `thick`
    over-points rise vs Skolkovo and `cf_C1_D134_R04` D134 part = fail.
  - Constructed-good `Kgood_kpp1_section_boxes`: #2188 native `section-boxes` KPP1 output (builder seats faces within
    R12/R13 by construction). Expected: `thick` over-points = 0 (direction only; it is not an Artem-accepted output).
  - TOW02 v005 has 0 hulls (R244): D134 `not_exercised`, stays fail on `UCX present`.
  - Positive trigger witness: `thin_R04` over-points > 0 on at least one accepted etalon, else the R04 arm is
    `not_exercised` and reported as not measured.
- **Keep threshold:** none - OBSERVE. Output = localisation + recommendation for the #2199 rule; no production change.
- **Budget / stop rule:** 3 runs x 7 cases (5 etalons + 2 controls) of {twinqa readback + scorer, locate}. Frozen wall
  budget 45 min for the series; on overrun the round is `inconclusive` with the exact replay command; no extra runs to
  rescue a result. One confirm round only; no second candidate this card.
- **Forbidden:** editing src/ or tools/, any validator or tolerance, accepted outputs or the inputs below (SHA-256
  checked before and after; the harness reads copies), live Max, reusing R241-R244 dumps as fresh runs, inferring
  R01/V016 acceptance or any D-decision.
- **Parity proof:** `as_is` must equal R241 [5,5,5] and the harness gating must equal `ucx_check` status (assert).
  Locate parity: the 3 runs must give identical sample count and over-point counts (fixed seed; a difference =
  readback instability, reported).

## Inputs (pinned SHA-256; private, on this PC)

| Case | Path | SHA-256 | Role |
|---|---|---|---|
| skolkovo | `C:/x/t_46c46a77/in/SM_BolshoyBulvar_64.fbx` | `aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014` | etalon |
| mashi | `C:/x/t_46c46a77/in/SM_MashiPoryvaevoj_34_001.fbx` | `52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd` | etalon |
| kpp1_v005 | `.worktrees/t_5c83c0d0/tmp/2187-native-v1/inputs/kpp1/SM_Kpp_1.fbx` | `20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398` | etalon |
| ac08_v010 | `G:/Мой диск/AGR-evidence/1016-ac08-ucx/readback/v010/SM_Nku_1.fbx` | `ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b` | etalon |
| tow02_v005 | `~/.AGR-DigitalTwin_pilot/jobs/vyatskaya-tow02/outputs/export-v005/SM_Vyatskaya_Vl_47_49_013_Main.fbx` | `ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a` | etalon (0 hulls) |
| Kgood_kpp1_section_boxes | `.worktrees/t_5c83c0d0/tmp/2187-native-v1/out/kpp1/section-boxes/SM_Kpp_1.fbx` | `bac8d7b9b2ba13defd9215f2830e73b88f72bf364517b27572a4c37222ab58e1` | constructed good |
| Kbad_skolkovo_drop | skolkovo, largest hull dropped in memory | = skolkovo | known bad |

Replay: `uv run --offline --locked python docs/research/autoresearch-ucx-benchmark-r245/run.py NEW_EMPTY_DIR`.

### Amendment before the series (one smoke run, not part of the series)

One `locate_blender.py` smoke run on a KPP1 v005 copy (harness check) gave 2 713 over-points (670 `thin_R04`, 2 043
`thick`, max 1.236 m); the largest `thick` parts sit within ~1.1 m of the model bottom (z -1.2 m). Added after it,
**diagnostic only and not frozen**: a breakdown of over-points by height against the UCX z range (`below_ucx_bottom`,
`within_ucx_z`, `above_ucx_top`) and each top part's z range above the UCX bottom. H245, the classes, the arms and
the controls are unchanged.

## Result

(filled after the measurement)
