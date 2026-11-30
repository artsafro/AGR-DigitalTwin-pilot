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

(filled after the series)
