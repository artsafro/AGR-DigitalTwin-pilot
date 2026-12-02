# R242 — Mashi mutual intersections (OBSERVE)

## Результат

**C2 подтверждена.** В доставленном FBX Mashi восемь пар UCX действительно проникают друг в друга, а не касаются на границе точности. Blender 5.1.2 прочитал копии заново в каждой из трёх серий: те же восемь пар, глубина SAT **2,274–260,111 мм** при неизменном пороге **0,01 мм**. Для каждой пары независимое построение выпуклых оболочек по исходным вершинам FBX-readback нашло общую внутреннюю точку; минимальный отступ такой точки от обеих оболочек — **1,136 мм**. Это доказывает объёмное пересечение на прочитанных данных, но не объясняет, на каком шаге исходного моделирования оно возникло.

**Метрика бенчмарка: 5 из 5 не `pass`**, медиана 5, ряды `[5,5,5]` до и при трассировке; парные дельты `[0,0,0]`, полный результат scorer совпал в 15/15 сравнений. Проверки, допуски и поставки не менялись. Mashi следует оставлять отрицательным контролем R09, даже если он принят как поставка. Его `fail` не снимается решением проблемы C1 (`coverage and offsets: not_run`), которую отдельно исследует #2199.

## Evidence

| Case | Benchmark, all three repeats | Non-pass gating reasons | SAT pair evaluation |
|---|---|---|---|
| Skolkovo | `open` | Coverage and offsets `not_run` (C1) | 1,925 tested, 0 overlaps; min signed SAT +0.654 mm |
| KPP1 v005 | `open` | Coverage and offsets `not_run` (C1) | 50 tested, 0 overlaps; min signed SAT +2.000 mm |
| AC08 v010 | `open` | Coverage and offsets `not_run` (C1) | One UCX piece; pair diagnostic not exercised |
| Mashi | `fail` | Intersections `fail` (C2), coverage and offsets `not_run` (C1) | 617 tested, 8 overlaps |
| TOW02 export-v005 | `fail` | UCX present `fail`: no UCX in this FBX | No UCX; pair diagnostic not exercised |

The stable Mashi pairs (suffixes of `UCX_SM_MashiPoryvaevoj_34_001_Main_*`), with SAT penetration and the independent interior clearance in millimetres:

| Pair | Penetration | Interior clearance |
|---|---:|---:|
| 002–016 | 43.160 | 14.256 |
| 004–008 | 2.274 | 1.136 |
| 004–017 | 43.523 | 11.042 |
| 004–138 | 46.528 | 11.459 |
| 006–016 | 44.663 | 17.030 |
| 006–017 | 44.545 | 15.422 |
| 021–138 | 47.998 | 12.342 |
| 106–110 | 260.111 | 26.022 |

- Clean native controls: Skolkovo and KPP1 exercised real neighbouring pairs and had 0 overlaps in all 3 runs. Known-bad native positive: Mashi reproduced the historical 8 intersections; its pair IDs, signed-depth magnitudes and independent witnesses were identical in all 3 runs.
- Injected scorer controls: +4 mm / exact touch / −2.3 mm → R09 `pass` / `pass` / `fail`, all three exercised. Common interior found only for the penetrating control (1.15 mm clearance). Touch remains a separate advisory, not a failure.
- Not measured: live Max readback; original source or authoring cause; `agr ucx` build/resolve output; R01, R11–R13 and passages. The half-space witness corroborates convex envelope overlap at the FBX readback, not delivery acceptance.
- Replay: `uv run --offline python docs/research/autoresearch-ucx-benchmark-r242.py NEW_EMPTY_DIR` at measured revision `e72433683a0f1a2af4c66080cdf2a9cc762b9893`, Blender 5.1.2 / NumPy 2.5.3, 435.74 s wall, exit 0. Receipt: `docs/research/autoresearch-ucx-benchmark-r242.json` (LF-normalized). The original Windows receipt SHA-256 is `8a142b1d124ccffc4d30dd8c72020e9d22462dee2ea6439fa5fab7a15e9501d5`. Native inputs are private; the command checks all 5 SHA-256 pins and verified originals and copies unchanged (5/5 each).
- Next: separately test `agr ucx --resolve` on a new Mashi copy, measuring the exact eight pairs, closure/convexity and model→UCX deviation before/after; do not keep a geometry repair without unchanged acceptance gates. For TOW02, search for a source-bound delivered VPM Main with UCX; until then keep the current input as a missing-UCX negative control, not a positive collision etalon. Do not duplicate #2199 or the completed #2187/#2188 harness reliability work.

## Frozen contract

- C2: Mashi's benchmark `fail` is explained by volumetric intersections in the delivered FBX, not float32-scale contact. Prior positive trigger: the same hash in `ucx-etalon-analysis.md` (§ Mashi: 8 overlaps, including 106×110). Negative/known-good for R09: accepted Skolkovo (prior 0 overlaps, real neighbouring pairs); KPP1 is a second clean control. Acceptance of a delivery is not a label for each R09 pair.
- Metric: median of three fresh runs of the count of not-`pass` among the same five pinned R241 cohort rows (including TOW02 for comparability, despite no UCX). Record each row's real benchmark result and non-pass reason class; expected counts `[5,5,5]`. R241 C1 counterfactual is historical only, not reapplied. Production baseline and traced arm run on the same fresh native readback, with exact result parity and paired spread recorded. The wrapped SAT returns the original number, unchanged. No status is promoted in either arm.
- Replay: `uv run --offline python docs/research/autoresearch-ucx-benchmark-r242.py NEW_EMPTY_DIR` from this branch with Blender 5.1.2. Fixture: the exact R241 native copies (hashes in the script; preflight entire manifest; verify sources and own copies again afterward). Private mounted files, replay limited to a host with the hash-identical FBXs. Native readback is fresh every time; no rescore of sealed JSON is a native repeat.
- Independent corroboration of each Mashi V010 failing pair: solve combined convex face half-spaces from **raw** imported vertices (no production weld or SAT axes), find a common point with inward margin > 0.01 mm against every plane. Compute bounds and report unrounded SAT depth separately; interior clearance is not penetration depth. For positive native observations expect exactly 8 distinct pairs at > 1 mm SAT penetration, consistent across all three runs, with strict interior witnesses for each. Refute the claimed cause if demonstrated contact/near-boundary results contradict it; incomplete series or failed calibration/parity is inconclusive. Keep the recommendation only if every gate holds.
- Injected controls (R09 scorer seam, not native imports): two exact cubes with +4 mm gap, zero touch, and −2.3 mm overlap. All three exercise SAT; expect pass/pass/fail and observed signed SAT respectively >0, 0 within ±0.01 mm, <−0.01 mm; independent common point must clear epsilon only for the −2.3 mm control. Skolkovo must exercise >=1 SAT pair and produce 0 overlap, Mashi must fail in all three. Untouched or unavailable evidence is not measured, not a pass.
- Budget: one confirmation round only (3 paired runs × 5 fresh inputs + three cheap injected controls), zero new geometry or tolerance candidates, 15 minutes wall from launch. Stop before launching a fresh case after the budget; bound each native readback to the lesser of its supported timeout and remaining budget; no shortened series may yield confirmation. If incomplete, retain the partial receipt and publish the unchanged full replay command.
- Forbidden: edits to production logic/checks/tolerances, model edits/re-exports, accepted output writes, live Max, using artifacts from a sibling as a substitute for fresh runs, or claiming `agr ucx` builder/Max-native/coverage or passage acceptance. Result concerns benchmark scoring of delivered FBX. No geometry repair is kept or applied.
