# Smoothing groups on MAF / NPM meshes (Blender tool)

Owner: #2252. Rule: `src/dt_ai/geometry/smoothing_rule.py`; tool: `tools/blender/assign_smoothing.py`.
Truth: Artem's `groundel_npm_v002.blend` [D458]. The acceptance target is the shading in Blender [D465].

## When

MAF Step 6 (hard edges, MAF-20) and any NPM mesh before the delivery FBX, after geometry and before material IDs
and the atlas. Imported FBX custom normals are cleared first [D259].

## Rule (default `--mode member`, fitted on D458 DEV, confirmed on HOLDOUT in Blender edges)

Face width = farthest face vertex from the edge line; `wmax`/`wmin` = wider/narrower of the two faces.

- dihedral <= 30 deg: smooth;
- bent thin member: `wmax` <= 0.05 m, `wmin/wmax` >= 0.8 (tube sides) and a face turns by 1-45 deg along the
  member (arch, ring, bent rail): smooth even at 90 deg corners;
- also smooth a long thin corner (length > 2 × `wmax`, `wmax` <= 0.06 m, `wmin/wmax` >= 0.7) when a transverse turn
  of 5–50° shares its endpoint, including across one coplanar triangle diagonal. A straight bar has no such turn;
- thin member (`wmax` <= 0.08 m): hard above 70 deg (round 4-12-gon tubes and rods smooth);
- thick parts: hard above 40 deg unless a supported curve chain continues it and its dihedral is at most 45 deg.
- short open square post [D470]: smooth the four axial corners only for an isolated sleeve with two matching open
  quadrilateral rims, near-right corner angles, width below `open_post_width_m` (0.06 m), and length between 8 and 16
  rim widths (exclusive). Capped bars, incomplete strips and longer uprights do not use this exception. Set the width
  to 0 to reproduce the pre-delta round-6 rule.

## Older mode `rule` (crease chains, round 2)

- dihedral <= `smooth_below_deg` (20): smooth;
- dihedral > `hard_above_deg` (50): hard;
- in between: smooth only when the edge belongs to a sampled curve - a chain of >= `min_segments` (2) flat strips
  of similar width (ratio <= `width_ratio`, 2) and similar crease angle (+-`angle_tol_deg`, 8) bending about
  parallel axes (+-`axis_tol_deg`, 25). Arches, cylinders and rounded edges are smooth even at 36-45 deg steps
  (auto smooth 30 facets them); a single chamfer or a seat-to-back crease stays hard (auto smooth 60 loses it).

## Run

```bash
# headless, one Blender process (the flags of dt_ai.core.blender_runner.blender_command);
# exit 0 pass, 1 face drop or shading/round-trip mismatch - 1 = also an unhandled Python error (traceback),
# 2 refused paths/input
"C:/Program Files/Blender Foundation/Blender 5.1/blender.exe" --background --factory-startup \
  --disable-autoexec --python-exit-code 1 \
  --python tools/blender/assign_smoothing.py -- --input IN.blend --output OUT.blend --report REPORT.json \
  [--mode member|rule|angle] [--param thin_width_m=0.08 ...]
```

In the Blender UI, work on a versioned copy with baked metric mesh scale: run the file in the Text editor -> 3D View
sidebar `AGR` -> `Assign smoothing` (selected meshes). Inspect curved spans and sharp joints under studio light;
save a new `.blend`, leaving the source and any accepted delivery intact. Shared mesh datablocks receive one assignment.

`REPORT.json` per mesh: `hard` marks, `seams_split` (unwelded geometry is not edited), and `shading_mismatch` (effective
corner-normal splits and assigned marks differ; inspect, do not treat a file's existence as pass). Native mode does not
discard open sharp edges for group compatibility. `roundtrip: {"status": "not_requested"}` is expected in native mode.
`dropped` lists original zero-based polygon indices and reasons (e.g. `{"face": 4, "reason": "collapsed-by-weld"}`).
These polygons remain in the output mesh but do not enter smoothing classification. Other meshes are still processed;
the output and report are written with `status: "fail"` and exit 1 when any polygon is dropped. `dropped_edges` is the
separate count of edge exclusions (e.g. mesh boundaries); edge exclusions alone do not fail a run.
Optional diagnostic only [D465]: `Check FBX round-trip`, or explicit `.fbx` output (legacy, which drops unrepresentable
open sharp edges and reports them in `open_hard_smoothed`). Do not use that export to judge the `.blend` shading.

## Measure

- Truth [D458]: `tools/blender/smoothing_truth_dump.py IN.blend|IN.fbx OUT.jsonl` (world meshes + visibly hard
  edges), then `uv run python tools/research/smoothing_score.py truthmap TRUTH.jsonl --objects OBJ.jsonl --out
  MAPPED.jsonl` splits the merged truth back into the scene objects.
- Use the round 6 replay and native metrics listed in [the experiment log](../research/smoothing-groups-2252.md#round-6-blender-acceptance-d465).
- Older: `observe|maxcheck` with a Max dump (`tools/max/maf_smoothing_max.py`, batch only, on a copy).
