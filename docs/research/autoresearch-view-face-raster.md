# #173 — Raster elevation views -> model face with the #140 2D line matcher (Skolkovo, OBSERVE)

## Кратко для Артёма

(заполняется после замера; контракт ниже зафиксирован до первого счёта)

## Frozen contract (committed before any score was computed)

Card t_a85cba8b (standing #173), focus 0 (view<->face map sheet). #2001 is OPEN: Sokolniki is held out and was not
opened. Rounds #139-#172 measured the view->face cues on **vector** sheets (DXF lines #139/#140, PDF finish fills
#149/#151, PDF glass #161-#172) and one raster booklet with luma rhythm (#141 OBR22, refuted). The finish-fill cue D
needs vector fills; AGR albums often place the elevations as **Revit raster renders** with vector callouts on top.
No round has fed the confirmed #140 2D line matcher (edge F1, KPP1 0 wrong / 80) from a raster render.

**Pair (never used by #139-#172).** Skolkovo, Инженерный центр ПАО Сбербанк (`0809_BolshoyBulvar_64`, Artem's
delivered project, `C:/Users/artsafro/Desktop/!3D viz/NTR/14_Skolkovo/for ai/`): AGK album `02_album/20226-АГК...pdf`
(SHA-256 `ad37ebc6...5c29`, 26 p, dated 26.05.2026), p15 «Фасад в осях 1-7 / 7-1», p16 «Фасад в осях А-Е / Е-А»,
1:200-based, each page one embedded raster (xref 341, 2802x2322; xref 348, 1726x1598) with level marks, text and
axis bubbles inside the raster; and the architect model of the same date
`01_source/01_initial_2026-05-26/СК_ИЦ_ЦОД02_П_АР_3DView(Navisworks)forAGR(fbx).fbx` (SHA-256 `caa89dc0...7203`,
17 710 mesh objects, no materials, bbox 82.7 x 72.6 x 19.2 m). Pinned in [`fixture.json`](autoresearch-view-face-raster/fixture.json);
copies + `SHA256SUMS.txt` in `G:/Мой диск/AGR-evidence/173-view-face-raster/inputs/`.

- **GT (independent of any score).** Plan p17 (axes 1..7 left->right, А bottom .. Е top) registered to a top-down
  ray-cast height map of the model with no rotation: stair shaft at the Е edge near axes 2-3, lift canopy annex on the
  axis-7 edge between Г-Д, pit/entrance on the А edge — all three match at +X = axis 7, +Y = Е. Title convention (left
  axis -> right axis seen from outside): «1-7» = А side = az 270 (-Y); «7-1» = az 90; «А-Е» seen from the axis-7 side
  = az 0 (+X); «Е-А» = az 180. Candidates az 0/90/180/270.
- **Boxes / scale (frozen before scores).** Scale from the axis-bubble glyph centres: p15 1-7 = 46 m -> 41.73 px/m;
  p16 А-Е = 36 m (dimension `36000`) -> 31.08 px/m. Box x = columns where > 50 % of rows between ground and +17.5 m
  are non-white (< 0.93): the main facade (47.5 m / 37.7 m); attached canopies, railings and the lift outside it are
  left out (the view is narrower than the model face, so the #151 width hazard cannot fire). Ground row = the row
  with most dark (< 0.25) pixels near the drawn ground line; box height 17.5 m above it (the +17.500 mark).
- **Model.** #139 `rays.py` @ `38f7d95e` (SHA-256 checked) with one declared byte change: skip mesh objects whose
  world bbox min x > 10 m — the 42 site members `210_Прямоугольного сечения ...` seen as a line on the top-view probe
  (the building incl. the +X canopy ends at x 9.4 m). Expected 17 668 objects; any other count stops the run.
  0.2 m/px, Blender 4.4 `fd21f4b9...`. Model edges = #140 `score.mesh_edges` @ `ab33b7e4` unchanged.
- **View edges (B, primary).** Box luma resampled to 0.2 m/px (PIL BOX); Sobel magnitude; edge = magnitude above the
  view's own 85th percentile. Annotation text and level marks inside the raster are kept (no cleaning: that is the
  realistic input).
- **Score / decision.** #140 `face_score` (edge F1 with ±2 px tolerance, ±0.6 m slack, top alignment, ±2 px vertical
  shift) and #140 `decide` 0.30 / 0.10 (abstain below), unchanged.
- **Diagnostic S (pre-declared, not a keep).** Silhouette only: view mask luma < 0.93 -> rim; model occupancy -> rim;
  same score and decision.
- **Cases.** Per view full, mirror (injected, `changed_pixels` recorded; 0 = `not_exercised`), 9 synthetic crops
  25/40/60 % at 0/0.5/1.0 -> 44 rows.
- **Acceptance H173 (frozen).** B: full wrong 0 AND full correct >= 3/4; crop wrong <= 1 AND crop correct >= 15/36;
  mirror wrong <= 1 (mirror answer = GT is counted `correct`, it is the same face; another face = wrong); witness
  «7-1» full (stair tower, the most distinct view) correct; all 4 mirrors exercised. Prediction before measuring:
  refuted on coverage (rendered panel joints and annotation text have no mesh counterpart), wrong count low.
- **Not measured.** Real untitled partial views (this album has none), inner-corner / footprint-edge candidates,
  G22/KPP1/AC08/OBR22/Vatutino, Sokolniki (held out), within-face localisation, vector-fill cue D (no fills here).
- **Replay and budget.** `uv run --offline --locked --extra pdf-review python
  docs/research/autoresearch-view-face-raster/run.py C:/x/ar173/<fresh>` (pilot host, inputs mounted; upstream
  modules are read by `git show` from the pinned revisions, so fetch `research/autoresearch-standing-139` and `-140`).
  Three fresh runs (Blender import + ray cast + scoring each), byte-identical row JSON required; median / spread
  reported. One candidate (B) + one diagnostic (S); no threshold, box or edge-rule change after scores. Stop
  `inconclusive` if elapsed + 1.15 x first-run s x remaining runs > 1800 s or on any parity failure; timing stop and
  hypothesis verdict are reported separately.
- **Forbidden.** Threshold / box / percentile / GT changes after seeing scores, fixture substitution, reading
  Sokolniki outputs, editing source drawings, models, deliveries, production `src/` or other cards' files.
