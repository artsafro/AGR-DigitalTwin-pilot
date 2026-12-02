# R248: independent UCX etalon replay after #2204 (OBSERVE)

## Pre-registered contract

- Hypothesis: the merged benchmark recognizes the scoped automated checks without passing a real defect; in particular D446 changes Mashi's benchmark status without changing the raw R09 failure or hiding missing V016 evidence.
- Exact candidate code: pilot `d57d5006337bcef2b38e0c8a8c44e4ed3f12b4e8` (includes #2207). Historical comparator is the R241 receipt, with R246 as independent pre-merge corroboration. Do not describe the historical rows as fresh paired imports; pair by case, FBX identity and repetition index.
- Exact fixture: existing read-only R241 staged copies (`R241_BUNDLE`; private, workstation locator in the card handoff; replay limited outside the workstation); its `receipt.json` must match SHA-256 `7270ec619ea92bbfa284e71231ee351e6e54e1a9c4d58dc47bee836924fcc113` before and after. This pins all nine FBXs including the AC08 perturbation and null export; the unmodified main replay verifies each file at the native readback boundary and checks source/copy parity where available.
- Replay from that pinned source tree: `uv run --offline --locked python tools/methods/ucx/replay_etalons.py R241_BUNDLE NEW_RECEIPT.json` (substitute the locator and a new path outside the bundle). Three fresh Blender structural readbacks per case; no 3ds Max, build, resolve, or native scene edits.
- Single metric: median of three counts of status != `pass`, 0–5 inclusive, on KPP1 v005, Skolkovo, Mashi, AC08 v010 and TOW02 v005 only. Report both vectors, paired differences and spread, reasons by case, and raw finding statuses separately. No claim of release acceptance or actual R12/R13/V016 coverage from a benchmark pass.
- Accepted active witness: Mashi must have benchmark `pass`, eight raw R09 intersections still `fail`, and exactly the bound D446 exception in each repetition. Negative controls: original TOW02 v005 must stay presence `fail`; AC08 null must pass automated checks without exception; AC08 open-face injection must fail `UCX shape` while original and null do not; TOW02 section-boxes must remain budget `fail` despite presence `pass`. KPP1 v007 is supplementary only. Record raw failures, warnings and unmeasured states separately.
- Confirm only with all 27 readbacks, invariant source bytes, all expected control directions in 3/3 repetitions, and at least one fewer cohort non-pass per paired repetition. Stop after this one confirmation series (all budget to confirmation, zero new candidates, 660 seconds wall cap for the replay); incomplete series is inconclusive. No production keep, no tolerance change, no cohort substitutions, no changes to accepted outputs, and no V016 or visual-parity inference from file hashes. Durability of report is separate from the hypothesis; publish a SHA-bound receipt and note fixture access limitations.

## Result: confirmed; no production change retained

Fresh main replay: 27/27 structural readbacks in Blender 5.1.2, 553.538 s, exit 0. All three full result rows per input are identical. Five-case non-pass count: historical `[5, 5, 5]` (R241, independently corroborated by R246) versus fresh `[1, 1, 1]`; medians 5 versus 1; paired differences `[-4, -4, -4]`, spread 0. This is a change in the benchmark verdict, not a geometry repair.

| Etalon | Historical → fresh, all 3 repetitions | Reason |
| --- | --- | --- |
| KPP1 v005 | `open → pass` | Automated checks pass; coverage/offsets remain V016 `not_run`; advisory gap `review`. |
| Skolkovo | `open → pass` | Same reason as KPP1; no exception. |
| Mashi | `fail → pass` | D446 matched the exact FBX and all eight R09 pairs. Raw `UCX intersections` still `fail`; V016 stays `not_run`, advisory gap `review`. |
| AC08 v010 | `open → pass` | Automated checks pass; coverage/offsets remain V016 `not_run`; no exception. |
| TOW02 v005 | `fail → fail` | R05 presence failure, zero UCX bodies in the pinned FBX. |

Outside the denominator: AC08 null re-export passes without exception (one closed hull, 12 triangles); one-face removal yields one open hull, zero closed hulls, 10 triangles, and `UCX shape: fail`. TOW02 section-boxes passes presence but still fails the budget (11,544 vs 3,534 triangles). KPP1 v007 passes the automated subset only. Each result held 3/3. The replay verified all staged FBX hashes before/after readback; no model or tolerance edits. V016 was not measured: facade grade and a target/clearance overlay are still required. R12/R13, rendered pixels and release acceptance were not measured.

Raw receipt: [`autoresearch-ucx-benchmark-r248.json`](autoresearch-ucx-benchmark-r248.json), SHA-256 `34055a448b0421ff3ece32b92d34e9a75c1f83a5b69c40d3ec8279e5825bde12`. It records all nine pins and raw check statuses. Measured code and the documentation-only receipt head are distinct.

Next: keep TOW02 v005 as the negative presence control; add a separate positive only if a delivered, hash-bound TOW02 VPM Main with UCX is identified. For a true V016 measurement, obtain independently verified facade grade and a target/clearance overlay for one accepted etalon with an active known-bad control; do not duplicate the open-shell solid coverage fix (#2210). Resume Moskovsky once its R241 inputs are answered.
