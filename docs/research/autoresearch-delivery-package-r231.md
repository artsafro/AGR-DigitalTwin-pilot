# Autoresearch R231 — Ground footprint hole as a placement/scale reference (OBSERVE)

Card t_a85c4e30 (standing #231). Focus: readiness `2026-12-01_0453` blocker 3 — delivery package passes the
official V001–V007 checks without Artem. Continues R229 next (2) ("the OKS hole in the site Ground as reference").

## Краткий итог

**H231 опровергнута (OBSERVE, без PR в main).** Официальная проверка V003 `ground footprint hole coverage`
действительно `not_run` на сданных пакетах (никто не передаёт `--footprint-holes`). Я вывел контуры пятна из самих
OKS-кусков пакета и подал их в неизменённый валидатор. На принятой заказчиком сдаче КПП-1
(`0607_77_05_0009005_117`, #1371) проверка падает 3/3: Ground покрывает 365,81 м² внутри пятен, т.е. **все** пятна
целиком — у принятого Ground нет выреза под зданиями. Значит, «дыра в Ground» не может быть общим эталоном
посадки/масштаба: шаг ложно провалит принятую сдачу. Число KPI (упавшие V001–V007) 2 → 2 (V003 и так красный:
180 934 треугольника Ground > 180 000), остальные находки идентичны 3/3. Перепись: Ground Московского и
Старопетровского тоже без внутренних вырезов ≥ 4 м². Вопрос к Артёму: обязателен ли вырез Ground под OKS (валидатор
его требует, принятая сдача — нет).

## Result

Head of the series: `aef200abbbe0be5800fcb7adc9c94823fb60e26b` (harness), contract `ef0bab10`.

- Budget pair (C, round 0): derive 32.6 s + O 218.9 s + P 224.7 s = 476 s. Frozen series budget
  min(3600, 1.5 × 3 × 7 × 476) = 3600 s → the full 7-arm series (≈ 10 000 s) cannot fit. Because the frozen refutation
  rule is decided by C alone, the series ran C × 3 rounds (1548 s, status `complete`); K2o, K100o, T05, K98o, K2a and
  N are **not measured** (their outcome cannot rescue H231 once C fails).
- C (accepted customer delivery), rounds 1–3 (+ pair round 0): rings SHA-256 `6175df7b…1eb3fb` identical 4/4 (fresh
  Blender readback each round); 7 rings, total 365.808 m². Official P: `ground footprint hole coverage` **fail**
  365.809 m² (tolerance 0.25 m²) 4/4. O: `not_run` 4/4.
- Primary KPI, failing V001–V007 stages: O [2,2,2], P [2,2,2], median 2 → 2 (V003, V004). Collateral: every finding
  except the hole finding identical O vs P (name + status) 3/3.
- Diagnosis (`run.py diag … C`, post hoc): per-ring Ground coverage equals ring area for all 7 rings; the accepted
  Ground (71 546 m², z −4.0…36.0 m) has one interior ring ≥ 4 m² (5 738 m², away from every OKS ring).
- Census (`run.py holes`, post hoc): Moskovsky site NPM Ground (`ca5b2128…`) and Star ZU_7_A NPM Ground (`5cbf2d88…`):
  0 interior rings ≥ 4 m². Vatutino has a documented source footprint hole ([D191]); so cut-outs are not a uniform
  property of accepted Grounds.
- Max stored vertex move: C 0 m (P edits nothing). Arms prepared (not measured): K2o/K98o 1.985 m, K100o 9 826 m,
  T05 0.5 m, K2a 4.624 m. Signed acceptance sheet pixels: not measured (no signed sheet; nothing changed).

Verdict: **H231 refuted** (accepted control fires). Adoption: do not build a shared `--footprint-holes` derivation
step. Review readiness: OBSERVE result ready for review (branch only).

Evidence: `G:/Мой диск/AGR-evidence/231-ground-hole-reference/`, `SHA256SUMS.txt` SHA-256
`f231eddade044becd64d8b1980bbb4c99151fff95241007df5cfc2f5af4e92fb` (29 files), `result.json`
`0cd7786143fcbe6e8ea9eed2d484942c189b570c6b5639cbd288431f01b221ee`, `manifest.json`
`9ef1354bbcd7190de45a22dad1abd78afb4b187de2ec72a561242dd220864411`.

Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r231/run.py prepare OUT`, then
`pair OUT`, `measure OUT 3600 C`, `summarise OUT`, `diag OUT C`, `holes OUT2 ZIP` (Drive + Windows + Blender 5.1.2).

Next:
1. Ask Artem (conflict candidate): must an NPM/VPM Ground have a cut-out under OKS? `_ground_hole_finding` (#651)
   expects it; the accepted customer KPP1 Ground is continuous under both buildings (365.8 m²).
2. Cut-out-independent placement reference: OKS base ring height vs Ground surface height at the same XY (terrain
   relief −4…36 m on KPP1) — clean gap distribution on C vs K2o/T05, frozen before measurement.
3. After #2001: Sokolniki Ground/OKS through the same `diag`/`holes` (transfer).

## Contract amendment (before the series, after the budget pair)

- Official O and P both run `tools/qa/validate_package.py` (what `agr validate` executes) in-process via `runpy`
  with the same argv, because the rings JSON can exceed the Windows command line. No other change.

## Why this target

- R229: V002 misses baked size errors (vertices ×1.02 / ×100) 6/6; NPM↔VPM extents refuted (false alarms).
- R221/R230: V001 "missing Ground/MSK-77 binding" — the only Ground+OKS NPM in the corpus with a known frame
  defect is the #1371 diagnostic package-v007 (`assembly.json`: "Ground LOCAL project frame is incompatible with
  D262 absolute NPM"), on which official V001 **passes**.
- The official V003 finding `ground footprint hole coverage` (`src/twinqa/scene.py::_ground_hole_finding`, tolerance
  `GROUND_AREA_TOL_M2` = 0.25 m²) exists but is `not_run` on every delivered package: nobody passes
  `--footprint-holes`. The OKS pieces of the same package already carry the footprint.
- Not owned elsewhere: open issues #2170 (lights-only V002/V003/V004), #2172 (V004 split), #2162/#2165/#2169
  (other fail-opens); R227 (UCX triangulation census). Sokolniki (#2001 open) is held out and not opened.

## Hypothesis H231 (frozen)

A report-only preflight P that derives the footprint-hole rings from the package's own OKS FBX pieces and feeds them
to the **unchanged** official `agr validate --scene --footprint-holes` turns `ground footprint hole coverage` from
`not_run` into `pass` on the accepted delivery, and into `fail` on the natural frame mismatch and on the OKS
scale/translation perturbations, with no other stage/finding change on the accepted control.

### Preflight P (frozen before any measurement)

For each non-Ground FBX member (`*_NN.fbx`) of the NPM ZIP: fresh `twinqa.scene.readback` (Blender world coordinates,
Z up), UCX meshes excluded. `zmin` = lowest vertex z of the piece. Faces with any vertex at `z <= zmin + 0.30 m` are
projected top-down, each buffered by 0.02 m, unioned; interior rings are filled; the result is shrunk by 0.10 m
(`buffer(-0.10)`). Every resulting polygon exterior is one ring. Rings of all pieces → one JSON → official
`--footprint-holes`. No validator, tolerance or package byte is changed.

### Fixtures (hash-pinned, Drive `G:/Мой диск/AGR-evidence/1371-kpp1-delivered/v001/`)

| id | input | SHA-256 | stratum |
|---|---|---|---|
| A | `copies/0607_77_05_0009005_117/{_01,_02,_Ground}.fbx` zipped (stored order _01,_02,_Ground) as `0607_77_05_0009005_117.zip` | f4d34ff9…dcd86 / 5a5ba844…5f15c / d8770f47…1aebd | accepted customer delivery (prior commissioned KPP1, #1371) |
| N | `package-v007-diagnostic/0000_Kpp_1.zip` | 3f4bfedde844a27fce7d9d298ad89a67ac304080666b7608bf708ac36a83b6d6 | natural known-bad (absolute R1 OKS + local customer Ground), official V001 pass |

Arms on A (byte edits of FBX `Vertices` arrays only, via R217 `fbx_tri.py` @9c7309d8, SHA-256 4262ed4a…4db44047):

| arm | edit | expected hole finding |
|---|---|---|
| C | none | pass (positive control must not fire) |
| K2o | OKS pieces `_01`,`_02` vertices ×1.02 | fail |
| K100o | OKS pieces ×100 | fail |
| T05 | OKS pieces +0.5 m along FBX X | fail |
| K98o | OKS pieces ×0.98 | pass (expected blind spot: coverage is one-sided) |
| K2a | all three FBX ×1.02 | pass (expected blind spot: cross-piece reference is scale-invariant) |

N: expected `fail`.

## Metrics and commands

- Primary KPI (card): failing V001–V007 stages of the official
  `uv run --offline --locked agr validate ZIP --scene --profile npm --json`, median of 3 fresh runs, without (O) and with
  (P) the derived `--footprint-holes`.
- Detection signal: status of the V003 finding `ground footprint hole coverage` (and `hole_coverage_m2`) in P.
- Collateral: on C, every finding except `ground footprint hole coverage` identical between O and P (name+status), 3/3.
- Stability: rings JSON hash identical across rounds (fresh readback each round, not a rescored dump).
- Max stored vertex move per arm reported; signed acceptance sheet pixels: **not measured** (no signed sheet for this
  customer copy; P edits nothing).

## Keep / stop rules

- H231 **confirmed** iff, 3/3 rounds: C → pass with O/P collateral parity; N, K2o, K100o, T05 → fail.
  **Refuted** if C fails or any of N/K2o/K100o/T05 passes. Otherwise inconclusive.
- K98o/K2a are recorded as measured blind spots; their outcome does not decide H231.
- Budget: 3 rounds; core budget frozen from one measured C pair (O+P) before the series: series budget =
  min(3600 s, 1.5 × 3 × arms × measured pair). Budget stop → `inconclusive`, with the exact resume command.
- Forbidden: editing validators/tolerances, editing Drive originals or delivered packages, deselecting checks,
  opening Sokolniki, reading other cards' scratch as evidence. OBSERVE: P is a candidate for a shared
  `agr package` preflight; nothing is applied to delivered work.

## Replay

`uv run --offline --locked python docs/research/autoresearch-delivery-package-r231/run.py prepare|measure|summarise OUT`
(Drive + Windows + Blender 5.1.2 limited). Evidence outside git: `G:/Мой диск/AGR-evidence/231-ground-hole-reference/`
+ `SHA256SUMS.txt`.

## Result (detailed above)

See "Краткий итог" and "Result" at the top.
