# Materials

Keys: `reg p.N` = `Rasporyajenies19012026trebovaniya(2).pdf` page N. `local:` relative to the repo root (AGR knowledge base; AGR `docs/` lives in `docs/agr/`).

## Regulation - both profiles
- Shaders only: Standard (Legacy), Physical Material, Principled BSDF. Third-party renderers (VRay, Octane, Corona, Arnold, etc.) forbidden. reg p.8 §4.1, p.29-30 §4.1.
- Material properties/texture only in PBR paradigm, via extra maps or placeholders. reg p.8 §4.4.

## NPM
- Translucent-part material: no texture maps; color only via material params; opacity = 50% (constant). reg p.8 §4.2-4.3, p.2 term, p.13 fig.1.
- Opaque material count = texture set count. reg p.9 §4.5.
- Translucent materials <= 7, named `M_Glass_01..07` project-wide. reg p.9 §4.6, p.13 §3.5.
- Glass display mandatory when present; two methods, can be combined in one project: (1) opaque glass in atlas (not a separate object) using roughness+metallic maps; (2) translucent glass as separate object with special material. reg p.10 §7.
- NPM translucent glass needs simplified interior (walls/floor/ceiling) where visible through it. reg p.8 §3.12, p.13 fig.1a.

## VPM
- All texture paths removed from materials in FBX. reg p.30 §4.2.
- Max 7 materials per geometry object. reg p.30 §4.5.
- Main uses one material/slot until > 100 UDIM maps; then extra slots (<= 7) with sequential SlotNumber. Do not split Main by slots below 100 maps. reg p.30 §4.3-4.4.
- Do not group `*_MainGlass` with `*_Main` (or `*_GroundGlass` with `*_Ground`) under one parent (multi-sub) material. reg p.30 §4.4.
- Glazing: one object per model, special material, no texture maps; different physical/visual glass -> different materials, max 7; glass properties go to GeoJSON `Glasses`. reg p.32 §8.1-8.2, p.55.
- SlotNumber (1-7) is a label to pair material and texture set, unrelated to editor/engine slot numbering. reg p.21-22 term, p.35 §11.
- Emissive: glow via ERM red channel only; glow color from Diffuse. reg p.37 §14.

## Project rules / lessons
- Material registry: stable internal `MAT_xxx` with source (PDF sheet/fragment), status proposed/approved/conflict; keep NPM atlas region, VPM map/UDIM and DCC slot as separate fields; `MAT_xxx`/`WIN_xxx` are internal IDs, not delivery names. local: docs/agr/DIGITAL_TWIN_AI_PROJECT_BRIEF.md#4 (project decision).
- Re-generation must never overwrite approved entries; conflicting proposal stored separately. local: docs/agr/decisions/ADR-0003-contracts.md (project decision).
- Material decisions trace to source sheet; pixel-measured size without scale reference is not a design dimension; color/brightness alone does not prove a material. local: docs/agr/DIGITAL_TWIN_AI_PROJECT_BRIEF.md#4; local: docs/agr/inventory/NPM_VPM_MAP.md (project decision).
- When album sheets conflict (facade legend vs spec sheet vs Revit names), user picks the source; record choice, keep old names untouched. local: docs/agr/decisions/OBR22_FACADE_PDF_UV_TRIAL.md (lesson).
- Colors sampled from PDF raster are color probes, not calibrated RAL; procedural textures are not manufacturer samples. local: docs/agr/decisions/OBR22_FACADE_PDF_UV_TRIAL.md; local: docs/agr/decisions/OBR22_PROCEDURAL_TEXTURES_V010.md (lesson).
- Roughness/metalness/glass derived heuristically from image brightness/white windows = proposals only until approved by a human. local: docs/agr/decisions/ADR-0004-reuse-installed-toolchains.md; local: docs/agr/inventory/INTEGRATION_PLAN.md#INT-003 (project decision).
- Finish colours follow the object's previous accepted iteration and the source; check both before mapping an atlas (TOW02: copings, roof and band dark) [D184]. local: jobs/vyatskaya-tow02/REVIEW-514.md (project decision).
- Ambiguous faces stay finish_id 0 (highlighted pink) until user decides; never assigned arbitrarily. local: docs/agr/decisions/OBR22_FACADE_PDF_UV_TRIAL.md (project decision).
- One shared set of seamless 2K maps for visualization across buildings (not per-building duplicates); per-building atlases keep their own tints. local: docs/agr/case_studies/FACADES_ATLAS_PARTIAL_ACCEPTANCE.md (project decision).
- Window frames in VPM: separate flat untextured material (no extra UDIM) was the working variant; glass separate by material. local: docs/agr/decisions/OBR22_SHARED_UV_V011.md (lesson, working variant only).
- Keep chain source material -> face/instance -> finish -> atlas region; generic names ("auto", "Material") and texture names don't prove finish; Revit structural-material parameter is not wall finish. local: archive/2026-11:jobs/GLB-NPM/AUDIT_AND_PLAN.md; local: jobs/OBR22-K02/STATE.md (lesson).
- Material IDs of the working model follow group ranges (`standards/material_id_ranges.yaml`: 1-5 facade, 6-10 reveals, 11-15 openings, 16-20 metal, 21-25 roof, 26-30 attachments, 31-35 interior); an unused range stays empty. They are a reading scheme only: UDIM tiles/slots are assigned on export by the regulation, glass always 1001. Boundaries are still a test. local: docs/adr/0001-material-ids-are-a-reading-scheme.md; historical: archive/2026-11:docs/HARNESS_PLAN.md#6.
- A working-mesh face material ID >= 1001 is an error. The team script writes the UDIM tile into that ID; the pilot scheme stays 1-35 and export still renumbers tiles 1001-1100 [D030]. Mixing the two breaks the legend. `check_material_ids` (`src/twinqa/geometry/checks.py`) fails the face. Export tile numbering is a separate check and is not this rule. Quote from `UDIM-MultiSub_Universal(max22-26).ms` (the script is not in this repo):

```
fn getUDIMFromUV u v =
    return 1001 + udimU + (udimV * 10)
```

  `UDIM-MultiSub_Universal(max22-26).ms:1` and `:5` (`1001+floor(U)+10*floor(V)`). local: docs/research/team-scripts-audit.md (project decision [D030]).
- finish_id = Blender slot index + 1 = 3ds Max material ID; keep a material_ids.json to verify reorderings after import. local: archive/2026-11:jobs/MASHI-LP/MASTER_DIRECTIVE.md; local: archive/2026-11:jobs/GROUND-PROJECTION/RESULT.md (lesson).
- Glass: separate material, transparency from shader, never reuse frame color for glass; export glass as separate mesh in final FBX. local: jobs/REVIT-OPENINGS/outputs/diffuse-v001/README.md (project decision).
- Do not auto-transfer old model material slots to new surfaces without checking correspondence. local: archive/2026-11:jobs/MASHI-LP/MASTER_DIRECTIVE.md (lesson).
- K3 typical-floor visual review: [D479] accepts the v005 brick (ID1) and aperture reveals (ID3).
  [D481] accepts v006 groups A/C as brick and B as the location of ID2 ACP, not the panel geometry;
  D was unassigned at v006. [D482] replaces the separate inset for these panels with a single body mesh;
  its slopes, ends and the visible remainder of B use ID2. [D483] accepts 55 v011 wall returns as ID1
  and 50 upper risers as ID2. [D484] accepts v012: the remaining 12 vertical returns use ID1 and nine upper
  50 mm strips use ID2; the schedule is accepted before the joint and UDIM review. Apply on a copy, not frozen v010.
  The job IDs are review labels, not export slots or UDIM tiles. See the
  [K3 state](../../jobs/4bk-k3/STATE.md#typical-floor-111-m--working-id-review-2302) for the exact acceptance scope.
