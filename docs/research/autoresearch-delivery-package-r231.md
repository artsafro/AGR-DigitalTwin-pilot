# Autoresearch R231 — Ground footprint hole as a placement/scale reference (OBSERVE)

Card t_a85c4e30 (standing #231). Focus: readiness `2026-12-01_0453` blocker 3 — delivery package passes the
official V001–V007 checks without Artem. Continues R229 next (2) ("the OKS hole in the site Ground as reference").

## Краткий итог (filled after measurement)

_Pending — see "Result"._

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

## Result

_Pending._
