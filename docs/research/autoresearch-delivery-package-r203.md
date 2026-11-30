# Round 203 — V003 Ground skirt refusal: interior riser or outer rim? (OBSERVE)

## Frozen contract (written before any measurement)

Readiness `2026-11-30_0046`, blocker 3 (package passes the official checks
without Artem). Continues #202 next (1) on the #202 harness
(`research/autoresearch-standing-202@475e991c`, merged into this branch). No
Sokolniki contents (#2001 open), no Max/SINTEZ, no writes to accepted outputs,
no change to `src/twinqa/scene.py`, the 1 m threshold or any tolerance. #1507
(Ground tooling) and #2075 are not touched.

**Question.** #202 showed that all three failing Ground members (KPP1 NPM,
Star NPM, Star VPM) stop in `_boundary_rings` (`scene.py:1210`) on the *first*
XY-overlapping in/out ray pair. Are **all** ring-refusal witnesses in those
members interior risers (a vertical non-top face band sandwiched between two
top surfaces — the step/curb case #1693 already exempts) or does any lie on the
outer rim (a real perimeter defect)?

**Primary number (unchanged from #196–#202).** Failing V001–V007 stages per
package, median of 3: historical KPP1 NPM 2 (one read), Star NPM 3, Star VPM 2.
This round is a targeted diagnosis; the fresh whole-package count is **not
measured**. Secondary numbers measured here, per member, 3 fresh native
readbacks each:

1. `W` = number of ring-refusal witnesses over the **whole** boundary (every
   vertex/incoming edge evaluated, not first-hit), by kind: `overlap` (line
   1210), `tie` (1214), `zero_dir` (1202/1207), `claim` (1217), `imbalance`
   (1188).
2. Per `overlap` witness `(p, v, w)`: class
   - `riser_closed`: a non-top face incident to both `p-v` and `v-w` (or the
     edge pair lies on one riser component) belongs to a **closed riser
     component** — non-top faces joined across non-vertical edges
     (XY length > `_SKIRT_XY_TOL`), every non-vertical edge of the component
     has total face incidence 2, and no face of it faces downward
     (`nz < -_SKIRT_UP_EPS·|n|`);
   - `open_chain`: such a common non-top face exists but its component is
     open (e.g. a skirt with a free bottom edge) or has a downward face;
   - `no_common_face`.
   Independent geometric signal (not derived from topology): `two_sided` —
   vertical probes 0.05 m to either side of the midpoint of the longer XY edge
   of the pair both hit a top face (interior) vs one side only (`one_sided`,
   rim). SPOZU plot polygons are **not available**: the Star VPM GeoJSON is a
   single Point; KPP1/Star NPM ZIPs have no GeoJSON → `not_measured`.
3. OBSERVE-only candidate **C1** (research copy, never production): surface :=
   top faces ∪ closed riser components; zero-XY-length boundary edges of that
   surface are contracted (endpoints united) before the unchanged planar ring
   walk; everything after ring building is the unchanged production code.
   Reported per member: C1 `(status, depth)`.

**H203.** Every `overlap` witness on all three members is `riser_closed` and
`two_sided` in 3/3 runs. Confirm only then. Refute if any witness is
`open_chain`/`no_common_face` **and** `one_sided` in 3/3 runs. Otherwise
inconclusive. C1's depth is reported as a prediction, never as a KEEP: a KEEP
of a validator change is out of scope (it needs an issue, Artem and review);
a package fix needs a fresh whole-package metric, real passing + operator
rejected controls and ≤ 0.5 % same-camera sheet delta — none bound here.

**Parity proof.** Per member the native `geometry_sha256` and baseline finding
must equal #202's receipt; the first witness of my full scan must equal #202's
`(p, v, w)`. C1 with an *empty* riser set must reproduce the production
`(status, depth)` on every input and control (identity check), else stop.

**Controls (constructed Blender meshes, every fresh process).** #202's three
(clean pass 1.25 m / missing side fail 0 m / duplicate top refusal) plus:
- `step_clean` (positive trigger witness): two terraces 0.3 m apart joined by
  a riser that tapers to zero height at both ends inside the plot, outer skirt
  1.25 m all round. Expected baseline: refusal (`fail`, no depth) — if it does
  not refuse, the witness is invalid and H203 is inconclusive; C1: `ok 1.25`.
- `step_missing_side` (known-bad): `step_clean` minus one outer skirt side.
  Expected C1: `ok 0.0` (fails the 1 m check) — C1 must not hide it.
- `step_open_riser` (known-bad): `step_clean` with one riser face removed.
  Expected: riser open → C1 still refuses.
- Duplicate-top and missing-side controls must keep the production verdicts
  under C1 (no relief).

**Budget / stop.** One round, 0 repair candidates beyond C1, 3 fresh native
processes per input (100 % confirmation). Series budget 10 min wall (#202
measured 131 s for the same inputs); stop on any hash drift, parity or
control-expectation failure. Never shorten the series; a budget stop is
`inconclusive`. Forbidden: deselecting tests, widening tolerances, editing
packages or `scene.py`, touching other cards' files.

**Inputs (pinned, same as #202).** `CASES` in
`autoresearch-delivery-package-r202/run.py` (SHA-256 per ZIP/FBX). Replay:

```bash
uv run --offline --locked python docs/research/autoresearch-delivery-package-r203/run.py tmp/ar203
```

Replay limited to those with the Drive `1609-kpp1-package-v004`, `1146-flora-star`
and `C:/x/staropetrovskiy-maf-claude` snapshots.

## Round log

**Кратко (RU).** Гипотеза H203 — **inconclusive** (по замороженному правилу):
на Star NPM все 22 отказа — замкнутые внутренние подступенки (riser) с
поверхностью с обеих сторон; на Star VPM 158 из 160; на KPP1 NPM оба отказа —
замкнутый подступенок высотой 4 м, но **на внешней кромке** (поверхность с одной
стороны). Кандидат C1 (только наблюдение, копия кода проверки) ни на одном пакете
не даёт `pass`: KPP1 становится измеримым и честно падает (0.000 м, 4 330 из 4 387
рёбер периметра ниже 1 м), Star NPM/VPM всё равно отказываются из‑за другого
класса — конфликт «два входящих ребра на одно исходящее» (3 / 654). Число
падающих проверок V001–V007 предсказуемо не меняется. Пакеты, валидатор и
допуски не тронуты; рекомендация ниже.

Series `C:/x/ev_ar203/series` (Blender 5.1.2, harness commit `b8c2e661`), all
inputs hash-verified before/after, `finished.json` 177.2 s (< 600 s budget).
Parity: native geometry SHA-256 equals #202 on all four members; the first
`overlap` of the full scan equals #202's traced witness; C1 with the hooks
disabled reproduced production on every input and control. 3/3 identical per
input.

| Input | Production | Witnesses (kind: n) | Overlap classes | C1 | Wall median / spread s |
|---|---|---|---|---|---:|
| controls (6) | as frozen | — | step controls `riser_closed/two_sided` | as frozen 6/6 | 0.980 / 0.051 |
| KPP1 NPM Ground | fail (refusal) | overlap 2 | riser_closed/one_sided 2 (dz 4.0 m, 3-face riser) | **ok 0.000 m** (fail) | 2.780 / 0.094 |
| Star NPM Ground | fail (refusal) | overlap 22, claim 11 | riser_closed/two_sided 22 | fail (refusal) | 2.218 / 0.036 |
| Star VPM Ground | fail (refusal) | overlap 160, tie 16, claim 746 | riser_closed/two_sided 158, riser_closed/one_sided 1, no_common_face/two_sided 1 | fail (refusal) | 45.397 / 0.553 |
| Vatutino v015 | ok 0.000 m | none | — | ok 0.000 m (unchanged) | 7.329 / 0.178 |

Controls: clean `ok 1.25` / missing side `ok 0.0` / duplicate top refusal under
both; `step_clean` production refusal via the same `overlap` predicate (line
1210) → C1 `ok 1.25` (positive trigger witness); `step_missing_side` C1
`ok 0.0` and `step_open_riser` C1 refusal (known-bad stay failing).

Post-hoc readback of repeat 1 (`posthoc.py`, diagnosis, not part of the
verdict): KPP1 under C1 measures 4 387 perimeter edges, 4 330 below 1 m
(505 at 0 m, 13 497 m XY length) — the refusal hides a real sub-1 m
perimeter, not a passing skirt. Star NPM C1 boundary 1 846 edges, 20 vertical
edges contracted, residual refusal = `claim` 3; Star VPM 314 558 edges, 214
contracted, residual `claim` 654, `tie` 16, `overlap` 1; contraction never
merged two edges.

**Result: H203 inconclusive** — not every witness is `riser_closed/two_sided`
(KPP1 0/2, Star VPM 158/160), and no witness is open/no-face **and**
one-sided, so the refute rule does not fire either. Partial, measured: on Star
NPM 22/22 overlap refusals are closed interior risers in 3/3 runs.
**No KEEP**: C1 changes no V003 verdict (fail→fail on all three members, Vatutino
unchanged), so the failing-check count is predicted unchanged; fresh
whole-package counts, acceptance-sheet pixels and real passing/rejected
calibration remain **not measured**.

**Recommendation (shared package step, not adopted).** A package fixer for the
skirt is not specifiable yet: on KPP1 the real defect behind the refusal is a
missing ≥ 1 m skirt along most of the measured perimeter (D313 accepted
exception — Artem's call, not a fix), and on Star the next blocker is the
`claim` class. Add the report-only diagnostic (core = `scan` + `classify` of
this round, `agr` command printing kinds/classes and vertex IDs) so a package
author sees *which* refusal class blocks V003; keep the V003 verdict, the 1 m
threshold and all tolerances unchanged. A validator change like C1 needs its own
issue and Artem's decision because it changes what counts as perimeter.

Replay (series, receipt, post-hoc):

```bash
uv run --offline --locked python docs/research/autoresearch-delivery-package-r203/run.py tmp/ar203
cd docs/research/autoresearch-delivery-package-r203 && uv run --offline --locked python posthoc.py ../../../tmp/ar203
uv run --offline --locked python docs/research/autoresearch-delivery-package-r203/receipt.py tmp/ar203 tmp/ar203-receipt.json
```

Receipt [`receipt.json`](autoresearch-delivery-package-r203/receipt.json)
(per-file SHA-256 of all 30 series files + posthoc). Evidence
`G:/Мой диск/AGR-evidence/203-v003-riser-rim/` + `SHA256SUMS.txt` (48 files,
SHA-256 `86ebc02775e42ba4bf26b6faa4b8ecc95c43962f21350e12408a71ee52568ac5`).

Next targets: (1) the `claim` refusal class on Star NPM (3 residual vertices
under C1): bow-tie pinch vs coincident boundary, read-only, with a constructed
pinch control; (2) ask Artem (with these numbers) whether GND-03 applies to the
KPP1 measured outer rings (4 330 / 4 387 edges < 1 m) or D313 covers them;
(3) bind a real passing Ground delivery as the active control before any
validator or package change.

Affected tests: `uv run --offline --locked python -m pytest -q -o addopts= --basetemp C:/x/ar203-tests docs/research/autoresearch-delivery-package-r203/test_r203.py docs/research/autoresearch-delivery-package-r202/test_r202.py` — 5 passed.
Full suite: deferred to merge batch (rule 68).
