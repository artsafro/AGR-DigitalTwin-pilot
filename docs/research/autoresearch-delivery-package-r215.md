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
  Run on the attempt-2 directory (`attempt3.py`), after the post-hoc.

## Result

(filled after the series)
