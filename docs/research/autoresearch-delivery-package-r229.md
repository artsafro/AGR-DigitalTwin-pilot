# R229 — V001–V007 against known-bad SCALE controls (V002 calibration, OBSERVE)

## Protocol (frozen before any perturbed-arm validator run)

Readiness `2026-12-01_0453`, blocker 3 (delivery package passes V001–V007 without Artem). The focus asks to
"first prove each check flags a known-bad control". Rounds #196–#228 calibrated V001 (omission, GeoJSON),
V003 (n-gon witnesses), V004 (inject), V005 (#214), V006 (#205), V007 (#211/#224/#226/#228); **V002 (units and
scale) never got a known-bad control**. R227 (t_b532e834, running) owns the scene census and UCX-triangulation
reach; #2170 owns V002 on lights-only FBX; #2162/#2165/#2169 own other validator defects. Sokolniki is held out
(#2001 OPEN). No validator, tolerance, package or production code changes; perturbed copies live only under
the output dir.

**Fixtures** (accepted/delivered, no build manifest beside them, so V001 `build manifest` is `not_run` in every arm):

| id | path under `G:/Мой диск/AGR-evidence/` | SHA-256 | profile |
|---|---|---|---|
| F1 | `1016-ac08-ucx/checker/SM_Nku_1.zip` (AC08 VPM, Max re-export) | `f550a44f2da8a7a6d6bf3f3929e88d986b483ecb1db12dfedc483183ecf6a717` | vpm |
| F2 | `1016-ac08-ucx/checker/0000_Nku_1.zip` (AC08 NPM) | `8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3` | npm |
| F3 | `1278-kpp1-package/package-v004/SM_Kpp_1.zip` (KPP1 VPM) | `6c6b03b4e12c942eda4bbae4d2a543efc6319f6af770da5a9854ac56e2a0947d` | vpm |

FBX tree reader/writer = R217 `fbx_tri.py` (`origin/research/autoresearch-standing-217@9c7309d8`, SHA-256
`4262ed4a…4047`, parse→serialise byte-identical on all three FBX). Only the first `.fbx` member is edited; the
ZIP is rewritten with the same member order, names and compression.

**Arms** (frozen; one main render Model = first `Mesh` Model whose name does not start with `UCX_`):

| arm | change | role | predicted V001–V007 status vector vs C |
|---|---|---|---|
| C | original bytes | clean | — |
| R | FBX unchanged, ZIP rewritten | rewrite parity | identical statuses; findings identical except V001 archive size text |
| U | GlobalSettings `UnitScaleFactor` 100 → 1 | known-bad, declared units | V002 → fail (caught) |
| L | add `Lcl Scaling` 1.02 on the main Model | known-bad, node scale | V002 and V004 `applied transforms` → fail (caught) |
| G | add `GeometricScaling` 1.02 on the main Model | known-bad, object-offset scale (no Reset XForm) | **missed** (Blender bakes geometric transforms into the mesh) |
| K2 | every Geometry `Vertices` × 1.02 (render + UCX) | known-bad, baked 2 % size error | **missed** |
| K100 | every Geometry `Vertices` × 100 (cm baked as m) | known-bad, baked unit error | V002 **missed** (other stages may change incidentally; reported, not counted as a catch by V002) |

**Metric.** M = number of (fixture, known-bad arm) cells, of 15, whose V001–V007 status vector equals C's
(`missed`), per cell the median outcome of 3 fresh official runs
`uv run --offline --locked agr validate <zip> --scene --profile <p> --json`. Secondary: per cell, which
finding changed. Prediction: M = 9 (G, K2, K100 on all three), U/L caught 6/6. **H229** = "V001–V007 miss every
size error that is not declared in units or node scale" — confirmed if G, K2 and K100 are missed on 3/3
fixtures and U/L are caught on 3/3, refuted otherwise; any crash/budget stop = inconclusive.

**Candidate (report-only, measured here, never wired into the validator):** pure-Python raw FBX audit
`size_audit.py`: (c1) any Model with non-identity `GeometricTranslation/Rotation/Scaling` → flag;
(c2) render-mesh extents (vertices with `Lcl Scaling`/`GeometricScaling` applied) of the VPM vs the NPM of the
same object and revision directory → flag when any axis differs by more than both 0.05 m and 1 %. c2's false-alarm
rate is calibrated FIRST on every clean NPM/VPM pair of the R221 corpus (Sokolniki excluded) before it is applied to
the arms; a clean pair that flags is reported as such, the tolerance is not tuned after seeing it. Expected: c1 catches
G (3/3), c2 catches K2/K100 on F1/F3 when the sibling NPM is clean (F2 perturbed vs clean F1 for the NPM side);
c2 misses a size error made identically in both NPM and VPM (stated limit).

**Look invariance:** not applicable — every known-bad arm is meant to change the look; C/R are byte-identical FBX.
Max stored vertex move per arm is reported (0 for C/R/U/L/G stored vertices; K arms by construction).

**Budget** (from one measured run: F1 scene 7.6 s): 7 arms × 3 fixtures × 3 rounds = 63 runs, cap 1 800 s total;
census cap 900 s. A stop = inconclusive, series not shortened. **Forbidden:** weakening any check or tolerance,
editing delivered ZIPs, Sokolniki, tuning c2 after the corpus calibration, reading stored reports instead of fresh runs.

Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r229/run.py prepare|validate|census|summarise OUT`
(Drive-limited inputs, hash preflight in `prepare`).

## Results

**Кратко по-русски.** Впервые проверили V002 (единицы и масштаб) на заведомо испорченных копиях трёх принятых
пакетов (AC08 VPM, AC08 NPM, KPP1 v004 VPM), 63 свежих официальных прогона `agr validate --scene`, 3 круга,
все стабильны. Объявленные ошибки масштаба ловятся 9/9: `UnitScaleFactor` 1 (V002 + V004), `Lcl Scaling` 1.02 и
`GeometricScaling` 1.02 (V002 `scale 1:1` + V004 `applied transforms`; GeometricScaling мы ошибочно ждали
пропущенным). Но ошибка, «запечённая» в вершины, проходит V001–V007 без единого изменения статуса на 6/6:
здание на 2 % больше (AC08 6.06→6.18 м) и здание в 100 раз больше (606 м, «сантиметры как метры») дают ровно
тот же набор статусов, что и чистый пакет; readback при этом сам видит расстояния 595 932 мм, но ни одна
проверка не ограничивает размер. Кандидат «сравнить габариты NPM и VPM одного объекта» как заморожен — ложная
тревога на 6/15 чистых парах (KPP1: VPM реально больше NPM на 0.21/0.36 м; #1423 r2/r3: другая ось вверх), то
есть не годится. Рекомендация: общий шаг должен сверять габарит модели с независимым источником (размеры с
чертежа / паспорта объекта, отверстие под ОКС в Ground), а не с самим пакетом; сначала измерить такой эталон.
Пакеты и валидаторы не менялись.

**H229 refuted as frozen** (G was caught, not missed); the core gap is **confirmed**: baked size errors are
invisible to V001–V007.

| fixture | C | R (rezip) | U | L | G | K2 | K100 |
|---|---|---|---|---|---|---|---|
| F1 AC08 VPM, failed V001–V007 | 1 | 1 | 3 | 3 | 3 | 1 | 1 |
| F2 AC08 NPM | 1 | 1 | 3 | 3 | 3 | 1 | 1 |
| F3 KPP1 v004 VPM | 0 | 0 | 2 | 2 | 2 | 0 | 0 |
| outcome (3/3 rounds each) | — | parity | caught | caught | caught | **missed** | **missed** |

- M (missed known-bad cells of 15, median of 3) = **6** (K2, K100 × 3 fixtures); predicted 9. Caught 9/9 U/L/G.
  Every cell has an identical stage vector in all 3 rounds (`stable`), 63/63 runs rc 1 (expected: failing
  packages), 456.3 s, `complete`, head `a129e3f1`.
- Caught via: U → V002 `system units` + `scale 1:1`, V004 `topology defects` (geometry 100× smaller merges);
  F3 U also V004 `applied transforms` and clearance review→fail. L and G → V002 `scale 1:1` + V004
  `applied transforms` (Blender 5.1.2 importer turns GeometricScaling into object scale, not baked vertices).
- K2/K100: no finding changes status on any fixture; only V001 `archive size` text and V004 clearance distances
  change (F1 K100 `d=595932.0 mm` for a 6 m building). R parity: only `archive size` text differs (F3: none).
- Stored vertex move: C/R/U/L/G 0 m; K2 max 0.061 m (F1/F2) / 0.328 m (F3), K100 max 299.9 m / 1 623.3 m — by construction.
- Candidate c1 (raw FBX `Geometric*` non-identity): 0/89 corpus fixtures fire, catches G 3/3 — **redundant**
  (official V002/V004 already catch G). Candidate c2 (NPM↔VPM extents, frozen 0.05 m and 1 %): 15 clean pairs,
  **6 false alarms** (KPP1 ×5: VPM 32.111×8.65×14.868 m vs NPM 31.898×8.65×14.512 m; #1423 r2/r3: Y/Z swapped,
  c2 ignores `UpAxis`); 9 TEC26/AC08 pairs exactly equal (0.0 m). On the arms c2 fires on every perturbed arm and
  on clean F3 → no discrimination on KPP1. **c2 refuted as frozen**; not tuned after seeing it.
- Not measured: acceptance-sheet pixels (not applicable — known-bad arms change the look by design), SINTEZ/Max,
  NPM Ground pieces, held-out Sokolniki, any size reference outside the package.
- Harness fix after the series, before reading results: `summarise` keyed findings by a non-existent `check`
  field; changed to `name` + index (stage statuses — the metric — unaffected).

**Recommendation (OBSERVE, no PR).** Do not build a V002 extension from inside the package: units and node/
geometric scale are already enforced; what is missing is a *real-size* reference. Next measurable step: a
report-only "overall dimensions vs source" check — model extents (UpAxis-aware) vs an independent number
(building height / plan dimensions from the passport or drawings, or the OKS hole in the site Ground), calibrated
first on accepted pairs for false alarms, with K2/K100 as known-bad controls. `export_meta` Z bounds (V013) are
not independent (computed from the same Max scene).

Evidence: `G:/Мой диск/AGR-evidence/229-v002-scale-known-bad/` (153 files, `SHA256SUMS.txt`
`377b93a4cfa47f3a463f9697b82544137eb105a75d7173acc0faf198eb0559f2`) holds arms, 63 reports and
`{result,census,manifest,validate_log}.json` (result `cdc0aadd…ec84`,
census `f01b41b9…df35`, manifest `3fa17fa3…8337`; kept off Git — the #1614 search-noise cut). Replay: `prepare`, `validate`, `census`, `summarise` into a new
OUT dir (Drive + Blender limited; prepare re-checks every fixture SHA-256 and the pinned `fbx_tri.py`).
