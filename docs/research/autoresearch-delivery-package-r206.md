# Autoresearch #206 — exact RGB PNG recompression (OBSERVE)

## Frozen contract

H206: a small PNG predictor sweep can reduce the known V006 size findings missed by the official NPM archive path, without palette, resizing, RGB sample changes, or colour metadata changes. Test the seven #205 known-bad embedded Ground atlases on Moskovsky NPM v001 (all other atlases remain in the denominator) and the two accepted AC08 pilot-v010 atlases as clean controls. Run the same sweep on all eligible W and AC08 RGB maps and the two smallest eligible Star RGB streams (ascending compressed size, then archive order). Run the byte rule on the full inventory, including unchanged Star maps; no clean baseline finding may regress. Reuse the CRC-checked `embedded_pngs` extraction from #205, pinned by Git blob revision `1ad9835e556693ba18ce89167b2a6c0a9a703080`, and the unchanged `twinqa.png.npm_texture_findings`. Witness ZIP SHA-256 `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`; AC08 ZIP SHA-256 `8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3`; Star NPM ZIP SHA-256 `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f` (external paths as frozen in #205). No Sokolniki.

Baseline = copied embedded bytes. Candidate = replace only the entire contiguous IDAT run on a valid non-interlaced 8-bit RGB PNG, selecting the smallest zlib level 9 encoding with each of the five PNG row filters or minimum signed-absolute residual cost per row. The original wins ties; unchanged unsupported inputs are `not_exercised`. Preserve all non-IDAT chunk bytes including colour/transfer data, dimensions and exact decoded RGB samples, geometry and UV unchanged. K1 positive witness: known size failures Ground d_3…d_9, baseline exactly seven. K2 clean real controls: AC08 and Star; require at least one changed selected stream and no new failure in each for an exercised clean transfer. K3 constructed perturbation: remove only the original IDAT run and substitute a valid deflate stream encoding one different RGB sample on a 2×2 fixture; must fail parity. A valid byte-different IDAT encoding of the same pixels must pass. This isolates validator size observations from sample parity.

Primary metric desired for adoption: median number of failed V001–V007 (`status == fail`) from `uv run --offline --locked agr validate <ZIP> --scene --profile npm --json`, before vs derived package. Keep only with at least one fewer failed stage, no new failures, max vertex move reported, and same-camera acceptance-sheet changed pixels ≤0.5%. No re-embedding or render is attempted this round; new package counts and sheet parity are **not measured**. #205 official counts are historical only; the official validator does not see the embedded byte failures. Diagnostic endpoint for H206: fewer `atlas file size` failures on W (median of three fresh paired runs with spread and per-image sizes); refuted for this grid if 0 reduction in all 3 repetitions with valid controls; otherwise inconclusive if coverage or parity is missing. Accepted source bytes remain read-only. A pixel-exact PNG is not a measured acceptance sheet.

Budget: one candidate grid, three fresh-process repetitions, no fallback/tuning after runs; cap series at 360 s elapsed including all replays, independent of test/guard time. On budget stop publish partial run status, not a confirmed result. Full manifest preflight: ZIP hashes before/after each run, locked environment, pinned #205 reader revision, exact research runner Git commit and result hashes. Replay from a fresh output directory per invocation using `uv run --offline --locked python docs/research/autoresearch-delivery-package-r206/run.py <new-receipt.json>`; limited to host access to the Drive and Star snapshot paths. Never change validators, tolerances, production sources or delivered outputs. No SINTEZ, Max, xView or held-out inputs.

## Round log — result

На Московском точное RGB-сжатие уменьшило файлы, но не сняло ни одного превышения 3 МиБ: **7 → 7** во всех трёх прогонах. На принятых AC08 и Старопетровском четыре контрольных атласа реально пересжаты, новых отказов нет. **H206 опровергнута для этой сетки фильтров.** Решение о внедрении общего шага остаётся `inconclusive`: новый FBX/ZIP и лист приёмки не собирались. Продакшн и принятые пакеты не изменены.

| Fixture | Streams | Predictor sweep evaluated | Selected bytes changed | `not_exercised` in selected arm | Median byte-rule size failures, before → after | Paired delta range |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| W Moskovsky v001 (diagnostic) | 13 | 12 | 11 | 2 | 7 → 7 | [0, 0] |
| A1 AC08 v010 (accepted) | 2 | 2 | 2 | 0 | 0 → 0 | [0, 0] |
| A3 Star NPM (delivered) | 27 | 2 | 2 | 25 | 0 → 0 | [0, 0] |

W: one ineligible stream and one eligible whose original won. A3: 25 streams not selected for the sweep (their unchanged byte rules were read, not their intervention response). All seven positive Ground witnesses exercised. The synthetic exact-IDAT replacement was accepted by the parity oracle, a one-sample RGB change rejected, and the RGBA no-op explicitly unexercised. The same 13 W streams hash-match the assembler `_tex/` inventory both ways on each replay. Three output inventories, all per-filter sizes, byte-rule findings and candidate hashes were identical across rounds; runtimes only were different. Every filter output preserved non-IDAT bytes and exact RGB samples. Geometry was not transformed (0 m by construction at this input-only seam, not measured on a re-export).

| W atlas | Input B | Selected B | Excess over 3 MiB (B) |
| --- | ---: | ---: | ---: |
| Ground_d_3 | 4,297,753 | 4,168,649 | 1,022,921 |
| Ground_d_4 | 5,188,568 | 3,580,378 | 434,650 |
| Ground_d_5 | 5,141,603 | 3,538,068 | 392,340 |
| Ground_d_6 | 5,144,227 | 3,537,854 | 392,126 |
| Ground_d_7 | 5,143,432 | 3,538,452 | 392,724 |
| Ground_d_8 | 7,159,501 | 4,830,297 | 1,684,569 |
| Ground_d_9 | 5,465,598 | 3,677,253 | 531,525 |

All seven selected sizes match #205's ordinary RGB lossless encoder. This sweep does not establish that every possible lossless RGB encoder will fail, but does rule out these six filter policies as a useful additional repair step on the witness. #205's five exact palette encodings are not equivalent to RGB24 for format purposes. Do not promote palette, downscaling or lossy encoding without settling the format/appearance boundary.

Official V001–V007 stage counts: **not measured on a candidate**; #205's historical official medians for W/A1/A3 were 3/1/3 with V006 `not_run`. The PNG finding overlay here is neither the official count nor a passing package. Acceptance-sheet pixels, SINTEZ, xView and VPM transfer not measured. Sokolniki untouched.

### Recommendation

Do not add a generic filter sweep to `agr` as a V006 repair. First expose the unchanged embedded-byte checks as a report-only preflight on copies (same-package FBX/image identity, excess bytes and suggested action; no writes/rewiring). For RGB24, refuse automatic repair if exact recompression leaves an over-limit map; route to atlas authoring with the named residuals. Require fresh packaged readback and the same-camera sheet before upgrading any candidate to a fix. KPP1/Star Ground and MSK policy are outside this PNG round.

### Reproduction evidence

Measured harness commit `b6ba965bc8d149d3cd9b22dc3cd98735ddef3b77`; CPython 3.14.7, NumPy 2.5.3, Pillow 12.3.0, zlib runtime `1.3.1.zlib-ng`. Run the command in the frozen contract three times with distinct output names `round-1.json` through `round-3.json`; do not overwrite an existing result. W/A1 exact source paths and extraction live in the pinned #205 runner at `docs/research/autoresearch-delivery-package-r205/run.py`. A3 is the pinned `C:/x/staropetrovskiy-maf-claude/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip`. The ZIP hashes bind every embedded input; assembler sidecars are independently checked for a bijection with W's embedded hashes before and after each run. Replay is limited to access to those paths and the Git object. The three raw JSON receipts are attached to the card handoff.

| Run | Wall s | Raw SHA-256 |
| --- | ---: | --- |
| 1 | 50.267 | `0c8c6d9d73b02032447926b765ab9cd7cccba4a7b63a3be31ddc6adb9929e2e1` |
| 2 | 52.093 | `c3bd29aec120795ce3a29bbecd305de92c19b0704b5855fa91b348c7b7b9f147` |
| 3 | 48.504 | `730c4c4594ce669bd514a394c0e8e946af08cf7d9bb94a617de2c0489c144088` |

Median wall time 50.267 s; spread 3.589 s; 3/3 series completed within the 360 s budget. Report SHA varies with wall time, not with measurements. No production change kept; no PR.
