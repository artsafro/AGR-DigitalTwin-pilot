# Smoothing groups on MAF / NPM meshes (Blender tool)

Owner: #2252. Rule: `src/dt_ai/geometry/smoothing_rule.py`; tool: `tools/blender/assign_smoothing.py`.
Truth: Artem's `groundel_npm_v002` [D458].

## When

MAF Step 6 (hard edges, MAF-20) and any NPM mesh before the delivery FBX, after geometry and before material IDs
and the atlas. Imported FBX custom normals are cleared first [D259].

## Rule (default `--mode member`, fitted on D458 DEV, confirmed on HOLDOUT in Blender edges)

Delivered FBX groups (`member_fbx`) give no HOLDOUT gain yet: 0.901 vs auto smooth 45/60 FBX 0.902/0.906
(`docs/research/smoothing-groups-2252.md`, round 5).

Face width = farthest face vertex from the edge line; `wmax`/`wmin` = wider/narrower of the two faces.

- dihedral <= 30 deg: smooth;
- bent thin member: `wmax` <= 0.05 m, `wmin/wmax` >= 0.8 (tube sides) and a face turns by 1-45 deg along the
  member (arch, ring, bent rail): smooth even at 90 deg corners;
- thin member (`wmax` <= 0.08 m): hard above 70 deg (round 4-12-gon tubes and rods smooth);
- thick parts: hard above 40 deg.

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
# exit 0 pass, 1 round-trip/shading mismatch - 1 = also an unhandled Python error (traceback, nothing written),
# 2 refused paths/input
"C:/Program Files/Blender Foundation/Blender 5.1/blender.exe" --background --factory-startup \
  --disable-autoexec --python-exit-code 1 \
  --python tools/blender/assign_smoothing.py -- --input IN.fbx --output OUT.fbx --report REPORT.json \
  [--mode member|rule|angle] [--param thin_width_m=0.08 ...]
```

In the Blender UI: run the file in the Text editor -> 3D View sidebar `AGR` -> `Assign smoothing`
(selected meshes) and `Check FBX round-trip`.

`REPORT.json` per mesh: `hard` edges, `open_hard_smoothed` (hard edges inside one smooth region that FBX
smoothing groups cannot carry - smoothed and reported), `seams_split` (edges kept split by unwelded vertices -
always hard), `shading_mismatch` (corner normals disagree with the assigned edges; must be 0) and `roundtrip` (FBX
`LayerElementSmoothing` bitmasks re-read with Blender's FBX parser give exactly the assigned hard edges).
Export with `mesh_smooth_type='SMOOTH_GROUP'`; Max reads those bitmasks as its smoothing groups.

## Measure

- Truth [D458]: `tools/blender/smoothing_truth_dump.py IN.blend|IN.fbx OUT.jsonl` (world meshes + visibly hard
  edges), then `uv run python tools/research/smoothing_score.py truthmap TRUTH.jsonl --objects OBJ.jsonl --out
  MAPPED.jsonl` splits the merged truth back into the scene objects.
- `smoothing_score.py score|sheet MAPPED.jsonl`: hard-edge precision/recall (method suffix `_fbx` = after closing
  open hard edges, what the FBX groups deliver) and the truth | auto smooth 30 | tool sheet.
- Older: `observe|maxcheck` with a Max dump (`tools/max/maf_smoothing_max.py`, batch only, on a copy).
