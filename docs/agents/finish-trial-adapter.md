# Local exterior finish trial for OKS VPM (#2300)

OpenCode and DSH use the same repository command through their terminal tool (run from the
pilot checkout). No per-client geometry script or live preset change is needed. Call it only
when the operator requests a finish comparison; it is not an automatic stage transition.

```bash
uv run agr finish-trial REQUEST.json --working-ids-receipt ID-ACCEPTED.json --out NEW_TRIAL_DIR
# Only on a separate explicit request, e.g. K3 where working IDs are still pending:
uv run agr finish-trial REQUEST.json --experiment --out NEW_TRIAL_DIR
```

The ordinary route must pass the **existing human ID acceptance**, bound to the exact input
scene: `{"status":"working_ids_accepted","scene_sha256":"…","approval_ref":"…"}`. If the job
has no such acceptance, do not make a receipt, pass a trial receipt in its place or automatically
retry with `--experiment`. For an explicit experiment the request still needs the existing body
acceptance, exterior-face evidence and the operator's explicit trial choice. These references
are caller attestations to decisions that already exist; the CLI checks their presence, scope
and scene identity, not human identity, and it never issues an approval.

## Request

Paths are relative to the request file unless absolute. Here is a synthetic example (replace the
scene digest, references and measured geometry; do not reuse the example face numbers):

```json
{
  "scene": "accepted-copy.blend",
  "scene_sha256": "<SHA-256 of accepted-copy.blend>",
  "body_acceptance_ref": "Existing acceptance of this SM_Body_Main",
  "region": {
    "exterior_evidence_ref": "Drawing A-01 callout 7 registered to this exterior field",
    "face_indices": [0],
    "normal_xy": [0, -1],
    "depth_m": 0,
    "bounds_m": [0.2, 1.4, 0.2, 1.4]
  },
  "finish_source": {"status": "unknown"},
  "trial_authorization_ref": "Operator requested local tile trial on the registered field",
  "trial": {
    "tile_mm": [280, 85],
    "joint_mm": 10,
    "alternate_phase_fraction": 0.5,
    "color_srgb": [105, 63, 67],
    "color_ref": "Digital swatch, source file and sample location (not calibrated RAL)"
  }
}
```

- `finish_source.status` is independent of the trial authorization. Use `unknown` (optional
  `context_ref`) when no applicable finish source is established, `referenced` with `ref` for a
  source/callout without project acceptance, or `project_confirmed` with `ref` and `approval_ref`
  for an **existing** applicable project decision. A mesh/material label, RAL, colour sample or
  authorization to try a material is not such a decision.
- This adapter handles one vertical planar rectangular facade field at a time. Supply the
  confirmed outward horizontal unit normal `n=(nx,ny,0)`, depth along `n`, and bounds in metres
  `[min_u,max_u,min_z,max_z]` with `u` along `(-ny,nx,0)`. Register from the applicable source or
  a measured exterior witness first; don't infer exterior acceptance from a material ID or match
  by name. Face IDs are sorted zero-based native polygon indices at the bound scene version.
  Blender re-derives the intersecting coplanar outward polygon set (0.6 mm plane tolerance, projected
  overlap area greater than tolerance squared) and requires exact equality with the confirmed set.
- The copied shader masks the rectangular subregion even on polygons that extend outside it.
  Width and height mean tile face, excluding joint. Phase is an alternating shift as a fraction
  of the horizontal pitch; the joint and phase are both **trial**. No UVs or maps are generated.

## Result

Use only a successful exit and `receipt.json` in the fresh output directory. Show `before.png`
from the baseline and `after.png` from the reopened `trial.blend` (the same review camera).
The receipt records input/output SHA-256, exact changed face IDs, unmodified geometry/UV and
neighbour assignments, native scale, material provenance and whether it was an experiment.
The saved `.blend` is the original scene plus local material assignments; review camera and
lighting are temporary. A partial output has no successful receipt and must not be reused.
The trial is not working-ID acceptance, a floor texture map, UV authorization or a project decision.

## K3 control replay

See [the K3 evidence receipt](../research/k3-finish-trial-2300.md). For `88bb16f` behind `1ccfb7f`,
`Шт_фасад` is just the source name and RAL 020 30 20 occurs for both plaster and facing tile.
The finish source for the actual field remains **unknown**. Artem's brick choice authorized the
experiment only; the ordinary route still waits for ID acceptance.
