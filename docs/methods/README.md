# Methods catalog

Several ways to solve each modelling, texturing and source task, measured on the same fixed objects, with a
short guide saying when each way is better. Judged by numbers, not by eye (requirement of issue #706).

- One folder per task class: `docs/methods/<class>/`.
- `VARIANTS.md`: each variant's idea, tool (3ds Max / pymxs, Blender / bpy or geometry nodes, our kernel,
  Revit export clean-up), inputs, steps, script path and limits.
- `results.jsonl`: one measured JSON row per (variant, benchmark object), appended by
  `tools/methods/run_variant.py`. Rows are never edited; a re-measurement is a new row.
- `RESULTS.md`: the comparison table, generated from `results.jsonl` by `tools/methods/results_md.py`.
  Do not edit it by hand. Its row ids (R1, R2, ...) are the line numbers of `results.jsonl`.
- `WHEN.md`: decision guide, at most 15 rules "use A when ..., B when ...". Every rule cites at least
  one RESULTS row id. A rule without a measured row is not written.

Our own code only: team scripts and plugins are described by their logic in `docs/research/`
(team-scripts-audit, team-plugins-audit, 3dsmax-scripting); their text is never copied (public repo).

## Classes

| Class | Status | What a variant produces |
|---|---|---|
| [building-body](building-body/VARIANTS.md) | **superseded for stage 1** [D373], [D392] (3 variants x 3 objects + source reference retained) | Historical comparison only; use [the lattice body route](../domain/areas/body.md) for production |
| [windows-glazing](windows-glazing/VARIANTS.md) | **measured** (3 variants x 3 objects + source reference) | windows, frames and glass (geometry or atlas planes) |
| [ground-terrain](ground-terrain/VARIANTS.md) | **measured** (3 variants x cells 4 / 2 / 8 m + reference row) | Ground surface: relief, paving, kerbs, layers |
| [ucx-collisions](ucx-collisions/VARIANTS.md) | **measured** (5 variants x 3 objects) | VPM UCX collision pieces |
| [texturing-by-drawings](texturing-by-drawings/VARIANTS.md) | stub | UV + textures from the drawings (unique unwrap / trim sheet / procedural joints, then UDIM -> atlas) |
| [sources](sources/VARIANTS.md) | stub | clean input: Revit -> FBX, DWG -> model, supplied-FBX repair |

## Benchmark set

`benchmark/methods/benchmarks.json`: KPP1 (VPM v005), TEC26 AC08 (pilot v010), TOW02 (export-v005),
Vatutino Ground v014, with the classes that apply to each. The model files are private: only their
sha256, the local copy path under `C:/x/methods/src/` and how to fetch them are committed.
The runner refuses a class that is not listed for the object.

## Measuring one variant output

```
uv run python tools/methods/run_variant.py <output .fbx|.zip> --bench <id> --class <class> --variant <name> \
    [--variant-report <out>.variant.json | --wall-time-s S] [--render <view>=<png> ...]
```

Exit 0 appends one row; 2 = measurement error, nothing appended; 4 = refused (unknown benchmark or class,
results path aliasing an input, bad wall time). `results.jsonl` and `RESULTS.md` are published through an
exclusively created unique temporary file (`tools/methods/safe_write.py`); a symlinked or hard-linked target
is refused, and the batch checks every planned output against every benchmark input before its first write.

## Row fields

| Field | Meaning | Null when |
|---|---|---|
| `wall_time_s` | variant build time from its report (after import, up to the end of the export) | no report / time given |
| `triangles` | `model` = all non-UCX triangles, `ucx` = all UCX triangles | - |
| `objects` | meshes, model meshes, UCX meshes, non-mesh objects | - |
| `xview` | Overlapping Vertices / Faces over every non-UCX mesh, shared thresholds 2 mm / 5 mm / cos 0.9999 (0.81 deg) from `src/dt_ai/ops/inv_xview.py`, never changed here | no model mesh |
| `ucx` | V010 (present, slots, budget [D012], intersections, coverage, advisory gap, shape) and V012 UCX names from `twinqa.scene`; `status` fail = a gating check fails, pass = all pass, open = no fail but a gating check is not_run / review; plus closed-convex count | - (no UCX = fail) |
| `texel` | min / median px/m over every polygon edge (`twinqa.uv.edge_densities`); texture side from the readback, or per UDIM tile from the package's diffuse PNGs | no texture size, no UV, a UV tile without a diffuse PNG |
| `file_size_bytes` | size of the measured output (FBX or ZIP) | - |
| `matid` | material-slot integrity: every used material index has a non-empty slot, no unused slot, no slot on UCX; `material_ids` = indices used | no extra readback |
| `render_score` | SSIM, luma, 7x7 window, on aligned renders of the benchmark's reference views (same size, no resampling); mean over the views | the benchmark has no reference picture, or no render was given; a partial or mismatched set is an error, never a score |
| `class_metrics.windows` | windows-glazing: `*_MainGlass` object count, glass triangles and share of model triangles; frame = polygons on a slot named `*Frame*`, per connected component the extent along its smallest principal axis (min / median / max m) | share: no model triangle; frame: no extra readback, no per-polygon material index, no frame slot used |
| `synthetic`, `synthetic_reason` | the row's inputs are synthetic (not from the real object's sources), and why; written by `run_variant.py --synthetic REASON` (a blank reason is refused); required for building-body [D187]; absent in rows of other classes | - |
| `class_metrics.body` | building-body: one-sided deviation source -> variant (max / p95 m; source non-UCX surface samples, <= 20 000, exact point-triangle distance to the nearest variant model triangle); closed shells = connected components (vertices welded within 0.1 mm) whose every edge is used by exactly two triangles in opposite directions, with no duplicated triangle, no zero-area triangle and an enclosed \|volume\| > (0.1 mm)^3; share = their triangles / all model triangles, weld-collapsed triangles included (a non-manifold edge opens its whole component; `open_reasons` counts the first failing test per component); model triangles vs the 150 000 budget [D010] | deviation: no source readback, no source or variant model triangle; share: no model triangle |
| `class_metrics.ground` | ground-terrain, against the benchmark source FBX as the reference surface (sha256 checked) in the world frame of both `<fbx>.placement.json` sidecars: dz = output - reference top surface on the centres of a fixed 1 m XY grid anchored on the reference bbox (max and p95 of abs, mean signed; samples both / missing / extra), triangles (output and reference), holes >= 1000 m2 in the XY footprint (closed by 1 cm) vs the reference and how many match one, exterior boundary length and its difference, UV present; `surface_evidence` per side (FBX sha256 binding of the readback and extra readback, index space, triangulation source: imported loop triangles with their own vertex list, or a reconstructed polygon fan), `surface_verified` (both sides imported and bound) and `surface_note` (#1954) | dz and footprint: no reference FBX, no placement sidecar, no common sample, readback evidence not bound to its FBX by `source_sha256`, extra triangles without their own vertex list (index space unknown); UV: no `uv_channels` in the readback; evidence of another FBX or extra vertices that are not the readback mesh's is an error (no row) |
| `input` | the variant report's `input` block (kind, path, sha256 of what the variant was built from) | no variant report or no block |
| `methods_only` | the variant report's `methods_only` block (#733): `delivery` false, `gates_skipped` true, `failed_gates` names; the variant name must contain `methods-only` and RESULTS.md marks the row `[METHODS-ONLY, not a delivery]` | absent for a normal (gated) build |
| `class_metrics.ucx_fit` | one-sided model -> UCX deviation [D134] (max, p95, share over 0.1 / 0.3 / 1 m) on surface samples; voxel UCX volume, model envelope (closing 1 m), UCX outside the envelope, envelope left uncovered | no UCX piece; any UCX hull rejected by the welded-hull contract (`rejected_hulls` names each with its reason, #2210) |

The shares over 0.1 / 0.3 / 1 m are measurements only: no Ground / pedestrian / other-OKS zoning is done, so
they are not the R11-R13 verdict.

## Adding a class or a variant

1. Write the variant into the class `VARIANTS.md` (idea, tool, inputs, steps, script path, limits).
2. Its script writes the output to a new path (never the source) and a `<out>.variant.json` with `ok` and
   `wall_time_s`.
3. Measure with `run_variant.py` on every benchmark object the class applies to; regenerate RESULTS.md.
4. Update WHEN.md only from rows; each rule cites its rows.
