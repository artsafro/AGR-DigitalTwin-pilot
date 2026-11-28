# #173 — Raster elevation views -> model face with the #140 2D line matcher (Skolkovo, OBSERVE)

## Кратко для Артёма

Проверили на новом сданном объекте (Сколково, Инженерный центр Сбербанка: альбом АГК + модель архитектора той же
даты), работает ли сопоставление «вид фасада -> грань модели» по линиям (#140), если фасады в альбоме — **растровые
рендеры** Revit с отметками и подписями поверх, а не векторные чертежи. Подписи видов закрыты, ответ берётся
только из картинки и модели. 3 свежих прогона дали байт-в-байт одинаковый результат (около 100 с каждый).

- **Полные фасады: 4 из 4 верно, 0 ошибок.** Включая противоположные пары (1-7 / 7-1, А-Е / Е-А).
- **Зеркальные виды (подставные): 4 из 4 — воздержание.** Метод не путает фасад с его зеркалом.
- **Вырезки 25–60 % ширины: 6 верно / 1 ошибка / 29 воздержаний.** Порог «≥ 15 верных из 36» не выполнен, поэтому
  **гипотеза H173 по замороженному критерию опровергнута** (по охвату вырезок). Единственная ошибка: левые 60 %
  фасада 1-7 отданы противоположному фасаду 7-1 (0,63 против 0,51).
- Силуэт без внутренних линий (диагностика S) не работает совсем: 0 ответов из 44.

Вывод для шага OKS «view<->face map sheet» (измерено, OBSERVE): для растровых фасадов альбома линии рендера можно
сравнивать с рёбрами модели как есть, без очистки подписей, и **полные виды отвечать автоматически** (здесь 4/4, на
KPP1 по DXF 3/4, 0 ошибок в обоих). Узкие и частичные виды — почти всегда «вопрос»: 29 из 36 воздержаний и одна
уверенная ошибка на противоположный фасад, поэтому частичный вид без подписи нельзя отдавать без подтверждения.
Задача STOP 04 (безымянные частичные виды внутреннего угла) этим признаком не решается. Код в продукт не вносился.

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

## Result — H173 REFUTED on crop coverage; full views 4/4, 0 wrong (OBSERVE, nothing applied)

Measured at contract commit `12da96f97c77e51259c1825288c953da8cf95ec0` (runner, fixture and tests unchanged after
it; runner SHA-256 in the receipt). CPython via `uv run --offline --locked`, Blender 4.4 `fd21f4b9...`. Status
`finished`; three fresh runs (Blender import + ray cast + scoring each), row JSON byte-identical
(`cb5818b05e6f...` x3); wall 100.249 / 100.027 / 99.545 s, median 100.027 s, spread 0.704 s; loaded workstation.
Model: 17 668 objects after the frozen skip (count check passed), 6.64 M tris, rays npz `c403462c...a9d` (identical
in all runs). Receipt: [`receipt.json`](autoresearch-view-face-raster/receipt.json) (SHA-256
`60819552ac358f9e6ed7804cfe5219cd46d70cb4ee385beba7962c28cb8f2213`); evidence
`G:/Мой диск/AGR-evidence/173-view-face-raster/` + `SHA256SUMS.txt` (20 files, manifest
`2f9edbc360490bc367f6e32b141b9fed4dc069f98e3a3a65093f74e94bfd9df3`: inputs, run JSON, rays npz, Blender logs,
top-view GT probe and the extracted rasters).

Correct / wrong / abstain (44 rows):

| Class | KPP1 DXF #140 (ref.) | **B, raster (this pair)** | S, silhouette (diag.) |
|---|---|---|---|
| full (4) | 3/0/1 | **4/0/0** | 0/0/4 |
| synthetic crops (36) | 22/0/14 | **6/1/29** | 0/0/36 |
| mirror, injected (4, all exercised: 2984-4436 changed px) | abstain 5/5 exercised | **0/0/4** | 0/0/4 |

Checks (frozen): full wrong 0 ✔; full correct ≥ 3 ✔ (4); crop wrong ≤ 1 ✔ (1); **crop correct ≥ 15 ✘ (6)**; mirror
wrong ≤ 1 ✔ (0); witness «7-1» full correct ✔ (0.65 vs 0.48); mirrors exercised 4/4 ✔. Verdict: **refuted** (one
coverage bound failed). The prediction (refuted on coverage, low wrong count) held; the full-view result was better
than predicted.

What happened (not hidden):
- Full-view margins: 1-7 0.79 vs 0.69 (opposite face 90 second), 7-1 0.65 vs 0.48, А-Е 0.84 vs 0.70, Е-А 0.74 vs
  0.64. Three of four runners-up are not the opposite face; margins 0.10-0.17 are thin (1-7 at 0.10 exactly passes).
- The one wrong: `1-7 partial60@0.0` -> az 90 (0.63 vs 0.51), the opposite face with the same panel grid.
- Crops: all four faces score 0.4-0.9 on narrow crops — the rendered panel grid (1.2 m cassettes on every side)
  matches every face; the margin rule then abstains. Correct crops come only from 7-1 (stair tower / glazing band).
- S (silhouette rim only) scores 0.06-0.40 everywhere, no answer: the outline of a box building carries no side
  identity at this scale.
- Model face widths 57.6-58.0 m vs drawn main facades 47.5 / 37.7 m: the face includes the canopy annex and
  residual site geometry; the view is narrower and slides inside the face, as intended by the box rule.

Not measured: real untitled partial views (none in this album), inner-corner / footprint-edge candidates, the
vector-fill cue D (no fills), G22/KPP1-raster/AC08/OBR22/Vatutino, Sokolniki (held out, #2001 open), within-face
localisation, threshold sensitivity (no threshold search was done).

Recommendation for the shared OKS step 'view<->face map sheet' (measured part): accept raster album elevations as
input to the #140 line matcher without cleaning annotations; auto-answer only full views (0 wrong here and on KPP1),
keep the 0.30 / 0.10 abstain rule, and route every partial or narrow view, and every view whose runner-up is the
opposite face within 0.15, to a 2-candidate question. Do not use silhouette alone.
