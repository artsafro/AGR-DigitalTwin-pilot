# Smoothing groups on MAF / NPM meshes (Blender tool)

Owner: #2252. Rule: `src/dt_ai/geometry/smoothing_rule.py`; tool: `tools/blender/assign_smoothing.py`.

## When

MAF Step 6 (hard edges, MAF-20) and any NPM mesh before the delivery FBX, after geometry and before material IDs
and the atlas. Imported FBX custom normals are cleared first [D259].

## Rule (crease chains)

- dihedral <= `smooth_below_deg` (20): smooth;
- dihedral > `hard_above_deg` (50): hard;
- in between: smooth only when the edge belongs to a sampled curve - a chain of >= `min_segments` (2) flat strips
  of similar width (ratio <= `width_ratio`, 2) and similar crease angle (+-`angle_tol_deg`, 8) bending about
  parallel axes (+-`axis_tol_deg`, 25). Arches, cylinders and rounded edges are smooth even at 36-45 deg steps
  (auto smooth 30 facets them); a single chamfer or a seat-to-back crease stays hard (auto smooth 60 loses it).

## Run

```bash
# headless, one Blender process; exit 0 pass, 1 round-trip/shading mismatch, 2 refused paths/input
"C:/Program Files/Blender Foundation/Blender 5.1/blender.exe" --background --factory-startup \
  --python tools/blender/assign_smoothing.py -- --input IN.fbx --output OUT.fbx --report REPORT.json \
  [--mode angle --angle 30] [--param smooth_below_deg=20 --param hard_above_deg=50]
```

In the Blender UI: run the file in the Text editor -> 3D View sidebar `AGR` -> `Assign smoothing`
(selected meshes) and `Check FBX round-trip`.

`REPORT.json` per mesh: `hard` edges, `seams_split` (edges kept split by unwelded vertices - always hard),
`shading_mismatch` (corner normals disagree with the assigned edges; must be 0) and `roundtrip` (FBX
`LayerElementSmoothing` bitmasks re-read with Blender's FBX parser give exactly the assigned hard edges).
Export with `mesh_smooth_type='SMOOTH_GROUP'`; Max reads those bitmasks as its smoothing groups.

## Measure

`uv run python tools/research/smoothing_score.py observe|score|sheet|maxcheck --help` - Max dump
(`tools/max/maf_smoothing_max.py`, batch only, on a copy) as truth, hard-edge precision/recall, curve check
and the truth | auto smooth 30 | tool sheet.
