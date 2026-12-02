# R243 — does the shared `agr ucx --resolve` step clear Mashi's C2 intersections? (OBSERVE)

## Результат

_(filled after the measurement; the contract below was frozen first, commit before the series)_

## Frozen contract

- Night topic 0-TEMP of standing card #243 (Moskovsky focus still waits for Artem's 4 answers; no D-entry after
  D443). Causes so far: C1 = unconditional V010 `UCX coverage and offsets: not_run` placeholder (R241, PR #2199,
  open), C2 = 8 volumetric Mashi pair overlaps (R242, confirmed), C3 = TOW02 export-v005 has no UCX (R241).
  R242 next 1 is this round: OBSERVE the existing shared repair step `agr ucx MODEL OUT Main --resolve`
  (`ucx10_core.resolve`, #1540) on a copy of Mashi. Not duplicated: #2199 (C1), #2187/#2188 (harness reliability).
- H243: the unchanged `--resolve` step removes C2, i.e. on a fresh readback of its OUT the benchmark scorer
  (`tools/methods/methods_metrics.ucx_check`, V010+V012) reports `UCX intersections: pass` for Mashi with no other
  V010/V012 check getting worse, and `agr ucx` itself reports `intersections_after == 0`, `pairs_ambiguous == 0`.
- Known-bad control: Mashi (8 native overlap pairs). Known-good controls: Skolkovo and KPP1 v005 (R242: 0 overlaps on
  1,925 / 50 exercised pairs); expected: resolve cuts 0 overlap pairs there and their scorer rows are identical
  before/after (any cut of an R09-clean piece is reported; a `ucx_gap_small` clip is a gap action, not an R09 fix).
- ONE number: cohort count of not-`pass` (same five pinned R241 inputs), per run, median of 3, with Mashi scored on
  its `--resolve` OUT (arm R) vs on the delivered FBX (arm O); the other four rows are scored as-is in both arms.
  Expected O = [5,5,5]; R cannot go below 5 while C1 holds (all rows `open` at best), so the round also reports the
  per-row gating reason set excluding C1 (the R241 counterfactual is NOT reapplied to the metric).
- Also recorded (report only, never a gate change): per pair the resolve action/reason, removed volume; D134
  model->UCX max before/after vs 1 m limit; [D012] budget ratio; OUT SHA-256 per run (determinism); `agr ucx` exit.
  For each `ambiguous` pair, a harness-only diagnostic of `_face_cut`: per candidate face plane of the larger piece
  the rejection reason (thin / clip error / float32 non-convex), and the swap counterfactual (cut the LARGER piece by
  the smaller one's faces) - recorded as "would change", never applied to any delivered file or kept in code.
- Decision rule: **confirmed** if in 3/3 runs Mashi R09 = pass on OUT, `intersections_after == 0`, ambiguous 0,
  controls clean as above. **refuted** if in 3/3 runs at least one native Mashi pair stays overlapping or ambiguous
  with the same pair ids and controls clean. Otherwise (mixed runs, failed control, input parity failure, budget
  stop) **inconclusive**.
- Budget pilot (disclosed, not counted): one Mashi `--resolve` run before freezing, 96.8 s wall, used only to size
  the budget. Budget: 3 runs x (3 resolve cases + 5 fresh readbacks for the scorer) within 40 min wall; zero new
  candidates (no core/tolerance change). Stop before launching a new case past the budget; partial receipt kept;
  a shortened series cannot confirm.
- Fixture: exact R241/R242 native copies `C:/x/ev_t_5a655922/r241/in/<case>/` (SHA-256 pins in the script, checked
  before and after; originals and own copies must be unchanged). Blender 5.1.2. Replay:
  `uv run --offline python docs/research/autoresearch-ucx-benchmark-r243.py NEW_EMPTY_DIR` (private FBX on this PC,
  replay limited).
- Forbidden: editing production code, checks or tolerances (`OVERLAP_EPS_M`, `MIN_THICK_M`, `gap_m` default 3 mm
  [D098], D134 1 m); writing to accepted outputs; live Max; reusing R241/R242 dumps as fresh runs; claiming R01,
  R11-R13, passages or SINTEZ acceptance.
