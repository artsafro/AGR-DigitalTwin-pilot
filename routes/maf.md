# New MAF modelling: passport → Forma → Blender handoff

This is the **new-model** branch of the [site trail](site.md). It does not replace the catalogue-first search,
MAF acceptance, profile-specific UV/atlas work, placement or delivery. Start with the job passport and the
[MAF requirement sheet](../docs/domain/areas/groundel-maf.md). The [modelling skill](../.agents/skills/model-maf/SKILL.md)
keeps the selection and longer site procedure.

## 1. Build the form in Forma by default [D457]

Freeze the exact passport dimensions, picture/drawing, axis convention (X length, Y width, Z up), distinguishing
features and finish assignments before drafting. Write Forma-Pipe in metres and keep the source recipe and
version in the job evidence. Use CLI **0.4.4** via an external installation or `npx` cache, not a repo-local
binary or dependency. Inspect the `.glb` producer status; strict evaluation does not verify fidelity.

```bash
npx -y forma-3d@0.4.4 eval --dialect pipe --unit m --strict --scene --out NEW.glb FORM.pipe
```

Use headless Blender instead if Forma cannot express the required perforation, profile or organic shape at
the needed fidelity. The modeller chooses and records the specific unsupported feature and evidence in the job
report. Do not simplify away that feature just to stay in Forma. Forma triangles are acceptable; the Blender
fallback keeps its usual master-topology practice. See [#2253 evidence](../docs/research/forma-maf-ab-2253.md)
for the measured trial and the limits of the result, not delivery approval.

## 2. Hand off the GLB in one command

```bash
uv run python -m tools.blender.forma_maf_handoff INPUT.glb PROJECT-MATERIALS.json NEW_DIRECTORY
```

Use a static opaque indexed-triangle GLB with named parts and explicit materials. Outputs are new-only under an
existing parent. The source manifest binds exact bytes and maps every used GLB material name to the approved
project finish ID. Use the explicit per-project mapping principle of [D452]; the published catalogue and the
job's approved finish evidence (for example [D423] for Staropetrovskiy) remain the authority. This command does
not allocate IDs or approve finishes.

```json
{
  "schema": "forma-maf-handoff/1",
  "source_sha256": "<SHA-256 of INPUT.glb>",
  "project": "<passport project>",
  "scheme_ref": "<approved finish scheme and revision>",
  "materials": {"pale_frame": "MAF_ID34_paint_ral1015"}
}
```

The pinned headless Blender runner welds only split boundaries within a part, in world metres. It reports
removed vertices and actual maximum displacement against the 1 µm [trial](../docs/research/forma-maf-ab-2253.md)
limit. It rejects lost triangles or unresolved open/non-manifold topology, retains authored sharp edges and
uses 40° angle smoothing until #2252 lands. It builds single-channel draft UVs, binds the declared material
IDs and writes `model.fbx`, `readback.npz`, `blender.log` and `report.json` after a clean FBX reimport. It does
not rescale the model to meet the passport or bake an atlas. Use the [draft publication route](../docs/scenarios/library-publish.md)
[D421]; not an accepted asset or a delivery package. Profile UV slot placement, tile/seam/texel inspection and
atlas baking remain later steps.

## 3. Observe the source silhouette and bend segments

```bash
uv run python -m tools.blender.forma_maf_checks HANDOFF_DIRECTORY REFERENCE.json
```

Prepare an independent 1-bit PNG (white = occupied) for each trustworthy front/side or key view. Record its
source page, hash, projection axes and bounds from the drawing/reference. Use one common frame, scale and
raster; no separate bbox normalization, best-angle search or candidate-based threshold selection. A photo
without a defensible camera match is **not** an orthographic truth mask. For T22 include the key plan view:
length and width alone cannot distinguish the transverse row from the diagonal placement seen in the Aira
reference.

`REFERENCE.json` uses schema `forma-maf-observe/1`, `source_ref`, `fbx_sha256`, `views`, `bends` and
`no_bends_reason`. `views` is keyed by view name; each value has `path` (PNG relative to the manifest),
`sha256`, unit axes `u` and `v`, `bounds` (`[u_min,v_min,u_max,v_max]`, metres) and `threshold`.
`bends` is keyed by feature name; each value has `threshold_deg`, `min_sweep_deg` (minimum reference-informed
absolute turn), and one witness: `vertices` for a continuous longitudinal edge chain, or `rings` for consecutive
complete sweep cross-sections. Both use ordered sequences of zero-based readback vertex indices. The ring
method measures the centreline without mixing in radial tessellation. Use `readback_vertex_ranges` to locate
parts; sample every required source bend across its span, not a detour across triangles. If the source has no
eligible bends, use an empty `bends` and explain in `no_bends_reason`; otherwise leave that reason empty.

The checker prints per-view IoU and per-bend segment count, total and worst turn. Use a per-view threshold
calibrated on a retained conforming and non-conforming control; 15° is the starting segment calibration, not a
regulatory limit. Equality at either threshold is non-pass. Exit 1 means a measured check failed; exit 2 means
evidence was invalid/missing. These are OBSERVE diagnostics: record failures in the job report, do not claim a
visual pass or silently move a threshold, and keep existing per-item human verification.

For the T22 pilot, use the vendor-derived plan registered to the passport frame, not the uncalibrated
catalogue photograph: IoU threshold 0.45 rejected both #2253 transverse layouts (0.268/0.258) and retained
the seven diagonal arches (0.576). At the 15° bend threshold, all six retained #2253 Forma arches failed
(16.0–28.9°); the newer seven measure at most 9.1°. Those thresholds are not a substitute for calibration on
another part or view. The Russian sheets and SHA-256 manifest are in `G:/Мой диск/AGR-evidence/forma-maf-route/run-7559/`.
