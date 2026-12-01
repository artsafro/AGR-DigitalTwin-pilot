# R233 — Source plan dimensions as an independent real-size control (V002 gap, OBSERVE)

## Кратко для Артёма

**H233 опровергнута (OBSERVE, без PR, без изменений валидатора/пакетов).** Проверял независимый от пакета
эталон размера: габариты в плане из исходника (КПП1: углы фасадов из Revit 27,660 × 11,660 м; НКУ AC08: фасады
из DXF 6,058 × 2,438 м) против пролёта между «доминирующими» плоскостями фасадов модели, допуск max(5 см; 0,5 %).
- Ловит то, что штатный V002 пропускает: на НКУ вершины ×1,02 / ×0,98 / ×100 пойманы 6/6 (штатный V001–V007 не
  меняется: 1→1), плюс U/L/G; всего плохих ячеек поймано 18/18; ×1,003 не флагуется (граница соблюдена).
- Но **15 из 48 принятых/чистых пакетов КПП1 ложно флагуются**, в том числе сданный `1371 package-v008` и
  `1278 package-v004` (штатно 0 провалов → «было бы» 1). Причина (пост-фактум, `diag`): в линии сдачи фасады
  рельефные — 1157 мелких плоскостей по X вместо 368, ни одной доминирующей; правило «≥25 % от крупнейшей
  плоскости» ломается. Другая линия КПП1 (1230/1246/1361/1423/1609) и все 10 НКУ совпадают до 0,1 мм.
- Рекомендация: не встраивать c3. Следующий вариант (новая карточка) — огибающая по накопленной площади стен
  (квантиль), а не доминирующая плоскость; калибровать на тех же 48 + плохих ячейках.

## Protocol (frozen before any c3 value was computed)

Readiness `2026-12-01_0854`, blocker 3 (delivery package passes V001–V007 without Artem). R229 showed that the
official V002 misses every *baked* size error (vertices ×1.02 / ×100: 6/6 missed) and that an NPM↔VPM extents
comparison (c2) false-alarms 6/15 clean pairs. R229 next (1), R230 next (1) and R232 next (2) all ask for an
**independent real-size reference from the source**. Owned elsewhere and untouched: #2170 (V002 on lights-only),
#2171 (V003), #2172 (V004 split), #2173/#2001 (Sokolniki, held out — #2001 OPEN), #2177, #2181, R227 census.
No validator, tolerance, package or production change; perturbed copies only under the output dir.

**Source references (independent of the package bytes, chosen before measuring):**

| object | plan dims (m) | source |
|---|---|---|
| `Kpp_1` | 27.660 × 11.660 | `jobs/KPP1/object.json` `frames.SM_Kpp_1.fbx.derived_from`: outer facade corners at 0.000 = −0.330/27.330 × −0.330/11.330 m, read in Revit 2025 (2026-10-08) |
| `Nku_1` | 6.058 × 2.438 | `jobs/TEC26-OKS/AC08/sheet-facades.json` (DXF `ac08.dxf`, facade hatches `1-2` 6058 mm, `А-Б` 2438 mm); drawing note: 20 ft container (ГОСТ Р 53350) |

Height is **not** used (AC08 model reaches −2.047 m below 0.000; drawing height 2591 mm is the container only) —
reported as not measured. `Sakv_1` (AC09 `size_mm` provenance not a drawing) is excluded.

**Disclosure of prior knowledge:** R229 `census.json` bounding-box extents were seen before freezing (KPP1 VPM
32.111 × 8.650 × 14.868, NPM 31.898 × 8.650 × 14.512; Nku 6.0588 × 2.438 × 4.597). Bounding boxes include canopies
and stairs, which is why c3 uses dominant facade planes, not the bbox. No dominant-plane value was computed before
this protocol was committed.

**Candidate c3 (report-only, pure Python FBX parse, never wired into the validator):**

1. Render meshes = every `Mesh` Model of every main FBX member (R229 `main_fbx_members`: no `ground`, no `_light`)
   whose name does not start with `UCX_`. World point = `rot(Lcl Rotation)(v · GeometricScaling · Lcl Scaling) +
   Lcl Translation`, × `UnitScaleFactor/100` (R229 `fbx_size` convention; flat hierarchy).
2. Every polygon: Newell normal and area in world metres. Axis *a* candidate face: |n_a| ≥ 0.99.
3. Per axis, sort candidate faces by centroid coordinate; a new plane starts when the gap to the previous
   centroid > 0.003 m; plane coordinate = area-weighted mean; plane area = sum.
4. Dominant planes on axis *a* = planes with area ≥ 0.25 × the largest plane area on *a*. Span_a = max − min of the
   dominant plane coordinates.
5. Primary (orientation-free): for each choice of up axis *u* ∈ {X, Y, Z}, compare the sorted two other spans with
   the sorted source plan dims; excess_i = |span_i − src_i| − tol_i, tol_i = max(0.05 m, 0.005 · src_i). Choose the
   *u* with the smallest max excess. **Flag** when that max excess > 0. Secondary (recorded, not used for the
   decision): *u* = GlobalSettings `UpAxis`.

**Fixtures.** (a) Calibration corpus = every R221 corpus row (R227 `frozen.json`, `70f7d839`, SHA-256 per row)
named `SM_Kpp_1.zip`, `0000_Kpp_1.zip`, `SM_Nku_1.zip`, `0000_Nku_1.zip`: 48 ZIPs (46 `delivered_or_checker`,
2 `stress_copy` with texture-only mutations), all present on Drive. None was rejected by Artem for size, so every
flag is a false alarm. (b) Known-bad arms = R229 fixtures F1 (AC08 VPM), F2 (AC08 NPM), F3 (KPP1 v004 VPM), arms
copied from `G:/Мой диск/AGR-evidence/229-v002-scale-known-bad/fixtures/` (hash-checked against its
`manifest.json`) plus two new arms built here with R229 `scale_vertices` (all Geometry `Vertices`, about the
local origin):

| arm | change | expected c3 | expected official V001–V007 vs C (R229) |
|---|---|---|---|
| C, R | original / ZIP rewrite | no flag | — |
| U | `UnitScaleFactor` 100→1 | flag | caught (V002) |
| L | `Lcl Scaling` 1.02 | flag | caught (V002/V004) |
| G | `GeometricScaling` 1.02 | flag | missed |
| K2 | vertices ×1.02 | flag (long axis; Nku short axis Δ 0.049 < 0.05) | missed |
| K100 | vertices ×100 | flag | missed |
| K098 (new) | vertices ×0.98 | flag | predicted missed |
| P03 (new) | vertices ×1.003 (sub-threshold bound) | no flag | predicted unchanged |

**H233** = "c3 flags 0/48 clean corpus ZIPs and 0/9 C/R/P03 cells, and flags 18/18 U/L/G/K2/K100/K098 cells".
Confirmed if all three hold; refuted otherwise; crash or budget stop = inconclusive. No tuning of thresholds after
the first value; a changed variant needs a new card.

**Card KPI.** Fresh official `uv run --offline --locked agr validate <zip> --scene --profile <p> --json`,
3 rounds, on F1–F3 × {C, K2, K100, K098, P03}: median failing V001–V007 count per cell. "Would-be" KPI = official
count + 1 when c3 flags and V002 is not already `fail` (report only). Look invariance: no package is changed —
acceptance-sheet pixels **not measured** (not exercised); stored vertex move 0 m for C/R/U/L/G, by construction for
K arms.

**Rounds.** c3 is recomputed from freshly read, hash-verified bytes 3 times (median of 3; spread reported).
**Budget**: c3 census 1 800 s (3 rounds), official 1 200 s (45 runs; R229: 7.2 s/run). A stop = inconclusive,
series never shortened. Confirm-vs-new budget: 100 % on the one frozen candidate, 0 new candidates.
**Forbidden:** weakening a check or tolerance, editing delivered ZIPs, Sokolniki, tuning c3 after the first
value, reading stored reports instead of fresh runs.

Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r233/run.py
prepare|census|official|summarise OUT` (needs Drive `G:/Мой диск/AGR-evidence/` and the R217/R229/R227 branch
blobs; replay limited to this PC/Drive).

## Result

Measured at `a642d5da` (harness; protocol `b2cfdd5e`), Windows, `uv run --offline --locked`. c3 census 3 rounds,
31.3 s, **all values identical in 3/3 rounds**, 0 errors. Official: 45 fresh runs, 294.7 s, status `complete`,
every cell's stage vector identical 3/3.

**H233: refuted** (frozen criterion 1 fails: 15 corpus false alarms + F3 C/R/P03).

| set | n | c3 flags | note |
|---|---|---|---|
| clean corpus `Nku_1` (AC08 v006/v007/v009/checker, R217/R218 inputs) | 10 | 0 | spans 6.0588 × 2.4380, excess −0.049 m |
| clean corpus `Kpp_1` lineage 1230/1246/1361/1423/1609 + 2 #1261 stress copies | 23 | 0 | spans 27.660 × 11.660 (±0.1 mm) |
| clean corpus `Kpp_1` lineage 1255/1278/1371/1416 (incl. delivered v008, v004) | 15 | **15** | two signatures: VPM 28.584 × 0.199 (7 ZIPs), NPM 28.662 × 12.549 (8 ZIPs) |
| known-bad U/L/G/K2/K100/K098 × F1–F3 | 18 | 18 | Nku K2 excess +0.072 m (long axis), K098 +0.070 m |
| C/R/P03 × F1–F2 | 6 | 0 | P03 excess −0.031 m (sub-threshold bound holds) |
| C/R/P03 × F3 (KPP1 v004 VPM) | 3 | **3** | false alarm (same as corpus lineage) |

Official failing V001–V007, median of 3 (paired spread 0 everywhere): F1/F2 (AC08) `[1,1,1]` in every arm
(V001 fail; V002 pass even under K100); F3 (KPP1 v004) `[0,0,0]` in every arm. "Would-be" with c3: F1/F2 bad arms
1→2 (caught), C/P03 1→1; **F3 0→1 in every arm including C** — c3 would add a false failure to an accepted
delivery. Stored vertex move: 0 m for C/R/U/L/G; K arms by construction (`manifest.json` `max_stored_move_m`).
Acceptance-sheet pixels: not measured (no package changed). Height: not measured.

**Post-hoc diagnosis (`run.py diag`, after the verdict, not used for it):** the flagged KPP1 lineage has the same
wall area (X normal 420.6 m² vs 420.8 m²) but 1157 X-planes vs 368, largest 6.8 m² vs 56.6 m² — relief facades
(cassettes/joints) with no dominant plane, so the ≥ 25 % rule keeps a scattered set (X span 28.584, Z 0.199). The
clean lineage keeps flat facades at −14.985 / 12.675 (= 27.660).

**Would change (not applied):** nothing in the validator. Next variant to measure (new card, frozen first): an
area-quantile envelope — the coordinate where cumulative axis-normal wall area from each side reaches q (e.g. 5 %),
compared with the same source dims, same corpus and arms; plus a third object with drawing dims (AC09 needs a
drawing-provenance size first).

Evidence: `G:/Мой диск/AGR-evidence/233-source-plan-dims/` (125 files, `SHA256SUMS.txt`
`49e7ebe1b784d9e122907c1571bea9e60261d57afa43f92f953319da2c44c740`), `result.json`
`74e7959bcbaea963abf95e5d8b7bd09bdcf3fb92d4ceaf399b85a8364d50616b`, `manifest.json`
`da73f8f309b13f0b762954047d71ecee6dfaab9303c48fc98d142ea72f03cf03`. Replay limited (Drive + this PC).
