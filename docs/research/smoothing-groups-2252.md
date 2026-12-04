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

## Round 6: Blender acceptance [D465]

Round 5's FBX conclusions above are historical diagnostics, not gates. Round 6 did not launch Max.
The task is to match the shading in Artem's native `.blend` [D458], not the sharp attribute count or FBX bitmasks.
On a Blender copy the operator and native headless route no longer close open marks to make FBX groups expressible.

### DEV trials and freeze

- Start at `ddddf652`. Freeze the existing mapped DEV/HOLDOUT partition and the 20-object sheet cohort. The mapped
  dump SHA-256 is `0e3c1651a9ebf5c6292a1ce9e3875c43ab35159a5080688f1b805a1d251feb06`.
- Full connected near-planar patch bend was too permissive: at 8 cm and width ratio 0.65 it fixed 1,054 errors and
  introduced 1,387. Restrict the witness to a shared endpoint, at most one coplanar neighbor, a transverse turn of
  5–50°, `wmax <= 0.06 m`, `wmin/wmax >= 0.7`, and edge length > twice `wmax`. Additive rule: retain the R5 bend
  witness as well. DEV raw-mark F1 `0.91399 -> 0.92371` (bent/thin-without-bend both improved).
- Lowering the thin-bar angle threshold did not improve all classes. Retain 70° on thin members without a bend witness.
- Broad parts: repeat turns in an existing crease chain support smoothing *up to 45°*. DEV raw-mark F1 `0.91637` for
  this exception alone; same score at 50°, so keep the narrower exception. Isolated chamfer remains sharp.
- Combined raw-mark DEV F1 `0.92610`. Freeze at `7a91eeb3`, then read HOLDOUT in Blender 5.1.

### Blender corner-normal readback

Same mapped reference faces and orientations for all arms, welded at 10 µm for the benchmark only. All arms are
smooth faces with assigned sharp marks; effective hard means a corner-normal split > 1° at either endpoint. Score
manifold dihedral > 1° against the pre-existing, mapped native reference (36,154 DEV edges and 11,840 HOLDOUT edges;
84 and 31 scored object representatives). The original report's 119 representatives include four unscorable ones.
The per-edge class partition is fixed using **R5 geometry**, not the candidate or truth labels: thick `wmax > 8 cm`;
otherwise bent if the strongest adjacent turn under 60° is in `(1°,45°)`, and straight/thin otherwise. The latter is a
proxy for straight bars, also containing edges without a local bend witness on a bent object. F1 is micro-averaged.

| Class | Split | Auto 30° | Auto 45° | Auto 60° | R5 marks read in Blender | R6 marks read in Blender |
|---|---|---:|---:|---:|---:|---:|
| All | DEV | 0.85972 | 0.86742 | 0.86116 | 0.91346 | **0.92530** |
| All | HOLDOUT | 0.89745 | 0.91081 | 0.91063 | 0.94731 | **0.95597** |
| Bent thin tubes | DEV | 0.69813 | 0.71350 | 0.72347 | 0.81370 | **0.83285** |
| Bent thin tubes | HOLDOUT | 0.78836 | 0.79420 | 0.80442 | 0.94799 | **0.95763** |
| Straight thin / bars | DEV | 0.67949 | 0.69178 | 0.70731 | 0.71124 | **0.72850** |
| Straight thin / bars | HOLDOUT | 0.70740 | 0.72232 | 0.73799 | 0.75526 | **0.77106** |
| Thick | DEV | 0.96444 | 0.97074 | 0.95240 | 0.97871 | **0.98225** |
| Thick | HOLDOUT | 0.95967 | 0.97712 | 0.97058 | 0.97167 | **0.97848** |

R6 precision/recall: DEV 0.92696/0.92365 (1,140 FP, 1,196 FN); HOLDOUT 0.95376/0.95818 (261 FP, 235 FN).
Improved F1 comes with a recall loss vs R5, not perfect edge parity. The four-segment thick arch and both triangulations
of the coarse thick cylinder and 55 mm bent member have zero hard edges on the tested curve witnesses; that does
not prove zero on every production curve. The isolated chamfer and the straight 55 mm bar retain their hard edges.

Sheet in Russian: truth | R6 | auto 30°, identical view; rows without differences above the comparison threshold have
no enlarged crop. Mean changed luminance pixels (>8/255): R6 0.346%, auto30 0.653%; R6 no worse on 17/20. Visual acceptance
is pending; focus on I12_u001 (row 02), I15_u001 (row 10), T12_001 (row 16), and T05_001 (row 17).

Full-scene native CLI smoke (existing v003 FBX, no delivery edits): 846 objects saved and reopened in a fresh
Blender process. Exit 1 (`fail`), not a pass: 587 of the 56,243 sharp marks on 75 objects do not produce a visible
split on the untouched source topology, all on dihedrals > 1°. The reopened arrays confirm all 587 are mark-only,
with zero unmarked visible splits. These are raw-source diagnostics, separate from the welded mapped benchmark.
FBX round-trip is diagnostic only: synthetic export/readback regression retained; no new source-wide FBX or Max run.

Evidence: `G:/Мой диск/AGR-evidence/smoothing-groups/round6-final/` (`SHA256SUMS.txt`,
`sheet_r6_truth_tool_auto30.png`, metrics, pixel diff and `measure_r6.py`). From the #2252 worktree replay
`uv run python <evidence>/measure_r6.py --mapped C:/x/ev_t_b57eb92d/truth/mapped_v002.jsonl --out NEW_DIR --split dev`
and `--split holdout`; for `--split sheet` supply `--cohort C:/x/ev_t_b57eb92d/truth/sheet20_r5/render_spec.json`.

### Row 16 delta [D468]

Artem accepted the round-6 Blender sheet except for the faceted `T12_001` post. It is an open straight square sleeve:
four approximately 90° longitudinal edges, ~0.055 m rim width, 0.748 m length, and no transverse bend. The initial
open-sleeve rule also changed two accepted rows (not retained). Limiting the exception to short sleeves (open matching
rims, length/width strictly between 8 and 16) preserves both; no object name, coordinates, or material is a selector.

Blender 5.1.2 Workbench, same 20 objects, views, resolution and threshold (>8/255 luminance): **0.346% → 0.202%**
(7,087 → 4,139 of 2,048,000 pixels). In row 16, 2,948 changed pixels became zero and the full RGB frame matches the
reference. Exactly four effective corner-normal splits were removed. All other 19 tool RGB images, predicted marks
and effective edge sets are identical to pre-delta; all 20 reference and auto30 RGB images are unchanged.

An auxiliary check over the mapped instance representatives found four false-positive **marks** removed in DEV and
four in HOLDOUT, with no added marks or removed true positives. This is not a re-score of Blender corner normals.
No Max or delivery edit was made. Evidence (one crop, pixel counts, hashes):
`G:/Мой диск/AGR-evidence/smoothing-groups/round6-row16/`.
