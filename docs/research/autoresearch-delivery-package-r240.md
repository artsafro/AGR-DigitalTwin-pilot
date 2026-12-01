# R240 — Moskovsky v001: V004 dimension evidence before GroundEl join (OBSERVE)

## Frozen contract

Next check: V004 `MAF dimensions vs specification` (#1716). H240: the existing placement ledger and independent schedule, plus the exact upstream MAF FBX used in v001, are sufficient inputs for a complete, fail-closed per-instance dimension measurement without splitting or editing the delivered GroundEl. Preflight first: require a unique source-row ↔ producer-instance ↔ named FBX object relationship, or explicit producer-authored submesh membership, plus independent full L/W/H. Geometry proximity, equal counts or matching filenames alone do not constitute identity. Require full coverage for an adoption recommendation. Refute source sufficiency if a necessary input is demonstrably absent from the pinned set; do not generalize absence to all archives. If identities are available but fresh operand readback cannot be completed in the budget, mark inconclusive. Use the unchanged `maf_findings` for measured dimensions only; no new tolerance or package-validator hook. If the preflight refuses, no candidate ZIP is produced; the baseline is not a pair and there is no effect estimate.

- Official metric: median of 3 fresh `uv run --offline --locked agr validate COPY.zip --scene --profile npm --json` runs, using the R235 driver at `57050861f8cefce250f1e48acb2b6198787dadf6`. Count all non-`pass` applicable V001–V010 stages including `review`, `fail`, `not_run`, `error`; NPM requires V001–V006, V007–V010 N/A. Verify report target/revision and exact stage set. Expected baseline 4; any new lack of coverage is a loss. Historical R236 already exercised the merged triangulate and V004 split (#2175/#2174); Moskovsky triangulate produced identical bytes in all 3 pairs. This is not another triangulation trial. V001 `blocked: no source` (same-edition school OKS FBX + authoritative placement/project zero); V003/V006 policy decisions remain with R235, not guessed. Sokolniki and winding changes are out of scope (R239/R207).
- One source-feasibility candidate, one confirmation series, zero replacement candidates or threshold tuning. Stop at 480 s from the first baseline run launch or all in-scope readbacks complete. Baseline is observational unless the source preflight admits a candidate. Keep as shared package-step recommendation only if all required instances are supported, known-bad control fails before and passes after restoration, official V004 passes without other losses in all 3 paired runs, signed acceptance-sheet difference ≤0.5%, and displacement is 0 m for an evidence-only change. No sheet claim based on hashes. An absent candidate is not measured; no unmeasured stage becomes pass. No edits to validators, tolerances or production files, no source substitutions.
- Diagnostic control at existing dimension-check seam: one synthetic named instance at spec 1×2×3 m, then exact-name removal, rename to foreign, 0.20 m Z inflation, and restoration. Expect pass, fail/missing, fail/missing, fail/size, pass respectively; changed object count 0/1/1/1/0 relative to clean; no downstream official stage inference. The fixture is synthetic, not accepted production evidence. Separate native accepted/rejected controls are not assumed; lack of activation means no adoption.

### Pinned inputs

Validator `77a055369867a5b6497cc56036348e549b4692f3` plus research only; record the actual stamped head. Drive root `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/`.

| File | SHA-256 |
|---|---|
| `site-npm-v001/0000_MoskovskySosh1200.zip` | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` |
| `site-npm-v001/assembly.json` | `d457ffa587afb1ac0ff08de77b58195da695e6b62a63fe5114aa65e2f6767a18` |
| `maf-npm-v002/npm/SM_MoskovskySosh1200_MAF_v002.fbx` | `e4e85d63c2f801680fc3156f7a94ee4d93e4991933661d03c7b6bd0393d7e5d3` |
| `C:/x/moskovsky-sosh1200/outputs/maf-npm-v002/placement_r3/maf_placement_v002.json` (machine-local, replay limited) | `dd15b5749708dbe67073fc462888e81bb939eb17919b9a9a657ecdf7f467566e` |
| `jobs/moskovsky-sosh1200/maf/maf_points.json` | `730459d065cb897816bc8d8ddf296f2711157a57caee87c43f1f04b9b1a8492a` |
| `jobs/moskovsky-sosh1200/maf/maf_plan.json` | `3443df80a9ea69452cf186a6fd64a891d39bda60e67a9f429c96fb16649706f5` |
