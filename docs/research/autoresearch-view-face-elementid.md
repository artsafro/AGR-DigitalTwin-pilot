# Autoresearch #179 — view -> face by Revit ElementId join (DWG sheet blocks)

Card t_12b1fbb1 (standing #179), OBSERVE. Focus 0 (view <-> face map sheet). #2001 is OPEN: Sokolniki held out, not opened.

## Резюме (по-русски)

**Гипотеза H179 опровергнута (OBSERVE, ничего не принимается).** Новый, ранее не замеренный признак: при экспорте
листов Revit в DWG каждый блок называется `<семейство>-<ElementId>-<имя вида>`. Имя вида (= заголовок) скрыто;
метод соединяет ElementId элементов на фасаде с теми же ElementId на плане (L03) и по паре «x на фасаде ↔ точка
на плане» восстанавливает направление вида. На КПП1 (L01 + L02, 10 кластеров видов, 90 обрезков) замороженный
метод E: полные виды 2/10 верно, 0 ошибок, 8 отказов; обрезки 1/90 верно, 0 ошибок; все 30 возмущений
(зеркало / перемешанные id / чужие id) — отказ. Порог гипотезы (≥ 7/8 полных и ≥ 50/72 обрезков) не достигнут.
Диагностика D1 (фиксированный масштаб, голосование по 4 граням) даёт те же 2/10 и 1/90 при 0 ошибок, но на всех
6 полных видах с явным победителем побеждает верная грань; мешает шум: план показывает символ элемента, а не его
фасадную проекцию (≈ 40 % пар вне полосы 600 мм), а в обрезках победитель неверен в 14 из 35 случаев.
Попутное наблюдение (не замер метода): во всех 10 кластерах суффикс имени блока даёт имя вида Revit
(L02 — с осями «Ф_1-4»), то есть для DWG из Revit заголовок вида восстанавливается даже без подписи на листе.
Рекомендация для шага «view↔face map sheet»: для DWG из Revit сначала читать имя вида из суффиксов блоков
(детерминированно, отказ при отсутствии осевого/сторонного токена); соединение по ElementId — только как
подтверждение направления полного вида, не для фрагментов; для фрагментов нужен 3D-источник с ElementId
(Revit FBX/IFC), а не символы плана.

## Result (3 fresh runs per variant, byte-identical payloads)

| variant | full correct/wrong/abstain | crops c/w/a | mirror / shuffle / foreign | wall median, spread |
|---|---|---|---|---|
| E (frozen) | 2 / 0 / 8 | 1 / 0 / 89 | 10/10, 10/10, 10/10 abstain (side gate exercised 3) | 9.127 s, 0.518 s |
| D1 (diagnostic) | 2 / 0 / 8 | 1 / 0 / 89 | 10/10, 10/10, 10/10 abstain (side gate exercised 2) | 8.686 s, 1.304 s |

- **H179: refuted** (bound >= 7/8 full and >= 50/72 crops; got 2/10 and 1/90). 0 wrong on all clean cases.
- Views: the 3000 mm gap rule split `А-В` into two clusters on both sheets (21+60 and 23+57 inserts), so 10 full
  views instead of 8; purity 1.0 everywhere. Plan join: 80 numeric ids on the main L03 plan view; 15–27 joined pairs
  on the long views, 3–6 on `А-В`.
- E failure mode: free 3-parameter RANSAC accepts degenerate consensus sets (scale 0.03–1.58) — `fit_gate` 6/8.
  Where it answers (`1-4` on both sheets) scale 1.0003–1.0056, median residual 12–25 mm.
- D1 diagnostic (post-hoc counts on its rows, not a keep): strict argmax = truth on 6/6 full views with a winner
  (margins 0.27–0.52), 3 ties (`А-В`), 1 without pairs; crops strict argmax 21 truth / 14 other / 22 ties /
  33 no vote. Mirrors put the argmax on the opposite face in 7/10 (side gate refuses); the `foreign` control is not
  clean — ElementId+1 is often a sibling element created next to it (3/10 strict winners).
- **Not measured:** real untitled fragments (KPP1 has none; Sokolniki held out, #2001 OPEN); PDF albums (no ids);
  AC08 (`ac08.dxf` exploded, 1 insert); a join to a 3D model with ElementIds (no Revit FBX/IFC with ids for KPP1).
- Receipts: `receipt_E.json` SHA-256 `8f71fe7c4885cd4752ef711ab43e785282a83bda87ee563b9e5c8d18409ac25b`,
  `receipt_D1.json` SHA-256 `a7082f04f0bf549c4c52bada704d937886f6e5d00b55cf700b8b289b379b41a2`
  (harness SHA-256 prefix `9e120831c76c5dd9`; runner-written CRLF bytes — Git LF blobs: E
  `b82e9d34ac8e060695ca21f04750a669c94aa0e00632b1df9ac56bd2625d2942`, D1
  `a5481a8ce11b488b51ae8943b7fb18cb43d7ae800be964e3e4e5d0eb3fa79844`); rows `rows_E.json`, `rows_D1.json` (run 1; runs 2–3 identical).
  Evidence `G:/Мой диск/AGR-evidence/179-view-face-elementid/` + `SHA256SUMS.txt` (11 files, manifest
  `d2255554b544067d4a950092dfee9d7585e824f38d691f96df5ee788cd443bd0`), incl. the L02 DXF.
- Replay: `uv run --offline --extra cad python docs/research/autoresearch-view-face-elementid/run.py <new dir> --runs 3 --variant E|D1`
  (preflight checks the three DXF hashes; replay limited off the pilot host). A first E series before the D1 code was
  added (`C:/x/ev_t_12b1fbb1/r1`) gave the same payload `05f6ce595c142c14…` x3.

## Next

1. Join DWG ElementIds to a **3D** source with ElementIds (Revit FBX/IFC of a project that also has a Revit DWG
   elevation sheet) and use the element's 3D bbox centre — removes the plan-symbol noise that sank crops.
2. Measure the DWG block-suffix view name as a cue on a second Revit-DWG album with untitled fragments
   (coverage + axis/side token rate), with a swapped-name control (#177 showed names are not self-verifying).
3. Sokolniki blind STOP 04 transfer after #2001 closes.

## Why this cue

Rounds #139–#178 measured image/line/finish/keyplan/metadata cues on PDF and DXF line work; all left untitled
partial views unanswered or unsafe. Never measured: Revit's DWG sheet export names every INSERT block
`<family type>-<ElementId>-<view name>` (seen on KPP1 L01/L02/L03 block tables while choosing the target; no scoring
was done before this contract). The view-name suffix is the title and is **hidden**: the method uses only the
ElementId and the block geometry. The same ElementId on the plan sheet gives the element's plan position, so each
drawn view carries pairs (drawn x, plan point) and

    x_view = c1 * Px + c2 * Py + b,   right = (c1, c2),   n = outward normal with right = (-n) x Z

recovers the view direction with no title, axes, keyplan or image matching — for a crop too, as long as it holds
enough identified elements.

## Frozen contract (before any scoring)

- **Hypothesis H179:** on KPP1 sheets with view names hidden, the ElementId join answers >= 7/8 full views and
  >= 50/72 synthetic crops correctly, with **0 wrong** over all clean cases (full + crops), and abstains on every
  exercised mirror. Baseline to beat on the same crops: #140 2D line matcher B = 22/36 on L01 crops, 0 wrong.
- **Fixture (representative, frozen):** KPP1 Revit sheet exports (source DWG SHA-256 in
  `G:/Мой диск/AGR-assets/KPP1/source/SHA256SUMS.txt`):
  - L01 elevations `C:/x/kpp1/r1209/dxf/L01.dxf` SHA-256 `f2b6dda8e93ad7d692efbeed78520bdb2bfd981d078c06a413f64bd687006111` (the #139/#140 file);
  - L02 colour elevations, converted by `tools/methods/body/dwg_to_dxf.py` to `C:/x/ev_t_12b1fbb1/dxf/L02.dxf`
    SHA-256 `59977aea4a5fa4f4433e2531ca0fca4208020e6d34ea63587d5e21e5663e2c9d`;
  - L03 plan `C:/x/kpp1/r1209/dxf/L03.dxf` SHA-256 `72f9397e6d924c0595379464ff70505208730952f94fbcbe13e9751af8910406`.
  Preflight refuses any hash mismatch.
- **Ground truth (independent of the cue):** #139 fixture — faces az {0, 90, 180, 270} in the plan frame
  (KPP1 plan -> model is translation-only, #139), view az from facade title + axis bubbles:
  L01 by x range `gt_by_axis_x_mm`; L02 by view name `1-4`:270, `4-1`:90, `В-А`:180, `А-В`:0
  (L01 `Южный/Северный/Западный/Восточный` map to the same four by their x ranges). The view name is read only to
  label the truth.
- **Views:** clusters of insert-geometry centres along drawn x with gaps > 3000 mm (#139 `auto_gap_x`), separately per
  sheet; purity = share of the majority hidden view name (reported, must be 1.0). Plan points: the largest gap cluster
  on L03 (one plan view), id -> mean bbox centre.
- **Cases per view:** `full`; `mirror` (drawn x negated, injected); 9 crops = fractions {0.25, 0.4, 0.6} x
  positions {0, 0.5, 1} of the view x span (#139/#140 rule), crop keeps inserts whose centre lies inside.
  L01 + L02: 8 full, 8 mirror, 72 crops.
- **Method E (frozen):** pairs for numeric ElementIds in both view and plan; RANSAC (seed 179, 500 draws of 3,
  inlier |residual| <= 600 mm) then least squares on inliers. Answer the nearest face az only if
  distinct plan points >= 4, inliers >= 0.6 of pairs, |scale - 1| <= 0.05, angle to the face <= 10 deg,
  median |inlier residual| <= 300 mm, and the **side gate**: the mean of the joined plan points projected on n lies
  on the n side of the plan footprint centre (bbox of all plan points). Else abstain.
- **Perturbations (expected direction):** `mirror` -> abstain (fit flips to the opposite face, side gate refuses;
  counted exercised only if the fit itself passed); `shuffle` (plan id -> point permuted, seed 179) -> abstain;
  `foreign` (all view ids + 1) -> abstain (no join). Any answer on a perturbation = wrong.
- **Not measured here:** real untitled fragments (KPP1 has none; Sokolniki held out), PDF-only albums (no ids, #177),
  non-Revit DWG (AC08 `ac08.dxf` has 1 insert — exploded; not applicable), model join without a plan sheet
  (needs a Revit FBX/IFC with ElementIds).
- **Metric:** correct / wrong / abstain per (sheet, case kind); one number = clean correct among all clean cases,
  0 wrong is the gate. **Median of 3** fresh runs (parse from DXF each time), byte-identical decision payloads
  required; wall time recorded separately.
- **Keep / stop:** KEEP-as-recommendation if H179 holds on all 3 runs; else refuted. Budget: 3 runs + 1 diagnostic,
  stop at 2 h card time. No tuning after the first scored run; a second variant would be a new contract.
- **Forbidden:** tuning thresholds after seeing scores, reading Sokolniki, editing delivered packages or other
  cards' files, using view names in the method.
- **Replay:** `uv run --offline --extra cad python docs/research/autoresearch-view-face-elementid/run.py <out dir>`
  (inputs on the pilot host; replay limited elsewhere).

## Diagnostic D1 (registered after the E series, before running D1; not a KEEP basis)

The E series (below) abstains mostly at `fit_gate`: the free 3-parameter RANSAC fit accepts degenerate 3-point
consensus sets (scale 0.03-1.58) while the true face fits the inliers at scale 1.00. D1 removes the free scale and
angle: for each face az in {0, 90, 180, 270}, residuals `e_i = x_i - P_i . right(az)`, offset `b = median(e)`,
inliers `|e_i - b| <= 600 mm`; answer the face with the highest inlier share only if inlier distinct points >= 4,
share >= 0.6, share minus runner-up share >= 0.2, and the same side gate; else abstain. Same views, cases,
perturbations and inputs; 3 fresh runs; `--variant D1`. D1 is a diagnostic for the next card's contract — a
positive D1 is `inconclusive` for H179, not a keep.

## Result details

See «Result (3 fresh runs per variant …)» above.
