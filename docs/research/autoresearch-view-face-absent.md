# #175 — Untitled views of towers that are NOT in the model (Shelkovskaya, OBSERVE)

## Кратко для Артёма

Проверили новый случай для шага «view<->face map sheet»: на листе несколько зданий, а в модели — только часть из
них. Взяли сданный объект А101 «Щелковское шоссе»: 16 фасадов без подписей, осей и масштаба (4 башни по 4
фасада), а в пакете модели только 2 башни. Значит, 8 видов показывают башни, которых в модели нет, и правильный
ответ для них — «спросить». Метод линий #140 оставлен как был; новое только одно: масштаб вида берётся из высоты
каждой грани-кандидата (у видов нет масштаба). 3 свежих прогона байт-в-байт одинаковы, ~35 с каждый.

- **Чужие башни: 6 уверенных ошибок из 40.** Полные виды: 7 из 8 — воздержание (вид шире любой грани модели), но
  вид «7» отдан грани L090 (0,735 против 0,596). Вырезки 40 %: 4 ошибки из 24 — все на краю с низкой
  пристройкой, которая похожа на пристройку башни L (до 0,94).
- **Свои башни: 2 верных из 8 полных, 0 ошибок, 6 воздержаний.** Верно A (L270) и C (L090) — их решает
  пристройка. Остальные 6 — близнецы: все грани обеих башен дают 0,80–0,90, разрыв < 0,10; у B и D лидирует
  грань **другой** башни (R205), так что воздержание здесь спасло от ошибки.
- **Гипотеза H175 опровергнута** (как и предсказано): нижние границы для чужих башен и охвата своих не выполнены.

Вывод (измерено, OBSERVE): перед сопоставлением вида с гранью шаг должен сначала определить, **какое это здание и
есть ли оно в модели** (число этажей по ритму окон + пропорции пятна против каждой башни пакета) и спрашивать, если
ни одна башня не подходит. Сам по себе метод линий на листе с похожими башнями отвечает на чужие здания. Код в
продукт не вносился.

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

## Result — H175 REFUTED (OBSERVE, nothing applied)

Measured at contract commit `01969699140ce56b7d8be029e1ecabe7d8d0d0f8` (runner, fixture and tests unchanged after it).
Donskoy PDF rejected before scoring: SHA-256 `ec1214de8edddad3448bf08819874fa50bc800d54636e38cb6fc374fbcefc2ea`.
CPython via `uv run --offline --locked`, Blender 4.4 `fd21f4b9...`. Status `finished`; three fresh runs (Blender
import + ray cast + scoring each), row JSON byte-identical (`3a90d1f0...b931` x3); wall 36.021 / 35.429 / 34.331 s,
median 35.429 s, spread 1.690 s. Objects L = 3, R = 2 (checks passed); rays npz L `65a6d344...e22d`, R
`eed715a3...f841`. Model faces (occupied): L000/L180 28.6 m, L090/L270 35.6 m (tower + 11 m base extension),
R025/R205 28.6 m, R115/R295 24.6 m; heights L 70.4 m, R 61.4 m. Receipt:
[`receipt.json`](autoresearch-view-face-absent/receipt.json) (runner-written SHA-256
`0314af5b67e90b5a0810b47be112c1c2abd77b1856643ea4a2a6ab81a552f68e`; Git LF
`fbf04eb8c9c054f0729bca392269a92e70f7e456412df99bcca6fb5f3693faa4`); evidence
`G:/Мой диск/AGR-evidence/175-view-face-absent/` + `SHA256SUMS.txt` (38 files incl. the 16 PDFs and 2 FBX, manifest
`f2a20ee4484fc2e7831a56aa8ffc3428196162027e9a25eb0ebc3f4aeb18e312`).

| Class (rows) | correct | pair_correct | wrong | abstain |
|---|---|---|---|---|
| absent full (8) | – | – | **1** | 7 |
| absent mirror (8, injected, all exercised) | – | – | 1 | 7 |
| absent crop 40 % (24) | – | – | **4** | 20 |
| in-model full (8) | **2** | 0 | **0** | 6 |
| in-model mirror (8, injected, all exercised) | 0 | 0 | 2 | 6 |
| in-model crop 40 % (24) | 2 | 0 | 0 | 22 |

Checks (frozen): absent full wrong 0 ✘ (1); absent wrong ≤ 1/40 ✘ (6); in-model full wrong 0 ✔; in-model full
correct + pair ≥ 4 ✘ (2); witness A full = L270 ✔ (0.873 vs 0.538); mirrors exercised 16/16 ✔. Verdict: **refuted**
(three bounds failed). The prediction (refuted on the absent bounds) held; in-model coverage was also worse than the
bound.

What happened (not hidden):
- **Width veto works on most absent full views.** With the height-derived scale, 7 of 8 absent full views are wider
  than every model face and get no score at all (-1 for all 8 faces). The exception is 19-storey `7` (and `5`, which
  only abstained on margin 0.095): the base extension makes L090/L270 35.6 m wide, so the wide absent tower fits there
  -> `7` = L090 (0.735 vs 0.596), its mirror = L270.
- **Absent crops answer at the annex end.** All four absent crop errors are 40 % crops at the end where towers 1-4
  have a low annex: they score 0.80-0.94 on L's base-extension end (L090/L270). A low annex is a strong edge cue but
  not unique across the buildings on one sheet.
- **Twin towers cannot be separated by edges.** B, D, E, F, G, H score 0.80-0.90 on several faces of BOTH towers
  (runner-up gaps 0.009-0.015); for B and D (tower L) the best face is R205 — a different tower. The 0.10 margin
  abstains and so avoids wrong-tower answers, but coverage is 2/8.
- **Mirrors.** Mirrored A/C go to the opposite narrow face (L090/L270) with the same score as the true view: the
  annex flips sides; counted wrong under the #173 convention; flagged, not hidden.

Not measured: real untitled partial views, inner-corner faces, exact member of B/D, E/G, F/H, a building-identity
gate (storey count / footprint aspect — it was used to make the GT here, so measuring it on this pair would be
circular), other calibration projects, Sokolniki (held out, #2001 open), threshold sensitivity.

Recommendation for the shared OKS step 'view<->face map sheet' (measured part): run a **building gate before the
face matcher** on any sheet that may show more than one building — the step must decide which model building (or
none) a view shows, and ask when none fits; then match faces only inside that building. The line matcher alone gave
6 confident wrong answers on 40 views of buildings that are not in the model, and on near-identical twin towers it
only answers where a unique annex decides (2/8). Keep the 0.30 / 0.10 abstain rule; it prevented every wrong-tower
answer among the in-model views here.
