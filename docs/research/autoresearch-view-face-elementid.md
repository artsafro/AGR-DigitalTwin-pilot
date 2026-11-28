# Autoresearch #179 — view -> face by Revit ElementId join (DWG sheet blocks)

Card t_12b1fbb1 (standing #179), OBSERVE. Focus 0 (view <-> face map sheet). #2001 is OPEN: Sokolniki held out, not opened.

## Резюме (по-русски)

_Заполняется после замера (раздел «Результат»)._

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

## Result

_Pending._
