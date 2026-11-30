# Autoresearch #215 — Moskovsky NPM: markings body merged into the terrain (OBSERVE)

Card t_eb72bad3 (standing #215), focus override 2026-11-29: failing official package checks V001–V007 on delivered
NPM/VPM packages. Sokolniki (#2001 open) is held out and not opened. No edit to any delivered/accepted package, no
validator, tolerance or production-code change; every state is a new ZIP built from a copy.

## Why this target (frozen before measuring)

#213 (H213 confirmed) showed that on Moskovsky NPM v001 the V003 skirt failure (0.018 m) and the SM_Ground V004 topology
count (6 289) are the user-decided markings body (closed mesh, top +8 mm, bottom −10 mm, material slot 10
`M_MoskovskySosh1200_Ground_10`, 8 796 polygons) embedded in `SM_MoskovskySosh1200_Ground`. The V003 probe counts the
outer ring of *every* connected component, so any marking that stays a separate component (closed body or top-only
decal) keeps a < 1 m perimeter. Only markings that become part of the terrain component can pass. #213 only predicted
M1 3 → 2 in memory; its next (2) asked for a prototype on a copy measured with the official command. This round measures
that prototype **before** Artem decides, so the #213 question reaches him with measured numbers, not a prediction.
Other owners: #1507/#2124/#2135 (Ground tooling) untouched; #205/#206 V006 and #207/#208 GroundEl normals not repeated.

## Hypothesis H215

On W = Moskovsky NPM v001 `0000_MoskovskySosh1200.zip`
(SHA-256 `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, copy `C:/x/ar205/in/W/`, original
`G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip`), the state U
(marking polygons separated, then Blender 5.1.2 Boolean EXACT UNION into the terrain, `use_hole_tolerant=True`,
material transfer; object name, other meshes and export settings unchanged) gives:

- M1 (failed V001–V007, official CLI) median 3 → 2, with V003 `ground skirt depth` **pass** (min drop ≥ 1.0 m);
- no stage that passes in N fails in U; the SM_Ground entry leaves the V004 `topology defects` list (count ≤ 100 or
  absent) — V004 stays failing because of Flora / GroundEl findings (#207), so V004 is reported, not predicted to move;
- look unchanged: every same-camera render of U vs N changes ≤ 0.5 % of pixels (tol 8/255 per channel);
- geometry: every U SM_Ground vertex lies ≤ 1 mm from the original SM_Ground surface, and every original upward
  marking-top vertex lies ≤ 1 mm from the U surface (top kept, nothing invented).

Refuted if U V003 is not `pass`, or U looks changed > 0.5 %, or a surface distance > 1 mm, or a stage regresses.

## States (one FBX member replaced; all other ZIP members byte-identical)

| state | what | role |
|---|---|---|
| O | original ZIP copy | baseline |
| N | import + export with the #207 export settings, no change | exporter parity (must equal O: M1 3) |
| U | candidate: markings union into terrain | trigger witness (rule fires on 8 796 polygons) |
| D | marking polygons deleted | known-bad look control: V003 expected pass, look must FAIL the 0.5 % gate (proves the pixel gate bites) |

## Metric and command

- M1 per run: `uv run --offline --locked python tools/qa/validate_package.py <zip> --scene --profile npm --json`,
  count of V001–V007 stages with status `fail`; median of 3 fresh runs per state; all three must be identical
  (stages + failing finding names), else inconclusive.
- Secondary (reported, not keep criteria): V003 skirt observed text, V004 `topology defects` per-mesh counts,
  `duplicate vertices`, `co-directional clearance` < 5 mm pair count, V002/V005/V006/V007 statuses.
- Look: Workbench, colour = MATERIAL, backface culling on and off, 1200×900, cameras from O (`top` + 4 obliques over
  SM_Ground), subsets `ground` (SM_Ground only) and `all`; changed share vs N and vs O.
- Geometry: BVH nearest-surface distances (both directions above), per-material upward area (m², XY-projected).
- Derive run twice for U (U, U2): FBX bytes / geometry hash equal = deterministic, else inconclusive.

## Controls and invariance (frozen)

- Positive trigger witness: W U (8 796 marking polygons selected).
- Known-bad: D must give look > 0.5 % on at least one `ground` view; N must equal O in M1 and stage statuses.
- Collateral (rule on a fixture without a marking material): the selector is the material slot named in the FBX; on
  KPP1 v004 NPM (`C:/x/ar205/in/A2/0000_Kpp_1.zip`, `0ee309e7…8bfe`) and Star v007 NPM (`C:/x/ar205/in/A3/…`,
  `5cbf2d88…a46f`) the harness records the Ground material inventory only; with no marking slot they are
  `not_exercised` (not measured), never reported as invariant.
- Human-rejected fixture: none bound for markings (not measured).

## Budget / stop

- Measured pair before the series: #207 W official 69–73 s/run, derive ≈ 3 s, render ≈ 6 s. Series = 4 states × 3
  runs ≈ 15 min + derive/render. Hard cap 40 min wall for `run.py`; if exceeded, `inconclusive` with observed rows.
- One round only; up to 3 repair attempts of the harness itself (each recorded); never re-measure to change a verdict.

## Forbidden

Editing the delivered ZIP or Drive originals; any change to `tools/qa`, `src/twinqa` or tolerances; deselecting
checks; opening Sokolniki; reporting `not_exercised` as a result; keeping on scratch alone.

## Replay

`uv run --offline --locked python docs/research/autoresearch-delivery-package-r215/run.py <NEW_EMPTY_DIR>` (Blender 5.1.2,
W copy hash-pinned; preflight + post-check of the source SHA-256). Receipt: `<out>/receipt.json`.

## Attempts (harness/candidate, recorded before the next measurement)

- Attempt 1 (`0fd12c3d`, out `C:/x/ar215/series`, stopped after round 1 of U): O and N measured once each; U as frozen
  (union only) made the **official CLI crash** (no JSON): `shapely.errors.GEOSException: TopologyException: side
  location conflict` in V004 `co-directional clearance` (`src/twinqa/clearance.py` `_areas_uniform`). The union leaves
  1 220 n-gons (> 4 vertices) and 2 489 quads in SM_Ground, while O SM_Ground is 100 % triangles (11 736). The crash is
  a validator-robustness side finding (a crash instead of a finding), reported, not fixed here.
- Amendment for attempt 2 (before any further measurement): U := union **+ triangulate every non-triangle SM_Ground
  face in place** (bmesh BEAUTY; no vertex added or moved) — the delivered convention (O is all triangles). Hypothesis,
  gates, controls and budget unchanged; fresh output directory.
- Attempt 2 (`d55963ca`, out `C:/x/ar215/series2`, 806 s): measured, see Result. U V003 = `broken face geometry`
  (refusal), SM_Ground V004 6 289 → 291 self-intersections + 25 zero-length edges, duplicate vertices 12 → 93.
- Amendment for attempt 3 (recorded before measuring C): C := U + `bmesh.ops.remove_doubles(dist=1e-5)` +
  `dissolve_degenerate(dist=1e-5)` before the triangulation. 1e-5 m = the readback position weld grid (#207), not a
  validator tolerance; it moves geometry by ≤ 1e-5 m. Same official ×3, surface distances vs O; derive twice (C, C2).
  Run on the attempt-2 directory (`attempt3.py`, now `run.py attempt3`), after the post-hoc.

## Result

**Кратко (RU):** H215 опровергнута. Слияние тела разметки с рельефом (Boolean EXACT UNION + триангуляция) на копии
Московского NPM v001 не уменьшает число проваленных проверок: 3 → 3 (3/3 прогона, и для второго derive, и для
варианта со сваркой 1e-5 м). V003 меняется с «перепад 0,018 м» на отказ «broken face geometry»; в SM_Ground V004 6 289 →
291 самопересечений + 25 рёбер нулевой длины, дубли вершин 12 → 93. Удаление разметки (контроль D) даёт 3 → 2 (V003
pass 1,000 м) — атрибуция #213 подтверждена официальной командой на пересобранном пакете. Пиксельный гейт «вид не
изменился» не откалиброван: контроль D меняет ≤ 0,22 % пикселей (разметка 8 мм тонет в точности z-буфера дальней
камеры) — вид **не измерен**. Наивный boolean — не годный общий шаг; вопрос Артёму (#213) остаётся, теперь с
измеренной ценой. Побочно: официальный CLI падает (GEOSException в V004 clearance) на нетриангулированных n-gon.

Hypothesis result: **refuted** (attempts 2 and 3; adoption: no KEEP, no production change).

| state | M1 runs | V003 skirt | SM_Ground V004 topology | dup verts SM_Ground | clearance < 5 mm |
|---|---|---|---|---|---|
| O original | 3, 3, 3 | fail 0.018 m | 6 289 | 12 | 970 |
| N null re-export | 3, 3, 3 | fail 0.018 m | 6 289 | 12 | 970 |
| U union + triangulate | 3, 3, 3 | fail: broken face geometry | 291 + 25 zero-length edges | 93 | 970 |
| U2 (2nd derive, post-hoc, 1 run) | 3 | fail: broken face geometry | 291 + 25 | — | — |
| C U + weld 1e-5 (attempt 3) | 3, 3, 3 | fail: broken face geometry | 274 + 20 zero-length edges | 89 | 970 |
| D markings deleted (control) | 2, 2, 2 | **pass 1.000 m** | absent | absent | 956 |

All official triplets identical (stages + failing finding names); wall 59–65 s/run; series 806.354 s (cap 2 400 s).
Every stage outside V001–V007 equal to N except V012 `archive name` on O (pass) vs derived states (fail) — harness
artifact: derived ZIPs are named `<state>_0000_….zip` (as in #207); it also leaves the V001 `Ground FBX` name check
unexercised in derived states.

Geometry (U vs O, BVH nearest surface): max U vertex → O surface 0.488 mm (≤ 1 mm), O marking-top vertices (2 223) →
U surface 0.000 mm; marking upward area 117.575 → 117.823 m², terrain under markings removed (e.g. slot 4
1 559.1 → 1 504.8 m²). C identical bounds. SM_Ground 42 → 1 component, 11 736 → 19 986 triangles. Step
determinism: U vs U2 and C vs C2 same counts and verdicts, geometry hash differs at 1e-6 m print precision (EXACT
boolean not byte-deterministic) — reported, does not change the verdict.

Look (frozen gate, not measured): STUDIO/material renders U vs N max 1.92 % (oblique), but the known-bad control D
changed only 0.005 % (≤ 0.5 %), so the gate does not bite. Post-hoc flat per-material colours: D 0.22 % max, 0.000 %
from the top; U 0.435 % from the top. Likely cause (not verified): camera at ≈ 1.2 × site size with `clip_start` 0.05 m gives depth
resolution of the order of 0.1 m (estimate, not measured) ≫ the 8 mm marking lift, so in O/N the terrain under the markings z-fights the marking top; U
removes that terrain and makes markings visible. No acceptance sheet bound. **Look = not measured.**

Collateral: KPP1 v004 NPM Ground (1 material) and Star v007 NPM Ground (7 materials, no `_Ground_10`): selector does not
fire → `not_exercised` (not measured). No human-rejected fixture.

Side finding (not fixed here, outside scope): `tools/qa/validate_package.py --scene` crashes on a Ground FBX with
non-triangulated union n-gons (`shapely.errors.GEOSException: TopologyException: side location conflict` in
`src/twinqa/clearance.py::_areas_uniform`) — a crash instead of a finding (attempt 1 log in evidence).

Evidence: `G:/Мой диск/AGR-evidence/215-moskovsky-markings-union/` (`SHA256SUMS.txt` SHA-256
`adc1abf00232e4325c56e7e816bbed0d3bf64c9681de2b1ed6abaa107247f8c1`, 277 files; ZIPs and the O FBX excluded, they
are rebuilt from the pinned W copy). Evidence receipts (SHA-256 on disk): `receipt.json` (a51c6849…a46a),
`attempt3.json` (4cc7f8c6…7956), `posthoc.json` (fc363814…afbd6). In Git, the three are combined (parsed,
re-serialized, LF) in `autoresearch-delivery-package-r215/receipt.json` (`series` / `posthoc` / `attempt3`), SHA-256
`d71682123d00e3df05963660644bc203cf112ca25b9628074adc1aac9889d182` — fewer files because the #1614 search-noise budget
(`tests/test_search_noise_1614.py::test_real_repo_measure_dropped_against_the_cut`) has ~4 files of headroom.

Replay: at this branch head, `uv run --offline --locked python docs/research/autoresearch-delivery-package-r215/run.py
NEW_DIR`, then `run.py posthoc NEW_DIR` and `run.py attempt3 NEW_DIR` (Blender 5.1.2; W copy at `C:/x/ar205/in/W/`
hash-pinned, original on Drive). Note: after measuring, `blender_r215.py` gained the flat-colour option and state C,
and `posthoc.py` / `attempt3.py` (measured at `e55295a1`) were folded into `run.py` subcommands unchanged in logic;
the N/U/D code paths are unchanged.

## Recommendation (OBSERVE)

Not a package-fix step: a naive EXACT union leaves degenerate geometry (zero-length edges, near-duplicate vertices,
residual self-intersections) that the V003 skirt probe refuses. Next:
1. Ask Artem (#213 question, now measured): markings as part of the terrain surface (imprint, coplanar or +8 mm
   with shared rim) vs the closed −10 mm body; deletion alone gives 3 → 2 but removes the markings.
2. If he agrees, prototype an imprint that cuts marking outlines into the terrain from 2D outlines (as ground_cake
   cover zones), not a 3D boolean, and measure with the same harness.
3. Calibrate the look gate first: close-up cameras on marking areas with `clip_start` scaled to the camera distance,
   D control must exceed 0.5 %.
