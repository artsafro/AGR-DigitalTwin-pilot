# #189 — #188 PSU275 line transfer: idle replay + re-frozen budget (OBSERVE)

## Кратко для Артёма

**H189: не определено** (`inconclusive`, `primary_not_exercised`). Точный повтор #188 снова упёрся в 150 с. С новым
бюджетом (900 с на пару) все три пары завершились и дали побайтно одинаковый результат (медиана 221,1 с, разброс
1,2 с: Blender ≈ 90 с, DXF + растр + оценка ≈ 129 с). Но ни один из двух методов не смог даже оценить ни одного
кандидата: на всех 4 фасадах нарисованный вид **шире модели** (122–135 м против 113–117 м, допуск 1,2 м), поэтому все
16 оценок = −1 и оба метода отказываются на 4/4 (0 ошибок, 8/8 подставных отражений отклонены). Значит, на ПСУ‑275
метод по 2D‑линиям не проверен, а не опровергнут. Для шага «лист привязки вид↔фасад»: при таком расхождении габаритов
метод обязан отказаться и спросить — так он и сделал; автоматически отделку не переносить. Сокольники не открывали
(#2001 открыт).

## Frozen protocol (committed before any run)

- **Hypothesis H189 = H188, bounds unchanged:** the #140 2D line matcher (arm B) on the four real titled PSU275
  elevations, titles withheld, gets **>= 2/4 correct**, more than #139 V1 roofline (arm A), **0 wrong**, and every
  exercised mirror/flip injection refused. Fixture, truth azimuths, windows, layer exclusions, Blender pin, 0.6 m slack,
  0.30 floor / 0.10 margin and both scorers are exactly those of [#188](autoresearch-view-face-psu275-lines.md)
  (runner SHA-256 `6aa5fc5a3f1025319f6b3f9611b31c2016a0da95e86771ed1723d6b7c2ecbab2`, source manifest
  `dd473b1fdc2ad249c99ae72a050e62b9e4f541571c36b2dfa573b5f6a2442fa3`). Confirmation would still not authorize a
  production command, bay-level binding or finish transfer.
- **R0 — exact #188 replay** (its next step 1), unchanged command and 150 s/600 s budget:
  `uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-psu275-lines/run.py tmp/ar189-r0`.
  If R0 finishes all three pairs it is the result and R1 is not run.
- **R1 — only if R0 stops on budget:** [`run.py`](autoresearch-view-face-psu275-lines-r189/run.py) loads the #188
  runner by SHA-256 and calls its `measure` **unchanged** (same pair JSON, same digests); the only differences are the
  budget and timing records. Budget frozen now from #188's measured pair (> 150 s, Blender < 110 s) and the card time:
  **900 s per pair, 3600 s total; after pair 1 continue only if elapsed + 2 x 1.5 x pair-1 <= 3600 s**. Stage timings
  (Blender call, downstream = DXF + raster + both scorers) go to `timing-N.json`, outside the digested pair file. The
  inner 110 s Blender timeout of #188 is kept; hitting it is `pair_error` = inconclusive. Three fresh pairs must have
  byte-identical pair JSON; decision block identical to #188 (`decide`, tested against the #188 bounds).
- **One series only:** R0 once, R1 at most once. No tuning, no threshold or slack change, no view selection after
  scores. A budget stop is inconclusive for the run, not a hypothesis outcome.
- **Positive witness / controls:** primary `1'-9` (270) must have ink and a scored true candidate, else
  `primary_not_exercised`. Injected mirror/flip counts reported per state; zero-change injections `not_exercised`.
  Active collateral control = native correct A cases, if any; else reported "none". Wrong-direction candidates are the
  negatives, not user-rejected deliveries (no rejected PSU275 view exists) - calibration against Artem rejections is
  **not measured** here.
- **Do not:** open Sokolniki (#2001 OPEN), touch #2075 / atlas / form / trainer files, edit native originals or
  delivered packages, repair converters.
- **Not measured:** real untitled inner-corner fragments, within-face localisation, PDF extraction, STOP 04.
- **Replay** (pilot evidence mount + Blender 4.4; `git fetch origin research/autoresearch-standing-139
  research/autoresearch-standing-140`): `uv run --offline --locked --extra cad python
  docs/research/autoresearch-view-face-psu275-lines-r189/run.py tmp/ar189-r1` (nonexistent output directory).

## Round log

Protocol and runner frozen at `29fa8bd61a4fb445684a4ba501f80307ba7f3cc4` before either run. Source/staged input hash
pre-/postflight passed in both runs. Evidence: `G:/Мой диск/AGR-evidence/189-view-face-psu275-lines-budget/`
(`SHA256SUMS.txt` SHA-256 `86b6656f49d8722c6b060090d66bb0b4a4ae7135935df280b7148581a4f8b502`, 13 files: both
receipts, pair/timing JSON, Blender and driver logs).

- **R0 (exact #188 replay):** `pair_timeout` again, pair 1 150.014 s, total 151.298 s, 0/3 pairs. Machine was not
  the cause: R1 shows a pair needs ~221 s. Receipt `r0/receipt.json` in the evidence folder (not committed: search-noise allowance)
  SHA-256 `25f671cc3abf45a6c289f162c096239db8225279d0993a699535200799c5ca65`.
- **R1 (re-frozen budget):** status `finished` for the series, 3/3 pairs, pair JSON byte-identical
  (`0a41e9dd0720fd952ce3a5844ccdc8ce974c01a0d87843dcbf360b33e1826dc0` x3), wall 220.320 / 221.125 / 221.544 s,
  median 221.125 s, spread 1.224 s, total 664.327 s. Stages per pair: Blender 90.135 / 89.519 / 91.129 s, downstream
  128.697 / 129.962 / 128.920 s. Forecast after pair 1 fit (220 + 2 x 330 < 3600). Receipt
  [`receipt.json`](autoresearch-view-face-psu275-lines-r189/receipt.json) SHA-256
  `208a792af79596a2469024acb8a489d8891e2f8579f5a35759c37ae22fe5855d`.
- **Scores:** every A and B score on every view and candidate is −1.0 (unscorable). Clean: A 0/0/4 and B 0/0/4
  (correct/wrong/abstain), accuracy undefined, abstain 4/4. Injected: 8/8 refused per arm, 0 `not_exercised`
  (mirror/flip changed 173 882–250 134 ink pixels). Primary `1'-9` has ink (135 128 px) but its true candidate is
  −1 → decision `primary_not_exercised` → H189 **inconclusive**. Active collateral control: none (no native correct A).
- **Cause (read from the receipt, not tuned):** after the 2 m height trim the drawn view rasters are 1350 / 1221 /
  1275 / 1321 px wide (`1'-9`, `Г-А`, `А-Г`, `9-1'`) at 0.1 m, the model silhouettes 1170 (90/270) and 1132–1133
  (0/180) px. Both scorers return −1 when the view is wider than the model + 2 x 6 px slack (`slide` length gate,
  `face_score` then has no valid x offset). Views are also 67.6–77.8 m tall vs a 71.1 m model. The #187 coarse windows thus hold
  5–22 m of drawn extent beyond the FBX silhouette (neighbouring line work, ground/annotation lines not caught by the
  frozen layer list, or scope differences - not separated here). Segment counts per window: 285 657 / 890 360 /
  667 119 / 518 360 of 2 363 958.
- **Hypothesis result:** inconclusive. **Review readiness:** OBSERVE result, no product change; nothing kept for
  production.

## Recommendation for the 'view<->face map sheet' step (measured so far)

- On PSU275 both block-based MV/OF (#187: 0/4, 0 wrong) and line-based A/B (#189: 0/4, 0 wrong, unscorable) abstain;
  the step must keep "abstain → ask" and must not transfer finishes on this album.
- A line-based scorer needs an independent view-extent bound before it can be scored (e.g. axis-bubble span or the
  facade's outermost wall lines); measuring that is a new frozen candidate, not a tweak of this one.
- Cost: ~221 s per fresh PSU275 pair (Blender 41%, DXF/raster/scoring 59%); a future series must budget >= 900 s/pair
  or reuse a hash-pinned ray dump with an explicit parity proof.

## Checks and scope

- Runner tests written with the runner (not RED-first; the runner only wraps the SHA-pinned #188 `measure`).
- Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --locked --extra cad pytest -q -p no:cacheprovider
  --basetemp C:/x/pt_t_1fce7536 docs/research/autoresearch-view-face-psu275-lines-r189/test_run_r189.py
  docs/research/autoresearch-view-face-psu275-lines/test_run.py tests/test_search_noise_1614.py
  tests/test_scratch_input_guard.py tests/test_blender_exit_code_guard.py` → 209 passed. Pilot guards:
  `bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` → GREEN.
- `test_real_repo_measure_dropped_against_the_cut` failed by one file (2293 vs 2292) while the R0 receipt was
  committed; origin/main passes. R0 receipt kept in the evidence folder only, test green after.
- Full suite: deferred to merge batch (rule 68).
