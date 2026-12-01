# R233 — Source plan dimensions as an independent real-size control (V002 gap, OBSERVE)

## Кратко для Артёма

(заполняется после измерения, см. «Result»)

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

(after measurement)
