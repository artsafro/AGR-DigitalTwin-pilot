# Autoresearch #181 — view -> face by id-free 3D point registration (Revit DWG inserts vs Revit FBX census)

Card t_6cb2d7d1 (standing #181), OBSERVE. Focus 0 (view <-> face map sheet). #2001 is OPEN: Sokolniki held out, not opened.

## Резюме (по-русски)

**Гипотеза H181 опровергнута (OBSERVE, ничего не принимается).** Сначала проверено следующее по списку (#179/#180 next 1):
соединить ElementId элементов на фасадах DWG с 3D-источником, где есть ElementId. Единственная пара на этой машине —
KPP1: перепись Revit-FBX `census-v001` (1306 элементов с 3D-габаритами) и альбом АС.03 R1 (L01/L02/L03). Общих
ElementId **0** (L01 0/138, L02 0/138, L03 0/83): альбом выгружен из другой версии модели, чем наш RVT. Значит,
соединение по id на KPP1 невозможно — это измеренный факт, а не догадка.

Вместо этого замерен метод без id: центры и размеры блоков на фасаде сопоставляются с 3D-габаритами элементов,
спроецированными на каждую из 4 сторон (масштаб 1, свободный сдвиг, голосование). Синтетический тест до замера
показал: проекция «насквозь» не отличает сторону от противоположной (зеркальный вид = вид с обратной стороны),
поэтому основным вариантом сделан PV — с отсечением элементов, закрытых другими (поправка A, до замера).
На KPP1 (10 полных видов, 90 обрезков, 20 возмущений; 3 свежих прогона, результаты побайтно совпали):
- **PV (основной):** полные 1 верно / 0 ошибок / 9 отказов, обрезки 26/0/64, все 20 возмущений — отказ. Порог
  (≥ 8/10 и ≥ 50/90) не достигнут. Медиана 12.0 с, разброс 0.4 с.
- **P (без отсечения, диагностика):** полные 6/0/4, обрезки 37/0/53, но зеркала 6/10 — ошибка (ожидаемо).
- Для сравнения на тех же видах: #179 E/D1 — 2/10 и 1/90.

Почему PV отказывается: верная сторона побеждает с запасом 0.35–0.51 почти везде, но доля совпавших блоков
0.47–0.62 — ниже порога 0.6: отсечение по габаритам выбрасывает и окна лицевой стороны — их закрывают габариты
наружных слоёв стен («Наружная…», вентфасад, утеплитель, перфорированные панели: в габарите проёмов нет;
из 1040 элементов на стороне остаётся 89–229). Подбор порога после замера (доля ≥ 0.4) дал бы 6/10, 51/90 и 0 ошибок — но это подгонка на
тех же данных, принимать нельзя; это готовый контракт для следующей карточки на новом объекте.

Рекомендация для шага «view↔face map sheet»: для DWG из Revit с 3D-моделью сопоставление «блоки фасада ↔ габариты
элементов» с отсечением закрытых — рабочий кандидат для **подтверждения стороны** (0 ошибок, верный победитель),
но пока не для ответа без вопроса; номер версии модели и альбома надо сверять первым (здесь id не совпали ни один).
Неотмеченные фрагменты Сокольников — по-прежнему главный тест после закрытия #2001.

## Why this cue (qualification, before the contract)

#179/#180 next (1): join DWG ElementIds to a 3D source with ElementIds. The only same-project pair on this host is
KPP1: the Revit-FBX census `census-v001` (local dump of the RVT25 copy, `*.objects.json` = per FBX object 3D bbox in
metres, `*.match.json` = object -> Revit ElementId) and the customer DWG album АС.03 R1 (L01/L02/L03).
Measured before any scoring (`C:/x/ev_t_6cb2d7d1/probe_ids*.py`): census ids 1306 (bbox) / 1766 (`elements.json`),
DWG numeric insert ids L01 138, L02 138, L03 83 — **overlap 0 in every pair**. The album was exported from a different
model version than the RVT we hold, so the ElementId 3D join is **not measurable** on KPP1 (no other DWG-elevation +
Revit-3D pair on the host: AC08 FBX is a 40 KB box, ELV/4bk/POLY63 have no DWG elevations). Live Revit: `revit_exec.py
--ping` exit 2 (2026-11-29).

The pair still carries geometry: every drawn insert has an extent (w, h) on the sheet, and every census element a 3D
bbox. Never measured: an **id-free** registration of drawn insert centres + sizes against the census bboxes projected
on each candidate face (fixed scale 1, free 2D translation). It differs from #140 B (projected FBX edges vs drawn lines,
delivered model) by using element-level points with height and size, and from #179 D1 (x only, plan symbols) by the
3D source and the z axis.

## Frozen contract (before any scoring)

- **Hypothesis H181:** with view names hidden, method P answers >= 8/10 full views and >= 50/90 crops correctly on
  KPP1 L01 + L02, with **0 wrong** over all clean cases, and every answer on a perturbation counts as wrong (gate:
  0 wrong on perturbations too). Baselines on the same views/crops: #179 E and D1 = 2/10 full, 1/90 crops, 0 wrong;
  #140 B = 22/36 L01 crops, 0 wrong.
- **Fixture (representative, frozen; preflight refuses any hash mismatch):**
  - DWG -> DXF, the #179 inputs: L01 `C:/x/kpp1/r1209/dxf/L01.dxf` `f2b6dda8e93ad7d692efbeed78520bdb2bfd981d078c06a413f64bd687006111`,
    L02 `C:/x/ev_t_12b1fbb1/dxf/L02.dxf` `59977aea4a5fa4f4433e2531ca0fca4208020e6d34ea63587d5e21e5663e2c9d`,
    L03 `C:/x/kpp1/r1209/dxf/L03.dxf` `72f9397e6d924c0595379464ff70505208730952f94fbcbe13e9751af8910406`
    (L02 copy also in `G:/Мой диск/AGR-evidence/179-view-face-elementid/dxf/`, L01/L03 in `.../180-view-face-dwg-suffix/`).
  - Census `C:/Users/artsafro/AGR-DigitalTwin/.claude/worktrees/laughing-hawking-e62961/jobs/KPP1/outputs/census-v001/`,
    groups and SHA-256 of `<group>.objects.json`: curtain `c486ee9f`, floors `2426a468`, generic `6eb1537c`,
    openings `5cdf4805`, roofs `9ef35744`, stairs_rails_equip `bbb77703`, walls_ext `46c328da` (prefixes; full
    SHA-256 of the objects files in `run.py` `CENSUS`). `walls_int` is excluded (interior). Copies go to
    `G:/Мой диск/AGR-evidence/181-view-face-pointreg/` + `SHA256SUMS.txt`.
- **Ground truth (independent of the cue):** #179 `views()` unchanged — L01 by drawn x range, L02 by hidden view name
  (`1-4`:270, `4-1`:90, `В-А`:180, `А-В`:0), view name read only to label truth. Face az = outward normal in the plan
  frame; drawn x runs along `right = (-sin az, cos az)`.
- **Frame preflight (no elevation truth):** census frame = plan frame up to translation (#139: KPP1 plan -> model is
  translation-only). Checked by registering L03 plan insert centres (mm) against census bbox centres XY (m x 1000) under
  the 8 orientations {rot 0/90/180/270} x {mirror no/yes}, translation vote, tolerance 600 mm; identity must win with
  share margin >= 0.1, else the run stops `frame_unverified` (no scoring).
- **Method P (frozen):** model points per face az: for every census bbox, `u = 1000*(c . right)`, `z = 1000*cz`,
  `w = 1000*(|dx*rx| + |dy*ry|)`, `h = 1000*dz`. Drawn points: inserts of the case (centre x, y; extent w, h, mm),
  inserts with w or h < 50 mm dropped (tags/symbols). A drawn/model pair is size-compatible if |dw| <= 150 and
  |dh| <= 150 mm. Translation vote: each compatible pair votes t = (u - x, z - y) in 200 mm bins; the best bin and its
  8 neighbours give a candidate t = median of their votes; score s(az) = share of drawn points that have a compatible
  model point within 150 mm in u and z after t. Answer argmax face only if matched distinct drawn points >= 4,
  s >= 0.6 and s - s(runner-up) >= 0.2; else abstain. Deterministic (no RNG).
- **Cases per view:** `full`; `mirror` (drawn x negated, injected); `flip` (drawn y negated, injected); 9 crops =
  fractions {0.25, 0.4, 0.6} x positions {0, 0.5, 1} of the view x span (#139/#140 rule). L01 + L02: 10 full (the
  3000 mm gap rule splits `А-В` on both sheets, as in #179), 10 mirror, 10 flip, 90 crops.
- **Expected direction:** full/crops -> truth face; mirror/flip -> abstain (any answer = wrong). Positive trigger
  witness: a full view (not a crop) — must exercise the vote (s > 0 on >= 1 face) or the run is not measured.
- **Metric:** correct / wrong / abstain per (sheet, case kind); one number = clean correct among 100 clean cases
  (10 full + 90 crops), 0 wrong is the gate. **Median of 3** fresh runs (DXF + census parsed each time),
  byte-identical decision payloads required; wall time recorded separately.
- **Keep / stop / budget:** KEEP-as-recommendation if H181 holds on all 3 runs; else refuted. Budget: 1 series of 3
  runs of P, no second candidate (a new variant = new contract). Stop at 2 h card time -> inconclusive with the command.
  No tuning after the first scored run.
- **Forbidden:** tuning thresholds after seeing scores, reading Sokolniki, using view names/ids in the method, editing
  delivered packages or other cards' files, deselecting cases.
- **Not measured here:** ElementId 3D join (0 id overlap, above); real untitled fragments (KPP1 has none); PDF albums
  (no inserts); live Revit viewports (unreachable).
- **Replay:** `uv run --offline --extra cad python docs/research/autoresearch-view-face-pointreg/run.py <new dir>`
  (pilot host: DXF + census paths above; replay limited elsewhere — census copies on Drive, edit `CENSUS_DIR`).

## Amendment A (registered before any scoring, after the synthetic test only)

Writing `test_run.py` showed a structural property of P: the census bboxes are projected **x-ray** (no occlusion),
so the projection on face az+180 is exactly the mirror of the projection on az; an injected `mirror` of a view of az
therefore registers on the opposite face with share 1.0 (`test_xray_projection_reads_a_mirror_as_the_opposite_face`).
That is the front/back ambiguity of facing walls (inner corners, courtyards) - the case the card is about. Decision,
before any KPP1 run:
- **Primary variant PV** = P + visibility: for face az a census box is dropped when its projected centre (u, z) lies
  inside the projected rectangle of another box whose back depth (min of `c . n`, `n = (cos az, sin az)`) exceeds
  its front depth (max of `c . n`) by more than 100 mm (`OCCLUDE_MM`). Occluders = the same exterior groups.
  H181 is judged on PV. Everything else (gates, cases, fixture, metric, 3 runs) unchanged.
- **P** (as frozen above) runs once as a 3-run registered diagnostic (`--variant P`); its mirror rows are expected
  to be wrong; P is not a keep basis.
- Budget: 3 runs PV + 3 runs P; no further variant on this card.

## Result (3 fresh runs per variant, byte-identical payloads)

| variant | full c/w/a | crops c/w/a | mirror / flip answers | exercised (s > 0) | wall median, spread |
|---|---|---|---|---|---|
| **PV (primary)** | 1 / 0 / 9 | 26 / 0 / 64 | 0/10, 0/10 | full 10/10, crops 85/90, pert. 20/20 | 12.003 s, 0.405 s |
| P (diagnostic) | 6 / 0 / 4 | 37 / 0 / 53 | **6/10 wrong**, 0/10 | full 10/10, crops 85/90, pert. 20/20 | 15.481 s, 0.151 s |
| #179 E / D1 (same views) | 2 / 0 / 8 | 1 / 0 / 89 | 0 | — | — |

- **H181: refuted** (bound >= 8/10 full and >= 50/90 crops with 0 wrong; PV got 1/10 and 26/90, 0 wrong).
- **Qualification (measured, not a method score):** ElementId join to the 3D census is impossible on KPP1 —
  0 common ids (L01 0/138, L02 0/138, L03 0/83 vs 1306 census bbox ids / 1766 `elements.json` ids).
- Frame preflight (no elevation truth): rot0 0.8719 vs next rot180m 0.7355 (margin 0.136 >= 0.1), identical in all
  6 runs. Census 1,040 exterior boxes; L03 plan cluster 242 points.
- PV failure mode: the truth face is the strict argmax on 8/10 full views (margins 0.35–0.51; the two small `А-В`
  halves of 17/19 inserts are the misses) but share 0.47–0.62 < 0.6. Post-hoc diagnostic
  (`diag_occl.py` in evidence, no scoring): PV keeps only 114 / 189 / 89 / 229 of 1,040 boxes on faces
  0 / 90 / 180 / 270; the front occluder is mostly an outer wall layer `walls_ext:Наружная…` (485–722 hits per
  face), then perforated curtain panels, `Вент фасад`, `Утепление` — layered walls whose bboxes are solid (hosted
  openings are not cut out of a bbox), so front-face windows are dropped together with the back face. Mirrors
  under PV: margins 0.00–0.19, all refused — the visibility filter does remove the front/back
  ambiguity that P shows (6/10 mirrors answered as the opposite face).
- **Post-hoc only (not a keep, tuned on this fixture):** PV with share >= 0.4 (+ margin 0.2, matched >= 4) would give
  full 6/10, crops 51/90, 0 wrong, 0/20 perturbations; share >= 0.3 lets 1 flip through. Margin-only gate: 8/10,
  53/90, flip 2/10 wrong. This is the contract for the next fixture, not a result.
- Not measured: ElementId 3D join (above); real untitled fragments (KPP1 has none; Sokolniki held out, #2001 OPEN);
  PDF albums (no inserts); live Revit viewports (`revit_exec.py --ping` exit 2).
- Receipts: `receipt_PV.json` SHA-256 `07c69a9e417425d2dd90eb8b1c220c25377eeefff0c64aa6d83bfd049385b4f2`,
  `receipt_P.json` `8d366fd3eb9333d9cbf6469604ea372f1b8cf486755e5939f58fa5b3b86e66fe` (runner-written CRLF bytes; Git LF blobs PV `77f8add38d6cfca1fdad6cb24d1ce4b1457f9b426973bd51168ae3a2470f2107`, P `63e76ca36402c7fb4f1a29229dcc43cdf990cc599be243822d73835ef7edf555`; harness
  SHA-256 `536ee3ddb6cae8b3c13144480c54048ee5f454291a68d6c9d925a03fab5efd73`); payloads PV `db475443bd0c0d8c…`,
  P `09ea83be20154e30…`; rows `rows_PV.json`, `rows_P.json` (run 1; runs 2–3 identical).
- Evidence `G:/Мой диск/AGR-evidence/181-view-face-pointreg/` + `SHA256SUMS.txt` (19 files, manifest SHA-256
  `7adb5d67083f6245c25dbe8b538e527685abd7fe85e8c2543268f6c96b0ca3d7`): the 7 census objects files, both run
  dirs, id-overlap probes, `diag_occl.py`. DXF inputs: #179/#180 evidence dirs.
- Replay: `uv run --offline --extra cad python docs/research/autoresearch-view-face-pointreg/run.py <new dir> --variant PV|P`
  (add `--census-dir "G:/Мой диск/AGR-evidence/181-view-face-pointreg/census-v001"` off this host; DXF paths are
  pinned to `C:/x/...`, so replay elsewhere is limited to hosts with those files).

## Next

1. PV with share >= 0.4 / margin >= 0.2 as a frozen contract on a **new** Revit-DWG + Revit-3D pair whose album and
   model are the same version (check id overlap first — it is the cheapest qualification).
2. Opening-aware occlusion (subtract hosted openings from cladding/wall boxes, or use the FBX mesh instead of bboxes)
   — the measured PV loss is cladding over windows.
3. Sokolniki blind STOP 04 transfer after #2001 closes.
