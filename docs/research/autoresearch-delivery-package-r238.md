# R238 — Moskovsky v001 / V004 residual smoothing (OBSERVE)

## Итог

**R238 — inconclusive по лимиту времени, не внедрять.** В первых двух полных парах проверка сглаживания МАФ перешла `fail → pass` (5 → 0 рёбер), а число непройденных стадий Московского v001 осталось 4 → 4. Третья пара совпала, но последний отчёт записан на 9,3 с позже лимита; для подтверждения не засчитываю. Вершины в варианте не сдвинулись, четыре контрольных рендера дали 0 % изменённых пикселей по заданному порогу. Подписанный лист приёмки этого пакета не измерен. Пакет и валидатор не менялись.

## Contract (before measuring)

- H238: after shared R237 cleanup, flatten only the GroundEl faces incident to remaining soft manifold edges with world-frame Newell dihedral >40° (unchanged validator grid and corner-normal split test). This should clear the five residuals on Moskovsky. No winding, topology, location, UV or material edits relative to that cleanup. Do not repeat R207 winding: it exposed formerly back-facing surfaces beyond the look bound and the intended appearance remains open.
- Metric: count non-pass official stages present in V001–V010 (fail/not_run/review/error); absent NPM-inapplicable IDs reported separately. New `not_run` at any measured check is a loss. Command `uv run --offline --locked agr validate ZIP --scene --profile npm --json`; interleaved median of three and paired min/max. Expected 4→4 because V001/V003/V006 and other V004 findings remain open. Secondary test predeclared: V004 `MAF smoothing` fail→pass 3/3 with no new failures or missing findings. No shared-step recommendation to adopt without primary gain, signed acceptance-sheet difference ≤0.5% and no regression. If the subcheck clears, recommend only a diagnostic/next experiment. No tolerance or validator edits, no source writes or delivered edits, no Sokolniki.
- Four arms: O = exact #1979 archive; P = R237 null export; B = exact R237 cleanup (known-bad five residuals, O also has 721); C = B + the single residual operation. Positive trigger is the native B residual. Negative/null P must match O apart from archive size. No independent accepted control for this specific trigger or injected arm: not measured; B is the existing known-bad native control, not an injection. Candidate must change some face smoothing flags, displacement vs B must be 0 m and base indexed mesh/UV/material fingerprints must match; other meshes are not_exercised. R237 four-camera culled workbench pixel proxy B vs C reported separately, not substituted for the signed sheet (no signed v001 site sheet identified, only Ground v003 texture disposition).
- Fixture pins: archive `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, assembled BLEND `e8b9219579565a0dd1fb9157d0bb743bbc5899bb1deb89afbd54147d6064c816`, only Moskovsky #1979 from the R237 Drive directory. Use R237 harness blobs from `a8e1f790eb7cf3b8ac426b3119d28a304fef663e` and unchanged validator tree of `d12a952b89b5fc9dbdc6af705a0b2492f0ea8e50`. Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r238/run.py NEW_OUT` (Drive and Blender required).
- Budget: one predefined candidate, one confirmation series (3 paired rounds of O/P/B/C); no tuning after readback. Stop at series end or 20 minutes from first build, whichever comes first (if unfinished, inconclusive; replay in a new output directory). Report wall and run status separately. No source replacement for V001; no footprint/V006 scope assumptions.

## Round log

Validator invocations stamped measured head `8b884b153b7b285aefdd219f82f47a2832df0f9e`; `src/`, `tools/`, `standards/` equal to pinned validator tree. Blender 5.1.2. The last process returned a valid report after the stop boundary; the outer launcher did not enforce the build-to-report deadline. Analysis excludes it from confirmation. 11/12 reports were in budget; report wall time sum 1173.6 s; first build log to last report 1209.3 s. Driver exit 0, validator exit 1 in all reports (`passed=false`). No second candidate or repeat in this card.

| Arm | Non-pass by round (round 3 C late) | MAF smoothing by round | Exact ZIP SHA-256 |
| --- | --- | --- | --- |
| O archived | 4 / 4 / 4 | 721 fail throughout | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` |
| P null | 4 / 4 / 4 | 721 fail throughout | `4dbdfd5cbd9309ee7518c22733c5cbc2d5a0275ae691693c1ce44530889def11` |
| B shared cleanup | 4 / 4 / 4 | 5 fail throughout | `0f990d2307258a4c14bf59ecfc4e2a8776567372e048610da0776fbb4f9ea079` |
| C B + residual | 4 / 4 / late 4 | 0 pass / 0 pass / late 0 pass | `50042eb2f1289975e5f31680d2f707352817111a9c598c0456f3e9e5c3db47a0` |

Paired C−B spread in budget [0, 0], two complete pairs. Descriptive all-report median 4 for every arm, not a budget-qualified result. O vs P exact finding parity except archive bytes; C vs B only archive size observation and MAF smoothing changed; no new non-pass status or `not_run`. V001/V003/V004 fail and V006 `not_run`; V002/V005 pass; V007–V010 absent (VPM scope). V001 **blocked: no source** (same-edition school OKS and approved surveyed placement/zero mark missing for this package); V003/V006 decisions remain as in R235, V004 retains topology, reversed normals, clearance, duplicate vertices and unmeasured MAF dimensions.

C changed 10 flags for 5 edges (40.22–40.57°); 37,773 vertices / 47,344 faces in B and C, indexed coordinates, winding, UV and material assignments unchanged (`e951c682…8d33`), so max indexed vertex move B→C 0 m (P→B legacy cleanup max 5.22e-8 m). Ground/Flora/GroundElGlass unchanged by mesh facts, **not_exercised**. Workbench B/C, max channel delta >8/255: 0 % in each of 4 culled views. Signed sheet, injected and independent accepted controls: **not measured**. No delivery or accepted-look claim.

Evidence `G:/Мой диск/AGR-evidence/238-moskovsky-residual-smoothing/`: 29 sealed files, manifest `ed087b8326ef4c52e93f3a6870eefe24bd840da77e7f36911eb438b529641c43`, receipt `7d6f063c3a546e12d769c03ca5cb32480be6043453efd5b479d80c396cd35a8e`. Blender export timestamps mean regenerated ZIP digests can differ. Replay on measured head (R237 Git object and Drive/Blender required, no concurrent tests/guards):

```sh
uv run --offline --locked python docs/research/autoresearch-delivery-package-r238/run.py .venv/r238-isolated
```

Next: (1) isolated same-series replay if smoothing is still a priority; do not add it as a package step yet; (2) instead prioritize #1716 follow-up feasibility: recover source-bound MAF instance membership and dimensions from pre-merge placement evidence, with one mismatched or missing-instance control; (3) resume V001 only with the actual school OKS and binding evidence. Keep R207's winding proposal separate until visible backfaces are adjudicated.

Affected tests: 1093 passed, 30 deselected by the repository defaults. `PYTEST_ADDOPTS='--basetemp=C:/x/r238-aff-7318' uv run --offline --locked pytest -q tests/qa/test_maf_surface.py tests/qa/test_scene.py tests/qa/test_validator.py tests/test_maf_site_set.py tests/test_package_triangulate_2171.py tests/qa/test_fbx_delivery_smoothing.py tests/jobs/test_kpp1_groundel_orient_1416.py tests/test_library_drafts_1980.py tests/test_library_publish_1743.py tests/test_maf_gen_bench_checks.py tests/test_maf_gen_catalogue.py tests/test_maf_npm_light_1410.py tests/test_maf_route_1715.py tests/test_site_scene_checks.py`. Guards: `PYTEST_ADDOPTS='--basetemp=C:/x/r238-guard-7318' bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh`: 582 passed, GREEN. Initial concurrent commands collided at the same pytest basetemp (invalid ZIP, WinError 32/183); the isolated retry passed without any code/test change.

Full suite: deferred to merge batch (rule 68)
