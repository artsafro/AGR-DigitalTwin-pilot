# Autoresearch #219 — V004 topology split on the delivered TEC26 FINAL OKS packages (OBSERVE)

**Кратко (RU).** На 14 сданных пакетах TEC26 (FINAL-2026-10-22) V004 «topology defects» падает на 12;
на всех шести основных мешах зданий 100 % пересечений — между отдельными кусками (стыки элементов
Revit), внутри кусков 0. Поэтому шаг «починить каждый кусок» V004 не пройдёт; нужен ответ Артёма по
конфликту #44. H219 подтверждена (Труба — отклонение контроля). Пакеты и валидаторы не менялись.

Card `t_c5146867`, readiness `2026-11-30_2051` blocker 3 (delivery package passes the official checks
without Artem). Production base `origin/main` `bba6b7a7`. Sokolniki (#2001 OPEN) held out; #2162 V005,
#2165 GEOS crash, #1507/#2124/#2135 Ground not touched. No validator, tolerance, standard or delivered-
package edits; inputs are copied, outputs go to `C:/x/ar219*`.

## Why this target

#217 (post-hoc) left AC04 `SM_Los_1`, AC05 `SM_Bmpp_1`, AC07 `SM_Prg_2` VPM — byte-identical to
`tec26-oks/FINAL-2026-10-22` (the delivered TEC26 set) — at 2 failed stages after triangulation:
V001 `GeoJSON` (#200 owns it) and V004 `topology defects` on the `*_Main` render mesh (497 / 680 / 6 994
duplicates+self-intersections, limit 100). #197 split V004 into intra-/inter-piece pairs only on KPP1 and
ELV (inter 99.2–100 %, conflict #44 = user decision). The TEC26 OKS buildings were never split; AC04 at
497 is the closest to the limit of any failing mesh. If the intra-piece part (duplicates + crossings inside
one connected piece) is large, a per-piece package step (weld / delete duplicates / fix self-crossings)
can pass V004 without the conflict #44 decision — the only V004 lever that does not wait for Artem.

## Frozen contract (before measurement)

**H219.** On every mesh of the 14 TEC26 FINAL ZIPs that fails V004 `topology defects`, the inter-piece
self-intersections alone exceed the limit (`best_component_local_total` > 100, inter share ≥ 0.90), so no
per-piece repair can pass V004 and the card number on TEC26 cannot move without the conflict #44
decision. **Refuted** if any failing mesh has `best_component_local_total` ≤ 100 (a per-piece lever
exists: that mesh becomes the next round's trigger witness).

- **Fixture (pinned).** 14 ZIPs under `G:/Мой диск/AGR-evidence/tec26-oks/FINAL-2026-10-22/` (7 NPM +
  7 VPM: AC04–AC09, Truba), full SHA-256 in `run.py` `INPUTS`; refuse on mismatch; re-hashed after use.
- **Card number M1.** Failed V001–V007 stages per ZIP, official `agr validate <copy> --scene --profile
  {npm|vpm} --json`, 3 fresh runs, median. This round changes nothing, so M1 is a baseline: expected
  paired spread 0.
- **Split M2.** Per failing mesh, #197 `decompose.py` (copied unchanged, SHA-256 in receipt; Blender
  headless through `dt_ai.core.blender_runner`, unchanged `twinqa.geometry.topology.count_defects`):
  total / intra / inter / `best_component_local_total`. Parity: split `total` must equal the official
  readback counters (`topo_breakdown.py`) — otherwise `not_measured`. 3 runs, must be identical.
- **Positive trigger witness.** `--inject` (in memory: largest piece duplicated and shifted through itself)
  on every failing ZIP: inter must rise, intra unchanged. If it does not, the split is invalid.
- **Accepted pass control.** Meshes on the same packages that pass V004 must show total ≤ 100 in the split
  (consistency); collateral impact of a repair is `not_exercised` (no repair is applied this round).
- **Budget / stop.** One runner, 45 min wall (`BUDGET_S`); anything past it is `not_measured`, the verdict
  becomes `inconclusive` for those inputs. One round; no second candidate.
- **Forbidden.** Editing delivered ZIPs, validators, tolerances or standards; deselecting meshes; using
  Sokolniki; running SINTEZ / 3ds Max.
- **Not measured by design.** Acceptance-sheet pixels and vertex move (no geometry changes: 0 by
  construction), SINTEZ, NPM/VPM look.

Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r219/run.py NEW_EMPTY_DIR`
(host/Drive-limited: needs the FINAL ZIPs and Blender 5.1 via the project runner).

## Results

Contract commit `dc405fec`; one runner, 321.9 s wall, 0 inputs `not_measured`, every input re-hashed
equal. Result `C:/x/ar219/result.json` SHA-256 `84a254bf…ffbb`, copied with all 266 official/split
outputs to `G:/Мой диск/AGR-evidence/219-tec26-v004-split/` (`SHA256SUMS.txt` SHA-256 `236c635d…ff81`).

**M1 baseline (official, 3 fresh runs each, findings identical 3/3 on 14/14).** Failed V001–V007:

| Object | NPM | NPM failing findings | VPM | VPM failing findings |
|---|---|---|---|---|
| AC04 Los | 2 | V001 FBX count, Ground FBX; V004 topology | 3 | V001 GeoJSON; V003 triangulated; V004 topology |
| AC05 Bmpp | 2 | same as AC04 | 3 | same as AC04 |
| AC06 Prg_1 | 2 | V001 FBX count; V004 topology | 3 | V001 FBX set, GeoJSON, main FBX; V004 topology; V007 texture address ×40 |
| AC07 Prg_2 | 2 | same as AC04 | 3 | same as AC04 |
| AC08 Nku | 1 | V001 FBX count, Ground FBX | 2 | V001 GeoJSON; V003 triangulated |
| AC09 Sakv | 2 | same as AC04 | 2 | V001 GeoJSON; V004 topology |
| Truba | 3 | V001 ×2; V003 triangulated; V004 topology | 3 | V001 GeoJSON; V003 triangulated; V004 topology |

Median over the 14 delivered ZIPs = 2. V004 `topology defects` fails on 12/14 (all but AC08).

**M2 split (3 runs identical on 12/12, parity with the official readback 12/12).** NPM and VPM of one
object carry the same `*_Main` mesh, so 6 distinct meshes:

| Mesh | polygons | pieces | total | intra | inter (= best per-piece) | inter share | duplicates etc. |
|---|---|---|---|---|---|---|---|
| Los_1 Main | 5 136 | 16 | 497 | 0 | 485 | 1.00 | 12 |
| Bmpp_1 Main | 1 328 | 19 | 680 | 0 | 680 | 1.00 | 0 |
| Prg_1 Main | 5 596 | 67 | 6 992 | 0 | 6 992 | 1.00 | 0 |
| Prg_2 Main | 5 596 | 67 | 6 994 | 0 | 6 994 | 1.00 | 0 |
| Sakv_1 Main | 682 | 5 | 124 | 0 | 124 | 1.00 | 0 |
| Truba_1 Main | 25 128 | 31 | 13 129 | 0 | 13 129 | 1.00 | 0 |

**Positive trigger (`--inject`).** Inter rises on 12/12 (e.g. Sakv 124 → 329, Los 485 → 710); intra stays
0 on 10/12. **Control deviation:** on both Truba ZIPs intra rose 0 → 1 730 (the shifted copy of the
largest tube piece lands within the 2 mm cluster tolerance of the original and is merged into one piece).
Per the frozen rule the Truba split is not confirmed by its control; it is reported, not counted.

**H219 confirmed** on the 5 control-valid meshes (10 ZIPs): every failing TEC26 Main mesh is 100 %
inter-piece crossings with best per-piece result ≥ 124 > 100; no per-piece step (weld, duplicate delete,
self-crossing fix inside a piece) can pass V004 on any delivered TEC26 building. Truba (13 129, inter 1.00)
is consistent but `control_deviation`. Accepted pass control: AC08 (V004 pass) — collateral impact of a
repair `not_exercised` (no repair applied). Pixels / vertex move: 0 by construction (no geometry change).

**Card number bound on TEC26 without Artem:** only #217 triangulation moves it (AC04/05/07 VPM 3 → 2;
Truba refused, non-planar). V004 needs the conflict #44 decision (crossings between separately modelled
Revit elements in one mesh); the closest object is AC09 Sakv (124, 5 pieces) — the cheapest witness for
that question. V001 GeoJSON/Ground is #200 / D235 territory.

**Side finding (not in scope):** AC06 VPM is the only TEC26 delivery failing V001 `FBX set` / `main FBX`
and V007 `texture address` (40 findings) — the ZIP is named `SM_Prg_1-VPM.zip`, not `SM_Prg_1.zip`;
likely one name-binding cause, not measured.

## Recommendation

1. Do not build a per-piece V004 repair step for OKS buildings: measured 0 intra crossings on all six
   TEC26 Main meshes (and 99.2–100 % inter on KPP1/ELV in #197).
2. Ask Artem conflict #44 with these numbers (AC09 Sakv 124 crossings among 5 pieces; Los 485 / 16;
   Bmpp 680 / 19; Prg 6 992 / 67; Truba 13 129 / 31): may separately modelled Revit elements cross inside
   one delivered mesh, or must a package step separate / union them?
3. Next lever without a decision: AC06 VPM name binding (side finding above) — one rename could clear
   up to V001 + V007 on that package; measure before claiming.
