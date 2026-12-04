# #2252 Smoothing groups on MAF - autoresearch log

Evidence: `G:/Мой диск/AGR-evidence/smoothing-groups/` (+ `SHA256SUMS.txt`). Scene: COPY
`C:/x/smoothing-groups/source/scene_npm_instances_v003.max` (sha256 079b2f16...), Max 2026.3 batch 01:00-01:17.

## OBSERVE (dataset)

- v003 layer `MAF_instances` (no layer named exactly `MAF`; layers: `0`, `_GroundEl_original`, `MAF_instances`):
  847 nodes, 846 meshes, 119 unique meshes, 157 777 faces; **every face has smoothing group 0** (flat). Not deliberate:
  the delivered instances lost their smoothing (side finding for Artem).
- Proxy with groups: the colleague masters the instances came from (`site7/work/dump/col_master_*.bin`, read-only,
  69 masters, 51 877 faces): 65 look like Max auto smooth ~42 deg, 4 are "smooth everything" (chairs T10/T11, smoking
  canopies I07/I08: > 20 % of the > 80 deg edges smooth) and are excluded.
- So there is no deliberate truth: a 20-object truth proposal sheet goes to Artem (needs_input, asked once).

## Metric

Per manifold edge sharper than 1 deg (coplanar edges do not change shading; counted, not scored): hard-edge
precision / recall / F1 / agreement vs Max groups (edge hard iff the two faces share no bit); `curve_hard` = hard edges a
method puts on truth-smooth 20-50 deg edges (curves must have 0); pixel share changed vs the truth render
(Workbench studio light, 320 px) on sheets. Split: sha256(name) % 4 == 0 -> HOLDOUT.

## Baselines and rounds (proxy truth, 65 masters)

| method | DEV F1 | DEV curve_hard | DEV exact objects | HOLDOUT F1 | HOLDOUT curve_hard |
|---|---|---|---|---|---|
| angle30 (Blender auto smooth 30) | 0.967 | 899 | 8 | 0.961 | 346 |
| angle40 | 0.991 | 144 | 14 | 0.975 | 114 |
| angle42 | 0.994 | 40 | 22 | 0.982 | 32 |
| angle45 | 0.984 | 10 | 18 | 0.979 | 27 |
| angle60 | 0.965 | 0 | 12 | 0.970 | 0 |
| maxauto45 (Max auto smooth 45 equivalent) | 0.968 | 1 | 17 | 0.977 | 18 |
| rule r2, smooth_below 42 / hard_above 44 | 0.994 | 40 | 22 | 0.982 | 32 |

- r0 (scored on every manifold edge): F1 capped at ~0.89 by flat group-0 faces on coplanar diagonals -> metric limited
  to edges > 1 deg.
- r1 rule 20/50: DEV F1 0.904 (all 69) - chains never formed on real meshes: creases <= smooth_below were not part of the
  chain (tree grate T20, 9-gon with 40.0/40.9 deg sides). Fix r2 (test `test_round2_...`): chains pass through them.
- r2 sweep (210 configs): best 44/42 = angle42 exactly. The proxy truth is itself auto smooth ~42, so it cannot show
  what the chain rule adds (8-segment cylinders smooth, single chamfers hard: fixtures only). Kept: no regression.
- r3 FBX: 44/846 v003 meshes lost 357 hard edges in FBX smoothing groups (a hard edge inside one smooth region cannot
  be a group boundary). `close_hard_edges` smooths them and reports them -> FBX round-trip 846/846 equal
  (Blender `parse_fbx` readback), shading mismatch 0.
- Max readback of the tool FBX (Max 2026 batch, `FBXImporterSetParam SmoothingGroups true`): 136/846 objects exact,
  0 invented hard edges, 17 188 of 86 229 hard edges lost. Open: the FBX bitmasks are right (Blender parse); why Max
  merges them is not yet known.

## Open

- Truth for MAF: Artem accepts/corrects the 20-object sheet; then DEV rounds on it and the HOLDOUT score.
- Max import loses 20 % of hard edges from correct FBX groups.
