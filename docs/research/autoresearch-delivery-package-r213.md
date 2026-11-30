# Autoresearch #213 — Moskovsky NPM v001: are the V003 skirt and SM_Ground V004 failures the embedded markings body? (OBSERVE)

Card t_d5b0357c (standing #213), focus override 2026-11-29: failing official package checks V001–V007 on delivered
NPM/VPM packages. Sokolniki (#2001 open) is held out and not opened. No edit to any delivered/accepted package, no
validator or tolerance change; everything below reads a copy of the ZIP and computes in memory.

## Why this target (frozen before measuring)

#196–#212 mapped the remaining failures on KPP1, AC08, ELV and Staropetrovskiy: V001 by design (OKS-only pilots,
incomplete packages), V004 topology dominated by crossings between separately modelled pieces of customer Ground
(D313, conflict #44 question), V003 skirt refusal on customer Ground. Moskovsky is different: its Ground is **our own
build** from the SPOZU DWG (`jobs/moskovsky-sosh1200/STATE.md`), it is the readiness blocker-1 site, and its V003/V004
failures were never decomposed (#207 only touched GroundEl normals). STATE.md attributes the V003 skirt 0.018 m to
«markings in SM_Ground»: the user-decided markings body (closed mesh, top +8 mm, bottom −10 mm = 18 mm) assembled
into `SM_MoskovskySosh1200_Ground` with material `Marking_White`.

## Hypothesis H213

On W = Moskovsky NPM v001 `0000_MoskovskySosh1200.zip`
(SHA-256 `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, copy of
`G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip`):

- H213a (V003): the official skirt probe on `SM_*_Ground` **without** the marking polygons measures `ok` with drop
  ≥ 1.0 m (the terrain carries its skirt), while the marking polygons alone measure 0.018 m. Then the only failing V003
  finding on W is caused by the markings body, and a markings form without its own outer rim would move W's card
  number 3 → 2 (predicted, not measured on a rebuilt package).
- H213b (V004): ≥ 90 % of the SM_Ground count (official 6 289) involves marking polygons (marking–terrain crossings +
  marking-internal), and the terrain-only count is ≤ 100.

Refuted if the terrain-only skirt is < 1 m / refused, or the terrain-only V004 count > 100.

## Metric and method

- Card number M1: failed V001–V007 stages on W. Bound from #207 (same ZIP SHA-256, official `agr validate --scene`,
  3/3 = 3: V001 FBX count, V003 ground skirt depth, V004). Not re-run here; the counterfactual is in memory only, so a
  changed M1 is **predicted, not measured**.
- M2 (this round): per run, one fresh official readback (`twinqa.scene.readback`, unchanged
  `tools/blender/fbx_readback.py`) of the extracted Ground member; on `SM_*_Ground`:
  - parity: unchanged `_ground_skirt_finding` and `_topology_finding` on the readback reproduce the official W values
    (skirt fail 0.018 m; SM_Ground duplicates_and_self_intersections 6 289);
  - states by polygon material (class `marking` = material name contains `Marking`, case-insensitive):
    `full`, `terrain` (marking polygons dropped, vertices kept), `marking` (only marking polygons);
    skirt via unchanged `_skirt_perimeter_drop`, V004 via unchanged `twinqa.geometry.topology.count_defects`
    (tol 0.002 m) — host `count_defects(full)` must equal the readback count (parity), else the attribution is
    not_measured;
  - cross pairs = SI(full) − SI(terrain) − SI(marking).
- Median of 3 fresh readbacks; all three must agree exactly (deterministic), else inconclusive.

## Controls (frozen)

- Positive trigger witness: W `full` — must fail both (skirt 0.018 m; 6 289 > 100).
- Known-bad on the counterfactual (proves the checks still bite on the terrain state): `terrain` minus every
  polygon with material ending `_Skirt` or with |nz| < 0.05·|n| (the skirt walls) must give skirt `fail`/drop < 1 m.
- Accepted control on which the class rule fires: Vatutino Ground v015 NPM
  (`G:/Мой диск/AGR-assets/ground/v015/npm/SM_Vatutino_Ground.fbx`) — if its `*_Ground` mesh has `Marking`
  polygons, the same three states are reported; if not, the control is `not_exercised` (reported as not measured).
- Expected direction/bounds: W terrain skirt ≥ 1.0 m, W marking skirt ≤ 0.02 m, W terrain V004 ≤ 100.

## Budget / stop

One hypothesis, no tuning. 3 readbacks of W + 1 of the Vatutino control; cap 45 min wall. On a budget stop publish
`inconclusive` with the replay command. Confirm-vs-new-candidate budget: all of it to confirmation (no candidate fix
is built in this round).

## Forbidden

Editing delivered/accepted packages or the evidence snapshot; changing validators, the 1 m skirt threshold, the
0.002 m tolerance or the 100 limit; excluding markings in the validator (that would weaken it — the recommendation, if
any, is a change of the markings **form** in the build, which is Artem's decision, 2026-11-26 «closed mesh»); opening
Sokolniki inputs; touching other cards' files.

## Replay

`uv run --offline --locked python docs/research/autoresearch-delivery-package-r213/run.py NEW_OUT_DIR`
(input pinned by SHA-256 preflight; refuses on mismatch).
