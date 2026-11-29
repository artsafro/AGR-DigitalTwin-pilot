# #187 — frozen OF stack transferred unchanged to a second project (TEC26 PSU275) (OBSERVE)

## Кратко для Артёма

Проверили лучший метод из серии #181–#185 (сопоставление вставок чертежа с элементами 3D-модели + фильтр «сирот по
размеру»), **ничего не меняя**, на втором проекте — главный корпус ПСУ-275 ТЭЦ-26 (Фасады.dwg + Revit-FBX, 17 063
объекта). Результат: **0 из 4 фасадов определено, 0 ошибок, 4 отказа** (3 одинаковых прогона). Гипотеза
**опровергнута**: на KPP1 метод отвечал на 6/10 полных видов, здесь — ни на один. Безопасность сохранилась (ни одного
неверного ответа, все 6 подложенных зеркальных/перевёрнутых видов с данными — отказ; ещё 8 без входных точек не
считаются). Причина: в этом альбоме фасады собраны
вручную (блоки переименованы, `RAL7047_92` ×806), методу достаётся почти только один повторяющийся блок стеклопакета;
совпадает 10 из 67 точек (доля 0.15–0.25 при пороге 0.6), правильная сторона лишь чуть впереди (3 из 3 видов с
данными — на первом месте или делит его, но с отрывом 0–0.13 при пороге 0.2). Фасад А-Г вообще без входных точек. ElementId между
чертежом и моделью не совпадают (0 общих) — другая версия модели, как и на KPP1. Частичных безымянных видов в этом
альбоме нет. Вывод для шага `view<->face map sheet`: точечная регистрация по вставкам Revit **не переносится** на
вручную собранные альбомы; шагу нужен вход, не зависящий от блоков (линии/силуэт чертежа), а этот метод — только как
дополнительный голос, с отказом по умолчанию. Попутно: `dwg_to_dxf.py` на больших чертежах обрезает DXF (секция
OBJECTS) — для владельца инструмента. Сокольники не открывали (#2001 открыт).

## Why this fixture (pre-contract qualification, not a score)

#184/#185/#186 all named the same next step: score the KPP1-tuned stack (#183 MV + #185 size-orphan filter OF) on a
**second** Revit-album / Revit-3D pair; every card said none was on the host. Found one never used in the view->face
series: TEC26 main building PSU275 —
`C:/Users/artsafro/Desktop/!3D viz/Dima_Andrew/2_kotelnya/ИД/ТЭЦ-26 для передачи АГР/Актуальная ПД/Графическая часть/22Е56-АР2-1002-АС.02 (Главный корпус ПСУ с ЦНС)/Фасады.dwg`
(+ album `22E56-АР2-1002-AC.02-R3.dwg`) and the Revit FBX `.../2_kotelnya/26_ПСУ275_АР_МЭП_RVT22-3Dвид-{3D-artsafro}.fbx`
(124 MB, SHA-256 `79cfa836412c461549b40175cd85211a0e6af2705c5b3f2014fe7ab42673e727`).
Measured before this contract (scripts in `C:/x/ar187/probe*.py`, no matcher run):

- **DWG -> DXF:** `tools/methods/body/dwg_to_dxf.py` fails on both drawings, deterministically: AutoCAD 2025 DXFOUT
  stops inside the OBJECTS section (Фасады 74 290 174 bytes twice, R3 223 071 398 bytes); HEADER/TABLES/BLOCKS/ENTITIES
  are complete. Repair used here: keep the file up to the ENTITIES `ENDSEC`, append `0/EOF` (drops OBJECTS only).
  Repaired Фасады DXF SHA-256 `0df0b811aecde04e6334c85979f9ed8101d38168393c8376d7584a1e1fed4baf`. (Side finding for
  the tool owner, not fixed here.)
- **ElementId join: not measurable again.** FBX object names carry 13 137 Revit ids; DWG Revit-pattern block ids 44
  (Фасады) / 44 (R3) — overlap **0**. The album is a hand-assembled copy-paste (blocks renamed `RAL7047_92` x806,
  `4 часть`, numeric junk names; Revit block view suffixes are `… копия` copies reused across facades), so the
  hidden view suffix is not truth either.
- **Views with a known answer:** 4 titled full elevations `Фасад 1'-9`, `Фасад 9-1'`, `Фасад А-Г`, `Фасад Г-А`
  (R3 holds the same four twice). **No untitled fragments** (no partial views) — wall/bay on real fragments stays
  unmeasured.
- **Frozen matcher input exists but is thin:** #181 `read_inserts` keeps only Revit-pattern inserts (ID_RE): 155 rows,
  133 with extent >= 50 mm, almost all one glazing block (1044 x 1150 / 1125 x 1150 / 522 x 575 mm). Gap clusters
  (GAP 3 m): 7; per title nearest: `1'-9` 67 (+1+1+5 small), `Г-А` 8, `А-Г` 17 (all < 50 mm), `9-1'` 56 (one row).
- **3D census:** Blender 4.4 import of the FBX: 17 063 mesh objects; MV ray grid (#183, 0.05 m) 3.37-3.58 M rays per
  face, 45 s; objects with >= 1 hit per face 3620/3754/2641/2061 (cost probe only; no decisions computed).

## Frozen contract (before any scoring)

- **H187:** the #185 OF stack, *unchanged* (constants `MIN_EXTENT 50`, `SIZE_TOL 150`, `POS_TOL 150`, `BIN 200`,
  `MIN_POINTS 4`, `MIN_SHARE 0.6`, `MARGIN 0.2`, #183 ray grid `STEP 0.05 m`, `FRONT 1.0 m`, `GAP 3000`, #181 Revit-pattern
  drawn input, crop protocol 3 x 3), transfers to PSU275: on the 4 titled full views it gives **0 wrong** clean answers
  and **>= 2/4 titled views answered correctly** (a view counts as answered correctly if any of its clusters' `full`
  case is correct and none is wrong), and refuses **all** injected X-mirror / Z-flip cases that have >= 4 drawn points.
  Refuted if any clean wrong answer, or < 2/4 correct, or an injected case answered. Crops reported separately
  (not part of the gate). MV (no orphan filter) reported as the paired baseline arm.
- **Adaptations forced by the fixture (declared, not tuned):** (1) one FBX: every mesh object is a census row (MV
  visibility decides what is exterior; KPP1 used 7 exterior group FBX); (2) view label = nearest `Фасад <axes>` title
  by x to the cluster centre (titles are read only for truth, never by the matcher); (3) no L03 frame preflight
  (no plan inserts with ids) — orientation enters only through the truth below.
- **Truth (frozen):** axis-naming convention — numeric axes increase along model +x, letter axes along +y, the first
  named axis is on the viewer's left; with face az = outward normal and right vector (-sin az, cos az):
  `1'-9` -> 270, `9-1'` -> 90, `А-Г` -> 0, `Г-А` -> 180. Corroboration for `1'-9` (worker-labelled before scoring):
  the drawn glazing band groups 5 | 9 left-to-right and the low annex side match the face-270 workbench render
  (`render_faces.py`, `render_drawn.py`); `А-Г`/`Г-А` rest on the convention only (weaker; reported as such).
- **Witnesses:** positive trigger = `1'-9` main cluster (n = 67) must be exercised (share > 0); accepted control on
  which OF fires = any correct MV full case with dropped > 0, else `not_exercised`; injected = mirror/flip per cluster
  (size-only filter keeps the same drop set; refusals must come from geometry). Clusters with < 4 big points are
  `few_points` abstains and reported as **not exercised**, not as results.
- **Budget:** one candidate (OF unchanged) + MV baseline arm, 3 fresh executions (Blender import + visibility + DXF
  parse each time), 1200 s from runner start; after run 1 forecast 1.15x its time per remaining run, stop
  `inconclusive` if it cannot fit. Stability = identical decision-row digest and visibility digest across runs.
  Median and max-min of run time recorded; a timing stop is not a refutation.
- **Forbidden:** changing constants, truth, cases or gate after the first scored run; a second variant; editing the
  customer DWG/FBX (copies only, hash-checked); applying assignments to any model; opening Sokolniki (#2001 OPEN);
  touching #2075 / atlas / trainer / form files.
- **Not measured here:** real untitled fragments (none on this fixture), wall/bay localisation, ElementId join (0
  overlap), R3 album copies (same four views, would double-count), finish transfer, user-rejected outputs.
- **Replay:** inputs at `G:/Мой диск/AGR-evidence/187-view-face-psu275/` (repaired DXF + FBX copy + SHA256SUMS.txt);
  `git fetch origin research/autoresearch-standing-181 research/autoresearch-standing-183 research/autoresearch-standing-185`;
  `uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-psu275/run.py C:/x/ar187/<fresh>
  --dxf <evidence>/fasady_noobj.dxf --fbx <evidence>/psu275.fbx` (Blender 4.4).

## Round log — H187 refuted (0/4 answered, 0 wrong); stable

Contract, runner and sidecar committed and pushed at `6d52be93a4787bbe3c90d49c18ea9279db157630` before the first
scored run; that commit is `head` in the receipt. One runner invocation, 3 fresh executions (Blender import +
visibility + DXF parse each): 116.339 / 114.052 / 114.045 s (median 114.052, spread 2.294 s; Blender 80.0 s of it,
ray grid 45.2 s). Decision-row digest `cd469f1f7192…` and visibility digest `913ba348d606…` identical in all 3.
Receipt `docs/research/autoresearch-view-face-psu275/receipt.json` SHA-256
`c9b75cf8bec29f17dc4102ad27432b509a6fbf81b9594ae251947035df136b70` (evidence copy; Git LF `05ab949e42fed67e4b1f7203fb71d59cf4246839783d61e8df5a0fe64063650f`); runner Git LF `134268483fd01b8596c83e2f8f54b3d538eaecc7e4a938a04765051a49f1f462`; rows `rows_0.json`.

| Cluster (title, truth) | big pts | MV best face / share / margin | OF dropped -> share / margin | verdict (both arms) |
|---|---:|---|---|---|
| 2 `1'-9` (270) | 67 | 270 / 0.149 / 0.015 (90: 0.134) | 0 -> unchanged | abstain (gate) |
| 4 `Г-А` (180, convention) | 8 | 180 / 0.25 / 0.125 | 4 -> 0.50 / 0.25, matched 2 < 4 | abstain (gate) |
| 6 `9-1'` (90) | 56 | 90 = 270 / 0.179 / 0.0 | 0 -> unchanged | abstain (gate) |
| 5 `А-Г` (0, convention) | 0 | — | — | few_points (**not exercised**) |
| 0, 1, 3 (`1'-9` satellites) | 1 / 1 / 0 | — | — | few_points (**not exercised**) |

- **Gate:** clean correct 0/4 titled views (< 2) -> **refuted**. Clean wrong 0 (full 0/7, crops 0/63). Injected: 3
  exercised clusters x mirror/flip = 6 cases, all abstain; 8 more are few_points (not exercised).
- **Rank-1 diagnostic (not a gate):** on the 3 exercised views the true face is first or tied-first (1'-9, Г-А, 9-1'
  tie with its opposite 270) — the signal points the right way but is far below the frozen share/margin gate.
- **Positive trigger:** `1'-9` exercised (share 0.149 > 0). **Accepted control for OF:** no correct MV case exists,
  so OF collateral on a correct answer is **not measured**; OF fired only on `Г-А` (4 dropped, still abstain).
- **Mechanism (observed, not scored):** OF dropped 0 of 67 points on `1'-9` — every drawn glazing size has a model
  partner, yet the best 200 mm translation bin holds only 10 of 67: the drawn glazing grid does not register to the
  model's (revision drift or drafting simplification — not separated here).
- **Not measured:** untitled fragments (none), wall/bay, R3 album copies, ElementId join (0 overlap), Sokolniki.

Evidence: `G:/Мой диск/AGR-evidence/187-view-face-psu275/` (24 files: repaired DXF, FBX copy, run1 receipt/rows/
census, renders, probes, DXFOUT receipts/log) + `SHA256SUMS.txt`
`dd473b1fdc2ad249c99ae72a050e62b9e4f541571c36b2dfa573b5f6a2442fa3`.

## Recommendation for the `view<->face map sheet` step (measured so far)

Point registration of Revit inserts (#181/#183/#185) is a **safe but non-transferring** voter: 59/100 on KPP1, 0/4 on
PSU275, 0 wrong on both. It must not be the step's only input; it can stay as a corroborating vote behind an abstain
default. The step needs an input that exists on hand-assembled albums: drawn line work / silhouette (the #140 line
matcher family) or the glazing-group rhythm (the 5 | 9 pattern that identified `1'-9` by eye here).
