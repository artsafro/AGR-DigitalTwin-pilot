# Measured single-floor wall review (#2286)

An adapter calls these shared commands on an operator-owned job and versioned scratch paths. Blender runs headless; the original FBX and Step 0 are read-only. The commands do not open live Max, fit windows, repeat floors or publish delivery.

```text
agr scene apply-decision JOB --split STEP0 --decision JOB/gate1/confirmation.json --out COPY
agr body-plan COPY --floor 11.100..14.250 --out MEASURED
agr body MEASURED/BodyPlan.json NEW_BODY
agr body-sheet COPY MEASURED NEW_BODY --out REVIEW --zone-window EXACT_SOURCE_NAME
```

`--blender EXE` is optional. For `agr body`, place `--blender EXE` before `MEASURED/BodyPlan.json`. The source readback normally uses Blender 4.4 (or `AGR_SCENE_BLENDER`). Without `--out`, `apply-decision` uses `JOB/applied-scene`; the output must still be new. The other commands require a fresh output path. Use a new version after a failed attempt; absence of the final report is not success.

## Inputs and boundaries

- Step 0 is a concrete `agr scene prepare` result with `scene_layers.blend`, `split_PROPOSED.fbx` and `census.json`. Put their SHA-256 values in distinct `kind: model` PartsList source entries with those exact basenames as references. The exact in-band object names, not display labels, belong in the individual part's `kind: object` sources. Supported active groups: `part_class` `wall`, `window`, `decor`; group IDs in the decision's `deferred_groups` take precedence. Out-of-scope meshes keep their original layers and are listed; no deferred geometry goes to the body builder.
- Use `JOB/PartsList.json` and `JOB/gate1/sheet.png`. The `agr-gate1-confirmation/1` record binds their exact bytes with `parts_list_sha256` and `sheet_sha256`, requires `stage: gate1`, `decision: accept`, `status: project`, source, actor, exact text, time with offset and HTTPS `project_ref`. `deferred_groups` lists exact PartsList IDs. A local reply, a rejected/revision reply, a synthetic PartsList, or any digest mismatch refuses. This is the narrow project-record reader for #2286 until the common reader lands (#2276); the trusted adapter verifies project authority before passing a record. Hashes authenticate neither the actor nor an untrusted producer. Do not turn a CLI prompt into a project record. K3 composition authority: [#2286 comment](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2286#issuecomment-7411093802); decision registry owner: #2285 (do not duplicate that row here).
- `applied.json` binds the decision, Step 0 and the new files by hash. `scene_layers.blend` and `split_CORRECTED.fbx` preserve the inventory; `AGR_BODY`, `AGR_WINDOWS`, `AGR_DECOR_INSET`, `AGR_DEFERRED` are explicit groups. The applied copy is reference geometry, not the model. Only `agr body` builds the fresh wall mesh, using the D373 lattice.

## Measurement and display

`measurements.json` (`agr-body-measurement/1`) records wall mesh names, floor and contour, source-support section samples, unmatched window references, unlinked wall apertures and spans where apertures could not be measured. Each linked opening records `window`, `wall_faces_from`, `side` (zero-based contour edge), `s0`/`s1` (perimeter distances), `bottom_m`/`top_m` (world Z), `jambs_world_xy_m`, `tangent_xy`, `inward_xy`, `width_m`, `height_m`, `sill_m` (relative to floor), and `reveal_m`/`source_face_depths_m`. `screened_by_return_m` records partial occlusion of a reveal by a setback. All lengths are metres unless the field says `mm`. Window geometry is a matching hint; wall faces supply dimensions. The reported deviation is the maximum over the checked cap contours and solid-side midpoint sections, not a continuous whole-floor bound, nor material or delivery validation. The one-band kernel refuses non-coincident caps, unsupported apertures and missing wall support instead of inventing a solid or increasing thresholds.

The `body-sheet` fallback is specific to the new wall body; it does not replace `agr stage-sheet` for other stages. Read and verify `receipt.json`, `status: awaiting_decision`, `inputs_sha256` and the PNG `sha256` before showing the image. `--zone-window` is an exact matched window anchoring zone A; omitted means the first measured opening in perimeter order, not an inferred project landmark. Attach `png` **inline** with `judge` and `reply_options`, then stop. A returned path (including a Markdown link) is not evidence the client displayed pixels. Do not run the next stage or infer wall acceptance from the earlier composition decision, prior model or application report. If the adapter has no calls or inline-image support, report the missing operation rather than starting a different builder.

## G22 body 2: authorized contour reconstruction [D473]

Only for the G22 body 2 replay on +5.300…+8.300 m, [Artem approved](https://github.com/artsafro/AGR-DigitalTwin-pilot/issues/2286#issuecomment-7414700866) restoring the outer contour from original wall sections and the #1619 closure schedule. This is not a fallback for a failed cap measurement on another object. The G22 Step 0 is an immutable copy from the historical Revit crop; the accepted v002r1 body is for the independent comparison only.

Bind `JOB/ContourSchedule.json` as an exact `kind: model` PartsList source. The JSON has exactly `schema: agr-wall-section-schedule/1`, `source_sha256`, `floor_m: [z0, z1]`, `levels_m` (increasing interior world-metre cuts), and `closure_polygons_xy_m` (source-coordinate polygon rings from the schedule). Run `agr body-plan COPY --floor 5.300..8.300 --contour-schedule JOB/ContourSchedule.json --out MEASURED`. The applied copy, schedule, source and band must agree. Keep original wall triangles crossing the band so the sill and reveals can be read even when a sill coincides with the band boundary.

The reconstructed contour is not opening evidence: only enclosed holes in original wall faces with measured reveal support can produce openings. Window references identify them, never supply dimensions; unsupported spans and unmatched references are reported and do not create cuts. The `cap_deviation_mm` is `null`; the sheet shows the sampled discrepancy to source wall sections (including sections through open apertures). Compare the new native body to v002r1 in separate solid sections and report the maximum independently. Neither comparison approves the new body.
