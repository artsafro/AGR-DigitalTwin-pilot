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

- ~~Truth for MAF: Artem accepts/corrects the 20-object sheet~~ -> replaced by Artem's own NPM truth [D458], below.
- Max import loses 20 % of hard edges from correct FBX groups.

## Round 5: Artem's truth `groundel_npm_v002` [D458]

- Truth: `groundel_npm_v002.blend` (sha256 7cb4f0ed...), one merged object, 157 744 faces (157 723 tris + 21 quads),
  all faces smooth, no custom normals, 58 745 sharp marks, **58 244 visibly hard** edges (corner normals split; the
  501 others are open sharp marks that never split normals). Same world frame as v003.
- Mapping (`tools/blender/smoothing_truth_dump.py` + `smoothing_score.py truthmap`, 2 mm vertex match against the
  v003 Max FBX `maf_layer.fbx`, 846 objects): 157 736 / 157 744 truth faces assigned to 842 objects; dropped: 8 faces
  (several overlapping objects), 4 objects without truth faces. Instances scored once (119 unique meshes;
  DEV 84 / HOLDOUT split by sha256(name) % 4).
- OBSERVE (DEV, visible edges > 1 deg): edges <= 30 deg are smooth (110 of ~15 500 hard); > 60 deg edges whose wider
  face is > 8 cm are hard (11 835 vs 13); thin members (<= 8 cm) are mixed: 3 460 smooth vs 2 012 hard 80-100 deg
  tube corners. Smooth ones sit on **bent** square tubes (arches T22/I10, ring X01, bent rails I12-I14); straight thin
  bars stay hard. 30-60 deg round tubes (8-12 gons) are smooth.
- Rule `member` (two DEV sweeps, 972 + 180 configs, simplest best kept): see `docs/procedure/smoothing-groups.md`.

| method | DEV F1 (P / R) | DEV curve_hard | HOLDOUT F1 (P / R) | HOLDOUT exact objects |
|---|---|---|---|---|
| angle30 (Blender auto smooth 30) | 0.860 (0.758 / 0.993) | 1101 | 0.898 (0.822 / 0.988) | 6 |
| angle40 | 0.871 | 424 | 0.906 | 6 |
| angle45 | 0.868 | 176 | 0.911 | 8 |
| angle60 | 0.861 | 0 | 0.911 | 6 |
| maxauto45 | 0.855 | 61 | 0.902 | 8 |
| rule (round 2 default) | 0.845 | 1885 | 0.880 | 5 |
| **member (round 5, new default)** | **0.914 (0.883 / 0.947)** | 175 | **0.947 (0.931 / 0.963)** | **10** |
| angle30_fbx / angle45_fbx / angle60_fbx | 0.859 / 0.855 / 0.847 | 807 / 61 / 0 | 0.893 / 0.902 / 0.906 | 6 / 8 / 6 |
| rule_fbx | 0.844 | 1836 | 0.877 | 6 |
| member_fbx (what the tool's FBX groups deliver) | 0.865 (0.891 / 0.841) | 104 | 0.901 (0.946 / 0.860) | 10 |

- **Delivered vs delivered** (`_fbx` rows, what reaches the FBX): DEV member_fbx 0.865 vs best delivered baseline
  angle30_fbx 0.859 (+0.006); HOLDOUT member_fbx 0.901 vs angle45_fbx 0.902 / angle60_fbx 0.906 - **no delivery
  gain on HOLDOUT**. The member gain (0.947) is in the Blender edges only; it reaches the FBX after the open round
  below (carry open hard edges via normals). angle40_fbx was not scored.

- Sheet (20 v003 sheet objects, truth | auto smooth 30 | tool): mean changed-pixel share vs truth 0.65 % (auto 30)
  -> 0.41 % (tool); tool <= auto 30 on 17/20.
- FBX tool run on all 846 v003 objects (`--mode member`): exit 0, FBX group round-trip 846/846 equal, shading
  mismatch 0, 7 331 open hard edges smoothed for the groups.
- `_fbx` = after `close_hard_edges` (round 3). It costs recall: Artem's own truth loses 2 129 of 21 283 visible hard
  edges (10 %) under it, while his delivery FBX keeps them (below) - his FBX carries them in the exported normals.
  Next round (open): keep open hard edges and verify them through the FBX normals instead of the groups.
- Artem's FBX round-trip (58 745 -> 60 895 sharp marks, `tools/research/smoothing_fbx_diff_2252.py`, vertex match
  3 mm, 0 unmatched): visibly hard edges 58 244 -> 58 244, differing on 9 edges. The +2 150 marks are importer marks
  with no shading effect: +2 663 FBX-only marks (1 550 coplanar <= 1 deg, 1 100 smoothed by the imported custom
  normals, 12 new quad diagonals, 1 boundary) and -513 .blend marks not re-marked (502 on > 1 deg edges, 11
  boundary); since the visibly hard sets differ on only 9 edges, neither side changes shading. The FBX stores Blender bitflag smoothing groups (6 single bits,
  ByPolygon) plus ByPolygonVertex normals - the same layout the tool writes.
