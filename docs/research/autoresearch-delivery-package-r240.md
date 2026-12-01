# R240 — Moskovsky v001: V004 dimension evidence before GroundEl join (OBSERVE)

**Кратко.** На копии Московского v001 три запуска `agr validate` дали **4/4/4** непройденных стадий. Гипотеза о достаточности имеющихся данных для V004 **опровергнута**: исходный FBX до объединения сохранил имена 810 размещённых мешей, но только 88 из них удалось однозначно связать по DXF handle со строкой с числовыми L/W/H. В проверенной ведомости нет строк 35 и 39 для 676 деталей ограждения. Рекомендация: сохранять связь экземпляров с ведомостью до объединения, а не разрезать финальный GroundEl по близости. Пакет не изменён, проверки не ослаблены, PR нет.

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

## Results — H240 refuted for the pinned input set; no shared change kept

Measured validator head `6580c26c14a69721e2f96a9a3fe7570ee64dc8b8` (contract-only delta on the pinned base; `src/`, `tools/`, `standards/` unchanged). The baseline ran 3/3 fresh native reports in 63.980/64.049/64.211 s. All three stamped the pinned ZIP and measured head. Statuses: V001 fail, V002 pass, V003 fail, V004 fail, V005 pass, V006 `not_run`, V007–V010 N/A for NPM. Median 4, range [4,4]; `passed=false` in 3/3. V004's dimension *finding* was `not_run` in 3/3. There was no candidate arm and therefore **no paired spread or effect estimate**.

| Read-only evidence preflight | Measured result |
|---|---|
| Chain of custody | Assembly receipt pins both the upstream MAF FBX and the actual Ground FBX embedded in the archive; both SHA-256 matched. Published Ground FBX has only Ground, GroundEl, GroundElGlass and Flora mesh names. |
| Producer names before joining | 810/810 placement rows map by unique exact name to upstream FBX models. The 811th mesh is the position-26 glass; no standalone placement row. Exact name inventory is not face membership or a dimension result. |
| Independent schedule operands | 17/23 plan rows have three positive numeric dimensions, not 23 merely because the L/W/H keys exist. 99/810 placement rows have a unique exact DXF handle in the points ledger and a unique upstream mesh name; 88/810 also have full numeric L/W/H in the corresponding plan row. Special placements without a direct join are not classified as wrong. |
| Dispositive gap in pinned inputs | Producer group E has 432 position-35 and 244 position-39 named parts; neither position has a row in the pinned plan. Do not invent their dimensions from model names or treat the separately reported combined 37/38 position as their spec. Full coverage cannot be inferred. |
| Controls at unchanged core seam | Synthetic clean and restored: `pass`; removed and foreign-renamed: `fail` (missing mesh); +0.20 m Z: `fail` (size). One changed mesh per injected variant, zero in the two clean states (`not_exercised` as perturbations). These are not native accepted/rejected packages and do not certify candidate transfer. |

No per-instance native sizing was attempted after refusal; positions/names are evidence eligibility, not measured dimensional compliance. No candidate geometry or package was written; 0 m displacement by identical ZIP/FBX bytes for the baseline copies only. Signed acceptance-sheet pixels and an independent native accepted control were **not measured**. No V001 substitute was tested: `blocked: no source` (same-edition school OKS FBX and placement/zero evidence).

### Recommendation and replay

1. Prefer a pre-join evidence step: producer emits an instance/part ledger with persistent source IDs, full approved spec dimensions in a declared frame, and membership for multi-part assets; bind the ledger to the upstream FBX and to the final archive/member digest. Require missing/foreign/duplicate IDs and unsourced dimensions to remain visible. Test with actual remove/restore on a fully sourced package before adding a shared CLI option. Do not change the one-GroundEl delivery naming contract to run a size check.
2. Obtain the authoritative fence schedule (positions 35 and 39 first), unique source bindings for derived placements, and glass-to-parent binding; then test same-frame native bounds against the unchanged ±0.10 m rule. Keep dimension coverage distinct from the independent V004 topology/smoothing/winding/clearance failures.
3. Acquire the source for V001 before trying another package-composition round; retain the open R235 decisions for V003/V006.

Drive/Blender-limited replay, from repository root. `OUT` and `NEW_OUT` must be fresh paths. Run the baseline on the measured head (use the audit from this branch separately); no need to run it again to read the sealed reports.

```bash
mkdir -p OUT/input
cp 'G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip' OUT/input/
git show 57050861f8cefce250f1e48acb2b6198787dadf6:docs/research/autoresearch-delivery-package-r235/run.py > OUT/r235.py
PYTHONUTF8=1 uv run --offline --locked python OUT/r235.py OUT/input/0000_MoskovskySosh1200.zip OUT/baseline
PYTHONUTF8=1 uv run --offline --locked python -m docs.research.autoresearch-delivery-package-r240.audit \
  'G:/Мой диск/AGR-evidence/240-moskovsky-maf-dimensions/maf_placement_v002.json' NEW_OUT
```

Evidence: `G:/Мой диск/AGR-evidence/240-moskovsky-maf-dimensions/`. `SHA256SUMS.txt`
`3baf41c8b2da5dde203e09fb5f49a43d6fcca304be2b8bfc8cce71f6591a3d19` (verified 6/6), `audit.json`
`d32b529a5ca0d5c525d3473b1283a0bfdd3cbd7ce4ac6e4b712fca6699f0ffd2`, baseline `receipt.json`
`70c61b7186174135628ea309fd9217b9086a182d1ce91ec0cdeea36fb8556a85`.

Full suite: deferred to merge batch (rule 68).
