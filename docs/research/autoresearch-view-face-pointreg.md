# Autoresearch #181 — view -> face by id-free 3D point registration (Revit DWG inserts vs Revit FBX census)

Card t_6cb2d7d1 (standing #181), OBSERVE. Focus 0 (view <-> face map sheet). #2001 is OPEN: Sokolniki held out, not opened.

## Резюме (по-русски)

_Заполняется после замера (см. «Result»)._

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

## Result

_Not yet measured._
