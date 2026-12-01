# R239 — Moskovsky v001 / V004 regulatory weld of duplicate vertices (OBSERVE)

Card t_e43d9fad (standing #239). Focus: Moskovsky quarter site NPM v001 (#1979) to `passed`.

## Contract (frozen before any measurement)

- Why this check: R235–R238 left 4 non-pass stages: V001 **blocked: no source** (same-edition school OKS +
  surveyed placement / zero mark missing), V003 and V006 wait for Artem (R235 questions 1–3, no new D-entry by
  readiness `2026-12-01_1255`). V004 is the only stage without an open question. Its non-pass findings on R238 C
  (`r3_C.json`): topology gate GroundEl 1977, MAF flipped normals 220, co-directional clearance, duplicate
  vertices (GroundEl 1313 fail, Ground 12, Flora 2), unwrapped UV review, MAF dimensions `not_run`. This round
  takes **duplicate vertices** and its share of the topology gate (duplicate_vertices + duplicate_edges +
  duplicate_polygons), the one sub-check a geometry-only step can clear with no user decision.
- H239: a regulatory weld on the validator's own clusters (`twinqa.geometry.topology._cluster_ids`, 0.002 m
  single link, world frame, loaded unedited from `src/`) — `bmesh.ops.weld_verts` to the lowest index of each
  cluster, then removal of polygons that become exact duplicates (same vertex set, first kept), with every
  pre-weld boundary edge marked sharp so shading splits survive — applied to every mesh of a copy of the
  Ground FBX turns the V004 `duplicate vertices` finding to `pass` and lowers the GroundEl topology gate by at
  least its duplicate share, with no new non-pass status anywhere in V001–V010.
- ONE number: non-pass official stages V001–V010 (fail + not_run + review + error; absent NPM-inapplicable IDs
  listed separately). A new `not_run` anywhere is a loss. Expected 4 → 4 (V004 keeps flipped normals,
  clearance, intra-piece crossings, MAF dimensions); the sub-finding result is reported beside it, never as a
  stage gain.
- Command: `uv run --offline --locked agr validate ZIP --scene --profile npm --json`, interleaved 3 rounds of
  arms P/C/K/KC, median per arm.
- Arms (all from the archived `assembled.blend`, opened read-only, archived export arguments, R237 `arm.py`
  blob `a8e1f790…` for render / facts / export): **P** null round trip (O == P was shown finding-by-finding in
  R237/R238, not repeated); **C** candidate weld on all four meshes; **K** known-bad control: P + 150 evenly
  spaced interior edges of `SM_*_GroundElGlass` split (`bmesh.ops.split_edges`, coincident duplicates, Glass
  passes now); **KC** = K then the candidate weld.
- Expected direction / bounds: P duplicate vertices `fail`; K adds a Glass entry > 100 (`fail`); C and KC
  `pass` (0 on every mesh); C topology gate ≤ P gate − P duplicate_vertices; C max vertex move ≤ 0.002 m;
  workbench culled look (4 oblique ortho views, R237 render) P→C changed pixels (max channel delta > 8/255)
  ≤ 0.5 % each; no V004 sub-finding worse than in P (pass→non-pass or → `not_run`); stage count C ≤ P.
- Keep rule: all bounds in all three rounds → measured recommendation for a shared package step
  (`agr package weld` style, core + command), never applied to the delivery. Any bound broken → refuted for
  that bound, reported.
- Budget: one predefined candidate, one confirmation series; no tuning after reading results. Stop at series
  end or 45 minutes from the first build, whichever first (then `inconclusive` + exact replay command).
- Fixture pins: ZIP `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, BLEND
  `e8b9219579565a0dd1fb9157d0bb743bbc5899bb1deb89afbd54147d6064c816` in
  `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/`; validator tree = measured head
  (`src/`, `tools/`, `standards/` must equal it; the driver asserts).
- Forbidden: validator / tolerance edits, editing the delivered ZIP or blend, Sokolniki (#2001 held out),
  files of #2170–#2181, deselecting tests.
- Not measured unless stated: signed acceptance sheet, MAF dimensions (no `maf_sizes`), independent accepted
  control from another package.

## Results

(filled after the series)
