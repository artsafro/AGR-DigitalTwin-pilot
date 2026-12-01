# R234 — Area-quantile envelope for independent plan size (OBSERVE)

## Frozen contract

Readiness `2026-12-01_0854`: continue R233's nominated single candidate for the official package-validation blocker. Do not take over #2170 (lights-only scene), #2171/#2172 (V003/V004 repair), #2173 (Sokolniki package) or #2177 (GEOS crash). #2001 is open: no Sokolniki inspection or transfer. No new corpus or MAF candidate this round.

**H234:** the new span estimator preserves all 48 clean corpus results and all 9 clean/sub-threshold arm results (zero flags), and catches all 18 injected bad cells. Confirmation requires all three independent read passes, all rows measurable, active comparison on the accepted KPP1 relief lineage and the injected AC08/KPP1 witnesses, exact R233 c3 flag/span/excess replay, and unchanged official stage vectors versus the pinned R233 receipt. Complete eligible series that violates the candidate criterion = refuted; incomplete, unstable, or non-parity series = inconclusive. Even confirmation would recommend only a report-only source-size preflight, not a repair or a change to V002.

Freeze c4: replace only R233's `spans` (dominant planes) with a weighted empirical quantile per axis: sort qualifying face centroid coordinates (same `|normal[axis]| >= 0.99`, same areas, no plane clustering), take the first coordinate whose cumulative area from each side reaches **5%** of the total, and subtract the lower from the upper. No interpolation. Keep the source plan dimensions (KPP1 Revit 27.660 × 11.660 m; AC08 DXF 6.058 × 2.438 m), readback and orientation-free comparison `max(0.05 m, 0.5%)` unchanged. No post-observation adjustment.

Representative fixtures and exact hashes: R233 published git source at `f56651c0d19a85a056fcdabfa4e2cd54a6cd6ed4`; unchanged published R233 `manifest.json` SHA-256 `da73f8f309b13f0b762954047d71ecee6dfaab9303c48fc98d142ea72f03cf03` under `G:/Мой диск/AGR-evidence/233-source-plan-dims/`. It pins 48 corpus ZIPs and 27 exact arms (F1 AC08 VPM, F2 AC08 NPM, F3 accepted KPP1 v004 VPM). Baseline R233 `result.json` SHA-256 `74e7959bcbaea963abf95e5d8b7bd09bdcf3fb92d4ceaf399b85a8364d50616b`. Before every official subprocess, and after, the isolated fixture directory must contain exactly the pinned same-name ZIP (no implicitly discovered receipt/manifest). Fresh reads each round; only copies used for official runs and never overwrite a prior result directory. Local-only Drive/Blender availability limits replay.

| Controls | Expected c4 effect | Official bound |
|---|---|---|
| Accepted KPP1 v004 relief (F3 C/R), other clean corpus and clean AC08 C/R | At least one changed span on the relief control; no flags | Accepted F3 C 0 failing stages, AC08 C 1 inherited V001 |
| P03 vertices ×1.003 (F1–F3) | No flags | No stage changes vs C |
| U (unit header), L (local scale), G (geometry scale) | Flag all nine, no retuning | Not remeasured officially this round |
| K2, K100, K098 vertices ×1.02, ×100, ×0.98 | Flag all nine | Same official stages as C; expected baked-size misses |

Card KPI: exact failing stage count V001–V007 (not finding count), fresh `uv run --offline --locked agr validate ZIP --scene --profile PROFILE --json`, same 45-call R233 series (C/K2/K100/K098/P03 × F1–F3 × 3), median per cell, min–max of round-paired deltas from C. Retain all stage vectors, including `not_run`/`review`. The c4 diagnostic is not a validator finding; it cannot reduce the official count. Counterfactual V002 addition is diagnostic only. Keep threshold for a package fix: at least one fewer official failing stage with unchanged coverage, acceptance-sheet pixel diff ≤0.5%, and reported vertex movement. No candidate package fix exists in this round, so package-fix adoption is out of scope. Candidate moves no vertices on any input (archive SHA-256 parity); pre-existing injection movement is recorded separately by R233. No acceptance-sheet pixels measured.

Budget: exactly one candidate, no tuning, and no second estimator. All three full candidate/c3 rereads (120 s combined cap) and all 45 official subprocesses (600 s cap); stop on cap or input/validator drift, never trim. R233 measured the predecessor pair at ~31 s for census (one scorer) and ~295 s official. Raw output retains times and termination status; replay may hit the same cap depending on host load. No Max, xView/SINTEZ, validator/standard/tolerance changes, accepted-output edits, deselection or reuse of historical reports in place of fresh results.

Replay from the measured harness commit (validator code at base `2d80602f24717a82f721365195c12ba6a6018677`):

```bash
uv run --offline --locked python docs/research/autoresearch-delivery-package-r234/run.py NEW_OUT
```

## Result — refuted; no PR and no package-fix recommendation

Measured at `f547e07fa38f0c978af9cdc446ab7e6795b189a3`. Three matching 75-input paired read passes in 66.166 s;
45 fresh official validations in 282.321 s. All 45 raw reports bind to the measured head and the 15 exact target
hashes, share one standards hash, and reproduce their R233 V001–V007 vectors. Overall wall time 348.638 s
(measurement only); status `complete`. All 75 inputs exercised the replacement: 37 changed two reported axes,
38 changed three, identically in every round. Per-input spans, active-axis counts and official statuses are in the receipt.

| Calibration set | c4 outcome per round | Interpretation |
|---|---:|---|
| 48 clean corpus ZIPs | 15 false flags | The same 15 KPP1 lineage packages as c3. |
| 9 C/R/P03 controls | 3 false flags | All three are F3 (accepted KPP1 v004 plus perturbations). |
| 18 injected U/L/G/K2/K100/K098 controls | 18 flags | Calibrates recall for these injections, not historical human rejections for size. |
| 15 fresh official cells, 3 reps each | AC08: 1→1; KPP1: 0→0 | Paired delta range [0, 0] per cell; all 45 reports `passed=false`. Zero failures is not zero incomplete gates. |

F3 C/R c4 spans (X/Y/Z) were 28.155654 / 7.909003 / 13.403082 m. Even the best orientation-free pairing exceeded
the unchanged plan tolerance by 1.684782 m. The estimator changes the measurement but not the false refusal. The
candidate added no official finding, changed no bytes (candidate movement 0 m), and did not measure acceptance-sheet
pixels or height. U/L/G were not remeasured officially; Sokolniki, Moskovsky and Staropetrovsky were not in this
frozen source-dimension cohort. V001/V003/V004 package repair was not tested.

Do not install the 5% envelope in a shared package-fix step or retune it on KPP1. If pursuing source-size preflight,
bind each pair of plan axes to specific source wall/section references and add an independent third project with
source plan dimensions first. For the package-fix goal, prefer a new V001-only replay on the R227 corpus after exact
same-revision Ground/GeoJSON provenance is available; do not duplicate #2173 on the held-out project.

Evidence `G:/Мой диск/AGR-evidence/234-area-envelope/`: `SHA256SUMS.txt` has 122 verified files, SHA-256
`2fe3af3774e31e7c4866d938c29577449d1653087b19287a61fccd637450c35f`; `receipt.json` SHA-256
`ab7f1c7ed17390371bc0cfe60df1299832bcce7dd548522fcd50806a45fb200e`. Replay limited to access to the Drive corpus,
the cited Git objects and the Blender readback runtime. Files with hashes belong to the measured head, not this
later report-only commit.
