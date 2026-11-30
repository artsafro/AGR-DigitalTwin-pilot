# Round 210 — VPM solid Diffuse repair on copies (OBSERVE)

## Frozen contract

Question H210: can exact solid RGB Diffuse → 256×256 on the real #1278 v002 rejected witness remove at least one **official** failed V001–V007 stage? The #209 oracle suggests an official false negative; the candidate is a package transform, not a validator change. The metric is the median of three fresh `agr validate ZIP --profile vpm --scene --json` counts of stages with status `fail`, plus paired candidate-minus-baseline deltas and range. `review`, `not_run`, inapplicable and tool errors stay distinct. Prefer measuring this before any costly site geometry trial (#2124/#2135 owns Ground work); #2001 remains open and Sokolniki is excluded. No recommendations to bypass V001, V003 or V004. No production changes or Max/SINTEZ executions.

Pinned production base `1adcb647776aed0a4f7cd9e5468eff6d08f072a2`; reuse the #209 whole-ZIP scene invocation and hash-pinned witnesses. Replay at the measured harness revision: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r210/run.py NEW_EMPTY_OUTPUT_ROOT`. The harness checks the full source hash list (ZIPs + relevant stored SINTEZ reports), uses isolated ZIP directories without adjacent sidecars and rehashes sources and variants after readback. Original fixture locations are on shared `G:/Мой диск/AGR-evidence`, not checked-in binaries. Derived copies are disposable.

| State | Fixture / change | Frozen expectation |
|---|---|---|
| rejected | #1278 KPP1 VPM v002, stored 2.5.3.1 `failed` | Four solid RGB Diffuse tiles 1004–1007 at 2048; V007 not fail under current Python checker (confirmation, not a clean package) |
| corrected | rejected, resize exactly those four to 256, same RGB | Four changed members, zero colour delta, identical FBX and all other members; compare each output against the corresponding v003 Diffuse decoded RGB; official metric must improve to support H210 |
| historical | #1278 KPP1 VPM v003, stored 2.5.3.1 `verified` | 0 resize triggers; official V007 nonfail; distinguish historical version from the controlled transform |
| accepted | #1609 v004 VPM draft-b25-r1, D382 (manual gates with documented exceptions) | Select lexicographically first solid 256 RGB Diffuse; unaltered source 0 triggers, not an exercised transformation |
| expanded | accepted, selected Diffuse only, same RGB at 2048 | One changed member, exact RGB invariant, one trigger; inverse size is injected, not a rejection by Artem |
| restored | apply rule to expanded copy | One changed member relative to expanded, exact selected decoded image restored; official V001–V007 statuses match accepted. Accepted lineage is exercised via an inverse perturbation only |
| nonflat | accepted, one red sample at (0,0) changed by one 8-bit step in selected 256 tile | One changed member and exactly one changed pixel; candidate abstains (0 edits). Unchanged V007 flags `flat placeholder` on that member and increases count by one if V007 previously nonfail |

Only single-colour 8-bit RGB Diffuse at 2048 is tried; no resizing of patterned content, normals, ERM, alpha, 4096 or unknown colour metadata. Refuse unsupported PNG ancillary metadata rather than discarding it; if present refuse that input. Require the ordered member inventory and every untargeted payload SHA-256 to match, and exact FBX bytes for maximum vertex movement 0 m by byte identity. That is not a measured acceptance-sheet pixel diff. Keep threshold: ≥1 fewer official fail stages, no collateral new fail/review statuses or new blocking findings, max vertex movement 0 m, and same-camera acceptance-sheet diff ≤0.5%. This round does not have a bound same-camera sheet replay: even a lower failure count would not qualify for KEEP. No edits to original deliveries or changes/deselection to checkers, thresholds, finding policies, standards or existing test inventories.

Budget: one candidate; three fresh paired runs per state, no new candidate after this series. Confirm calibration on untouched rejected/historical/accepted and injected positive/negative witnesses; compare candidate only if preflight and coverage hold. First official rejected/corrected pair estimates remaining wall budget; stop without claiming a median if projected full series exceeds 600 s plus setup/guards outside the series; also stop for hash or coverage drift, a failed positive calibration, or after complete data. Branch/receipt only, no product PR. Hypothesis result is separate from review readiness.

## Result — H210 refuted; no KEEP

21 complete fresh archive/scene checks at `a55301dcf397bca7a28e9325c50604c81f41c3f2` with Blender 5.1.2. First pair 51.380 s, projected 539.495 s, measured series 525.923 s. Each verdict and in-scope non-pass finding was stable in 3/3 reads. The unchanged validator missed the real v002 oversized one-colour Diffuse witness, although it detected the injected nonflat placeholder in 3/3 reads.

| State | Failed V001–V007, 3 runs | V007 | Changed members (relative to its source) |
|---|---|---|---|
| Rejected | 0, 0, 0 | pass | 0 (baseline; resize triggers 4) |
| Corrected | 0, 0, 0 | pass | 4 |
| Historical v003 | 0, 0, 0 | pass | 0, not exercised |
| Accepted baseline | 1, 1, 1 | review | 0, not exercised |
| Expanded accepted copy | 1, 1, 1 | review | 1 |
| Restored accepted copy | 1, 1, 1 | review | 1 vs expanded |
| Nonflat accepted-copy mutation | 2, 2, 2 | fail | 1 by injection, 0 by candidate (not exercised) |

Primary median **0 → 0**, paired deltas `[0, 0, 0]`, range `[0, 0]`. Corrected RGB matched decoded v003 for all four changed members. The active accepted-lineage control exercised `T_Kpp_1_Diffuse_1.1004.png`; the unchanged accepted original itself never triggered. Exact FBX bytes give zero vertex movement; pixels on the acceptance sheet were **not measured**. V006 is inapplicable; V003 remains `not_run` without work master, and V001 is `not_run` for #1278 and `fail` for #1609. No variant had `passed=true`. NPM, site transfer and held-out Sokolniki were not measured in this focused trial.

Out-of-metric collateral: expanding the accepted RGB tile made V009 `pass → fail` in 3/3 runs, even though the sampled RGB colour and V001–V007 score did not change. The 256 px exemption no longer applied: native cross-check reported 54 polygons below 512 px/m and 1,616 above 1,706 px/m, with extrema on tile 1004. Restoration brought V009 back to `pass` in 3/3. All stage statuses (including outside the metric) matched rejected vs corrected and accepted vs restored in all three pairs. Only the copied archives had changes.

Recommendation: calibrate V007 before implementing a package mutation in shared core/`agr`. The pinned regulation PDF (SHA-256 `933f6b700c074d0db6b82030fc79d1dbe9db4a0067495ca716e0636acd544222`), p.22, defines a 2048/4096 texture map as containing more than one colour. On p.31 §3.1, §3.3–§3.5 require the 256 px flat RGB placeholder and restrict permissible surfaces; do not infer material eligibility from constant pixels. Use the real rejected v002 / historical v003 and a full-resolution near-flat negative as regression controls for a stricter V007 check, not a tolerance waiver. A future repair must be approval-aware, verify V009 as well as V007 and bind comparable acceptance sheets. No product change, PR, or acceptance claim.

Receipt: [`receipt.json`](autoresearch-delivery-package-r210/receipt.json), SHA-256 `dbde2752dd01528db4b83efc3d44f8bda0911ddd9ad4adeb2bd43f6bd7c38b89`. Replay inputs are available on the shared evidence drive; replay is limited without that drive and the recorded Blender version.
