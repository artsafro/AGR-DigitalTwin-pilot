# #189 — #188 PSU275 line transfer: idle replay + re-frozen budget (OBSERVE)

## Кратко для Артёма

(заполняется после измерения)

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

(filled after runs)
