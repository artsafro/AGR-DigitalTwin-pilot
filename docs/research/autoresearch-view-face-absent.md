# #175 — Untitled views of towers that are NOT in the model (Shelkovskaya, OBSERVE)

## Кратко для Артёма

(заполняется после замера; контракт ниже заморожен до первого счёта)

## Frozen contract (committed before any score was computed)

Card t_0a823f24 (standing #175), focus 0 (view<->face map sheet). #2001 is OPEN: Sokolniki is held out and was not
opened. Rounds #139-#174 scored views of ONE building against that building's model. A real sheet often carries
several buildings (or a phase not in the package); an untitled view of a building that is not in the model must be
**asked**, never assigned. No round has measured that.

**Qualified and rejected first.** #174 next (1), Donskoy `Технические этажи-фасады.pdf` (SHA-256 recorded in the
round log): 4 pages, all panels are axonometric 3D views (Корпус 1/2/3, «С ламелями / Без ламелей»), **0
orthographic elevations** -> not eligible for any view->face matcher; not scored.

**Pair (never used by #139-#174).** A101 ЖК на Щелковском шоссе (Artem's delivered NPM, `!А101/54_shelkovskaya`):
16 single-page PDFs `Щелковская НПМ/{1..8,A..H}.pdf` (13.07.2026), each one embedded coloured raster elevation, **no
title, no axes, no level marks, no scale** — exactly the STOP 04 input class. Model = the delivered package
`Blender/0406_ShelkovskoeShosse_Vl_17_19/` `_01.fbx` (tower L: `002_Main` + 6 m base `001_Main` reaching 11 m to
-X, + glass) and `_02.fbx` (tower R: `003_Main` + glass, footprint rotated 24.8°). All SHA-256 in
[`fixture.json`](autoresearch-view-face-absent/fixture.json).

**GT (independent of any edge score, frozen here).** The 16 views are 4 towers x 4 faces (opposite faces share a
width: 1/3, 2/4, 5/7, 6/8, A/C, B/D, E/G, F/H). Per view, window-row period (autocorrelation of the luma row
profile) gives 22 storey units for 1-4 and A-D, 19 for 5-8 and E-H. The model: L total height 70.3 m = 22 x 3.195 m,
R 61.4 m = 19 x 3.23 m; footprint min-rectangles L 24.25 x 28.25, R 24.38 x 28.33 (ratio 0.859). Body width in
storey units: letters 7.41 / 8.68 (ratio 0.854, 23.7 / 27.8 m at 3.2 m) = the model towers; digits 9.40 / 10.25
(ratio 0.917, 30.1 / 32.8 m) = a wider tower type **not in this package** (the 3 other A101 phases). Hence:
A-D = tower L, E-H = tower R, **1-8 = absent** (correct output: abstain). Face: narrow views (A/C, E/G) -> faces whose
width is the short side (L090/L270, R115/R295); wide (B/D, F/H) -> L000/L180, R025/R205. Exact face only where the
base extension decides it: it lies to -X; A shows a 942 px (≈ 11.9 m) annex on the **left** = seen from -Y = L270;
C shows it on the right = L090. Opposite faces B/D, E/G, F/H are labelled as a pair only (`pair_correct` if the
answer is in the pair; the exact member is not measured). Caveat: the width class shares information with the edge
score's width fit; tower identity rests on storey count + aspect, not on edges.

- **Candidates.** 8 faces: L000/L090/L180/L270 and R025/R115/R205/R295 (normals of each tower's min-area footprint
  rectangle). One global decision over all 8.
- **Model.** #139 `rays.py` @ `38f7d95e` byte-identical (no patch), each FBX separately (no mutual occlusion),
  0.2 m/px, Blender 4.4 `fd21f4b9...`; object counts L = 3, R = 2 (any other count stops the run). Model edges =
  #140 `score.mesh_edges` @ `ab33b7e4` unchanged, cropped to occupied rows and columns.
- **View edges (B).** Box = bbox of all pixels with luma < 0.93 (whole drawing: crown to ground, annexes included).
  The only new element, needed because the views carry no scale: **per candidate**, px/m = box height / candidate
  occupied model height; resample (PIL BOX) to 0.2 m; Sobel > own 85th percentile (as #173).
- **Score / decision.** #140 `face_score` (edge F1, ±2 px, ±0.6 m slack, top alignment) and #140 `decide`
  (0.30 / 0.10) unchanged.
- **Cases (80 rows).** Per view: full, mirror (injected, per-face changed pixels recorded; 0 = `not_exercised`),
  crops 40 % at 0 / 0.5 / 1.0.
- **Acceptance H175 (frozen).** H175 = "the frozen matcher abstains on towers absent from the model and stays right on
  the present ones": absent full wrong = 0/8; absent wrong (full + mirror + crop) ≤ 1/40; in-model full wrong 0;
  in-model full correct + pair_correct ≥ 4/8; witness A full = L270 (accepted control on which the answer must fire);
  16/16 mirrors exercised. **Prediction: refuted** on the absent bounds — the absent towers share the 3.2 m storey
  grid, the pleated bays and the gold crown with the model towers, and the per-candidate height scale removes the
  height difference; I expect confident answers on some 19-storey absent views (5-8) against tower R.
- **Not measured.** Real (non-synthetic) partial views, inner-corner faces, exact member of B/D/E/G/F/H, other
  calibration projects, Sokolniki (held out), any threshold or scale rule other than the frozen one.
- **Replay and budget.** `uv run --offline --locked --extra pdf-review python
  docs/research/autoresearch-view-face-absent/run.py C:/x/ar175/<fresh>` on the pilot host (inputs mounted;
  upstream modules come from `git show` of the pinned revisions — fetch `research/autoresearch-standing-139` and
  `-140`). Three fresh runs (Blender import + ray cast + scoring each), row JSON must be byte-identical; median /
  spread of wall time reported. One candidate (B); no threshold, box, scale or GT change after scores. Runner stops
  `inconclusive_budget` if elapsed + 1.15 x first-run s x remaining runs > 2400 s; parity failure -> `parity_failed`.
  Timing status and hypothesis verdict are reported separately.
- **Forbidden.** Threshold / box / percentile / scale / GT changes after seeing scores, fixture substitution, reading
  Sokolniki outputs, editing source drawings, models, deliveries, production `src/` or other cards' files.
