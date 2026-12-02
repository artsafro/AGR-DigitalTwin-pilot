# Autoresearch R245: where the D134 model -> UCX points over R12/R13 lie on accepted UCX etalons (C4, OBSERVE)

Pattern: new-case: docs/research/autoresearch-ucx-benchmark-r245.md - R245 OBSERVE round of the UCX benchmark night topic.

Card t_f22c7807 (standing #245), night topic 0-TEMP (Artem 2026-12-02 ~02:00). Continues R241 (C1 placeholder, PR #2199),
R242/R243 (C2 Mashi intersections, PR #2200), R244 (C3 TOW02 input role). Backlog R243 "next 2": locate the D134 >1 m
model points on accepted etalons BEFORE #2199 replaces the C1 placeholder by a measured R11-R13 finding.

## Russian summary

**Гипотеза H245 опровергнута (3/3).** Если заменить заглушку C1 честной проверкой D134 (R12 0,3 м в пешеходной зоне,
R13 1 м выше, как в `ucx_build.main_tolerance_report`), все четыре принятых эталона с коллизиями получают `fail`
по D134 - и даже если не считать тонкие элементы ≤ 5 см (исключение R04: козырьки, ограждения, перила). Число
не-`pass` эталонов: как есть [5,5,5], C1→D134 [5,5,5], C1→D134 без тонких [5,5,5]; медиана 5 во всех трёх вариантах.

Где лежат точки модели дальше допуска (толстые, не R04):
- **AC08 v010**: все 736 точек - **ниже низа коллизии** (UCX с z −0,04 м, модель до −2,05 м): подземная часть
  НКУ без коллизии, до 2,0 м.
- **KPP1 v005**: 2 038 из 2 043 толстых точек - **ниже отметки 0** (цоколь/фундамент от −1,2 до −0,1 м, 14×2,6 м,
  9,6×7,2 м, 1,2×6,6 м), отступ 0,3-1,2 м при допуске R12 0,3 м.
- **Mashi**: 326 толстых (+8 стекло): столб/объём 2,3×2,3×6,3 м у основания (до 0,99 м, пешеходная зона) и плиты
  5,9×6,8×0,05 м на 11,5-12,5 м (балконы?) до 4,96 м от коллизии; 142 толстые точки ниже отметки 0.
- **Skolkovo**: 90 % превышений - тонкие (крыша/свесы 1,6 см на 17,3 м до 1,17 м; максимум 9,70 м - тонкий
  элемент); 143 толстые точки до 1,39 м.
- **TOW02 v005**: коллизий нет - D134 не проверялся (`not_exercised`).

Контроли: собранный `section-boxes` KPP1 - 0 точек сверх допуска (pass); Skolkovo без самого большого корпуса
(3 007 м³) - толстых точек 143 → 12 312 (fail). Правило различает хорошее и плохое, но принятые эталоны Артёма
оно бракует. **Вывод для #2199:** замена заглушки на «fail при D134 > допуска» сделает Skolkovo, KPP1 и AC08 из
`open` в `fail`; сначала нужен ответ Артёма: (1) нужна ли коллизия под землёй / ниже отметки 0 (AC08, KPP1);
(2) считаются ли балконные плиты Mashi и тонкие свесы Skolkovo допустимыми (R04/D441) или это недоделка эталона.
Пост-фактум (не результат): если не считать точки ниже z = 0, AC08 проходит D134, остальные - нет (счёт был бы 4).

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

Series at `976a3155fa35370e88967f4cdf4db5d0d221fe3c` (harness) on Blender 5.1.2: 3 runs x 7 cases, 355.7 s wall
(budget 2 700 s, no stop), all seven input digests unchanged after. Receipt
`docs/research/autoresearch-ucx-benchmark-r245/receipt.json` (Git blob LF SHA-256
`f9b683e21b75cb547d40b17d4a02b84dd58e06bdc9df651d756d460b3b06e120`; original CRLF
`b6d74d17c6e2a7c020d04144e07ac2e5dfeb2906593b8abd8d35c0a36a0ae895`). Evidence (receipt, 21 locate JSONs, log,
post-hoc JSONs): `G:/Мой диск/AGR-evidence/245-ucx-d134-locate/`, `SHA256SUMS.txt` SHA-256
`9aad262c50b37657e4216c7e9c3efec835c0ef8cc096ca7bdb7e1e85c842f2e6` (27 files).

**ONE number** (5 etalons, not `pass`): `as_is` [5,5,5], `cf_C1_D134` [5,5,5], `cf_C1_D134_R04` [5,5,5]; median 5.
Parity: `as_is` = R241 [5,5,5]; harness gating = `ucx_check` (assert held); locate outputs identical in 3/3 runs for
every case (fixed seed, fresh readback).

**H245: refuted 3/3** - `thick` over-points > 0 on all four exercised accepted etalons.

| Case | Samples | Max m (ped / other) | Over | thin_R04 | glass | thick | thick below UCX bottom | thick below z = 0 (post-hoc) | cf_C1_D134 / _R04 |
|---|---|---|---|---|---|---|---|---|---|
| skolkovo | 300 000 | 1.215 / 9.699 | 1 428 | 1 285 | 0 | 143 (max 1.387) | 0 | 0 | fail / fail |
| mashi | 300 000 | 0.985 / 5.430 | 1 089 | 755 | 8 | 326 (max 4.944) | 0 | 142 | fail / fail |
| kpp1_v005 | 49 185 | 1.226 / 1.236 | 2 713 | 670 | 0 | 2 043 (max 1.226) | 0 | 2 038 | fail / fail |
| ac08_v010 | 2 438 | 2.006 / - | 736 | 0 | 0 | 736 (max 2.006) | 736 | 736 | fail / fail |
| tow02_v005 | not_exercised (0 hulls) | - | - | - | - | - | - | - | fail (`UCX present`) |
| Kgood_kpp1_section_boxes | 49 185 | 0.222 / 0.596 | 0 | 0 | 0 | 0 | 0 | not measured | pass / pass |
| Kbad_skolkovo_drop | 300 000 | 3.255 / 9.699 | 13 915 | 1 421 | 182 | 12 312 (max 3.276) | 0 | not measured | scorer not measured |

Largest over-limit parts (vertex-welded islands, run 1; full list per run in the receipt):
- AC08: one part 6.06 x 2.44 x 4.60 m, z -2.01..+2.59 m above the UCX bottom, all 736 over-points below the UCX
  bottom (-0.04 m) - the buried part of the structure has no collision.
- KPP1: parts 14.0 x 2.55 x 1.09, 9.6 x 7.15 x 1.06, 1.2 x 6.55 x 1.09, 1.2 x 4.25 x 0.97 m, all from the model
  bottom (-1.2 m) up to ~-0.1 m: plinth / foundation below the zero level, 0.3-1.2 m outside the UCX (R12 zone).
- Mashi: a 2.26 x 2.26 x 6.32 m part from the model bottom (144 thick, max 0.985 m, pedestrian zone); three
  5.91 x 6.78 x 0.05 m slabs at 11.5-12.5 m above the UCX bottom up to 4.96 m out (mixed thin/thick at the 5 cm edge).
- Skolkovo: the top parts are thin sheets (1.6 cm) at 17.3 m, 31.7 x 39.6 m and 19.1 x 23.7 m, up to 1.17 m out
  (roof cover / eaves); the 9.70 m maximum is a thin element.

Controls: positive trigger witness held (`thin_R04` fires on Skolkovo, Mashi, KPP1). Constructed-good KPP1
`section-boxes` 0 over-points (direction as frozen). Known-bad Skolkovo minus `UCX_SM_BolshoyBulvar_64_Main_174`
(3 006.9 m3): thick 143 -> 12 312, D134 fail (direction as frozen). Sensitivity (+normal thin hit not on -normal):
Skolkovo 5, Kbad 29, others 0.

Post-hoc, exploratory (not a result, not frozen): one extra locate run per etalon at
`066424c83523776e23789e5944aa4a3300433518` added only `over_below_z0`; every other field equal to series run 1
(parity True x4). Thick over-points below z = 0: Skolkovo 0, Mashi 142, KPP1 2 038, AC08 736. A below-zero exemption
would leave AC08 D134 clean (would-be count 4); it needs Artem's decision and its own frozen round (H246).

## Recommendation (OBSERVE)

1. Do not merge a C1 replacement that fails on any model point over R12/R13 (#2199 next step): on the measured
   inputs it turns Skolkovo, KPP1 and AC08 from `open` to `fail`; R04 thin exclusion alone does not change that.
2. Questions for Artem before any D134 finding in V010: (a) are below-grade surfaces (under z = 0 / the UCX bottom:
   AC08 buried part, KPP1 plinth) outside R12/R13? (b) is the pedestrian-zone anchor the model bottom (current
   `main_tolerance_report`, -1.2 / -2.05 / -5.06 m) or the ground level? (c) are Mashi's 5 cm balcony slabs 5 m out
   and the column at the base accepted as R04 / D441 or etalon defects?
3. Until answered, a D134 finding should be `review` with the per-part list (this harness), never `pass`/`fail`.
