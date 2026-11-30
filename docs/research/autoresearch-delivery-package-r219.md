# Autoresearch #219 — V004 topology split on the delivered TEC26 FINAL OKS packages (OBSERVE)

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

(filled after the run)
