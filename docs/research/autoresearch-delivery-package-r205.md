# Autoresearch #205 — V006 embedded NPM atlas bytes (OBSERVE)

Card t_ebe6b7bc, standing #205. Focus: delivery package passes the official checks without Artem
(readiness `2026-11-30_0447` blocker 3). Continues the #196–#204 package-check series
(`docs/research/autoresearch-delivery-package*` on the research branches); no Sokolniki input (#2001 open).

## Contract (frozen before measuring)

**Question.** Does the official NPM `--scene` V006 stage flag a known-bad control: embedded atlas PNG over the
3 MiB limit (`standards/DELIVERY_VALIDATOR.yaml` V006: «PNG встроены в FBX; … <=3 МБ, без alpha»; reg p.9 §5.3)?
Code reading: `twinqa.scene` V006 for NPM checks only `embedded textures` (packed) and `texture dimensions`; the
byte/alpha/bit-depth rules (`twinqa.png.npm_texture_findings`) run only for a loose `.png` target, and the ZIP path
records `embedded atlases: not_run`. The readback already carries `packed_bytes`/`packed_sha256`.

**H205.** On the Moskovsky site NPM v001 diagnostic ZIP (`ca5b2128…`; job STATE lists 7 Ground PNG > 3 MiB) the
official V006 stage is **not `fail`** in 3/3 fresh runs (the known-bad control is missed), while the unchanged
production `npm_texture_findings` applied to the embedded PNG bytes yields exactly 7 `atlas file size` fails.
On the accepted controls the same rule fires on 0 images (no collateral). Refuted if official V006 already fails on
an embedded-size finding, or the byte rule fires on an accepted control, or extraction parity fails.

**ONE number.** Scoped failing V001–V007 stage count of the official CLI (median of 3, fresh process each run):
`uv run --offline --locked python tools/qa/validate_package.py <zip> --scene --profile npm --json`.
Variant `official` = as is; variant `official+V006bytes` = same report with V006 = `fail` iff the byte rule
returns any `fail` (OBSERVE overlay computed by the harness, production code untouched). Expected direction on W:
count +1 (a missed blocking failure becomes visible); accepted controls: 0 change.

**Fixtures (pinned by SHA-256, preflight refuses drift).**

| id | role | ZIP | SHA-256 |
|---|---|---|---|
| W | positive trigger witness (known-bad, diagnostic, never delivered) | `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip` | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` |
| A1 | accepted control (AC08 pilot-v010 NPM) | `G:/Мой диск/AGR-evidence/559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip` | `8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3` |
| A2 | accepted control (KPP1 package v004 NPM, #197 fixture) | `G:/Мой диск/AGR-evidence/1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip` | `0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe` |
| A3 | delivered control (Staropetrovskiy final 2026-11-20 NPM, #201 fixture) | `C:/x/staropetrovskiy-maf-claude/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip` | `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f` |

Independent byte reference for W: `…/site-npm-v001/_tex/*.png` (13 files written by the assembler).

**Parity proof.** Extracted embedded PNGs (stdlib chunk walk of the FBX bytes) must equal, per FBX, the multiset
of `packed_sha256` from the production readback `twinqa.scene.readback` (count + hashes), and for W also the
`_tex/` file hashes. Any mismatch = harness invalid, no result.

**Perturbations (constructed, in memory, expected bounds).** P1 PNG of exactly 3 145 728 B → no `atlas file size`
fail; P2 3 145 729 B → 1 fail; P3 accepted-control embedded PNG unchanged → 0 fail; P4 RGBA embedded → `no alpha`
fail. Each must behave as stated or the overlay is invalid.

**Package-fix side (OBSERVE, recommendation only).** For each W image that fails, measure the shared lossless-first
route `adapters/max/agr_tools/tex_core.py fix_one` (defaults: 3 MiB, palette+dither, `max_rmse` 0.03): lossless
bytes, chosen encoding, RMSE, max channel error, changed-pixel fraction. The look-unchanged gate is pixel identity
(lossless) or changed pixels ≤ 0.5 % of the texture; acceptance-sheet re-render and FBX re-embedding are **not
measured** in this round (state so). Max vertex move = 0 m by construction (no geometry touched).

**Budget / stop.** Confirm budget = 3 official runs × 4 fixtures + 3 harness readbacks × 4 fixtures; no new
candidate beyond the overlay and the tex_core measurement. Stop at 150 min wall or when the series is done; an
unfinished series is `inconclusive` with the next command.

**Forbidden.** Editing any fixture or delivered output; weakening or retuning any validator or tolerance; changing
production code in this branch; deselecting tests; opening Sokolniki inputs; touching other cards' files.

**Replay.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r205/run.py C:/x/ar205` (then `--phase fix --run 2` and `--run 3` after renaming the first `fix_r1`; phases skip finished official runs)
then `... receipt.py C:/x/ar205 docs/research/autoresearch-delivery-package-r205/receipt.json`. Replay limited to
the pinned Drive + `C:/x/staropetrovskiy-maf-claude` snapshot.

## Round log

### Итог (по-русски)

Официальная проверка V006 в `validate_package.py --scene` для NPM **не проверяет вес, alpha и битность
встроенных в FBX PNG**: на Московском диагностическом пакете v001 (7 атласов Ground > 3 МиБ) V006 = `not_run`
в 3/3 прогонах, хотя тот же продакшн-код `twinqa.png.npm_texture_findings`, применённый к извлечённым байтам,
даёт ровно 7 отказов «atlas file size». На принятых AC08 v010, KPP1 v004 и Старопетровском v007 правило
срабатывает на 0 картинках из 2 / 11 / 27. **H205 подтверждена.** Число упавших V001–V007 (медиана 3):
Московский 3 → 4 с видимым V006, контрольные 1 / 2 / 3 без изменений. Исправление общим шагом
`tex_core.fix_one` (по умолчанию): 5 из 7 атласов сжимаются точной палитрой без потерь (пиксели идентичны),
2 (`Ground_d_3`, `Ground_d_8`) — только с потерями (дизеринг, RMSE 0.0127 / 0.0064, изменено 99.8 % / 87.1 %
пикселей) — это решение Артёма, не агента. Сдвиг вершин 0 м (геометрия не трогалась). Лист приёмки и перепаковка
FBX **не измерялись**. Изменений в продакшн-коде нет.

### Series (C:/x/ar205, 2026-11-30)

Official CLI, 3 fresh processes per fixture, statuses identical in 3/3 for every fixture:

| id | V001 | V002 | V003 | V004 | V005 | V006 | V007 | official fails | overlay fails | byte-rule fails | wall s (3 runs) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| W Moskovsky v001 | fail | pass | fail | fail | pass | **not_run** | absent | 3 | **4** | 7 / 13 images | 69.0 / 66.9 / 67.9 |
| A1 AC08 v010 | fail | pass | not_run | review | pass | not_run | absent | 1 | 1 | 0 / 2 | 1.7 / 1.7 / 1.8 |
| A2 KPP1 v004 | not_run | pass | fail | fail | pass | not_run | absent | 2 | 2 | 0 / 11 | 91.5 / 91.9 / 92.1 |
| A3 Star v007 | fail | pass | fail | fail | pass | not_run | absent | 3 | 3 | 0 / 27 | 65.4 / 65.1 / 65.4 |

V006 findings on every fixture: `embedded textures` pass, `texture dimensions` pass, `UV atlas padding` not_run;
no byte/alpha/bit-depth finding exists in the scene path. Counts reproduce #196/#197/#201 (A1 1, A2 2, A3 3).

Parity: stdlib extraction = production readback `packed_sha256` multiset in 3/3 readbacks for all 5 FBX
(13, 2, 9, 2, 27 images; A3 has 5 duplicate embeds, 22 unique, matched as a multiset); W extraction = the 13
`_tex/` assembler files (13/13 both ways). Perturbations as frozen: P1 3 145 728 B pass, P2 3 145 729 B
`atlas file size` fail, P4 RGBA `no alpha` fail, P3 accepted controls 0 fails (exercised: 2/11/27 images).

Fix measurement on the 7 W failures, `tex_core.fix_one` defaults (3 MiB, palette+dither, max_rmse 0.03),
3/3 identical output SHA-256:

| image | in B | RGB lossless B | encoding | out B | RMSE | max ch. err | changed px | byte rule on output |
|---|---|---|---|---|---|---|---|---|
| Ground_d_3 | 4 297 753 | 4 168 649 | palette_dithered | 2 064 989 | 0.012709 | 14 | 99.80 % | pass |
| Ground_d_4 | 5 188 568 | 3 580 378 | palette_exact | 2 621 795 | 0 | 0 | 0 | pass |
| Ground_d_5 | 5 141 603 | 3 538 068 | palette_exact | 2 605 572 | 0 | 0 | 0 | pass |
| Ground_d_6 | 5 144 227 | 3 537 854 | palette_exact | 2 605 572 | 0 | 0 | 0 | pass |
| Ground_d_7 | 5 143 432 | 3 538 452 | palette_exact | 2 605 572 | 0 | 0 | 0 | pass |
| Ground_d_8 | 7 159 501 | 4 830 297 | palette_dithered | 1 816 923 | 0.006405 | 9 | 87.06 % | pass |
| Ground_d_9 | 5 465 598 | 3 677 253 | palette_exact | 2 697 134 | 0 | 0 | 0 | pass |

Pillow `optimize` RGB is no better (4.11–7.84 MB). d_5/d_6/d_7 decode to the same pixels (identical palette
output). Output is colour type 3 (indexed); our byte rule accepts it, the external SINTEZ/customer reading of
indexed PNG is **not measured**.

Not measured: acceptance-sheet pixel diff; FBX re-embedding of the fixed PNGs and a fresh package count after
the fix (predicted W overlay 4 → 3 with all 7 fixed, 4 with lossless-only); SINTEZ/xView; Sokolniki (held out).

### Result

- Hypothesis H205: **confirmed** (V006 misses the known-bad control; rule exercised on accepted controls with 0
  collateral; parity and perturbations as frozen).
- Package-fix adoption: **inconclusive** (5/7 lossless, 2/7 need a look decision; no re-embedded package measured).
- No KEEP of production code (OBSERVE). Review readiness is separate.

### Recommendation (for a normal issue + PR, not applied here)

1. Validator gap (no weakening, a stricter check): in the NPM scene path run `npm_texture_findings` on the
   readback's packed image bytes (or the extracted PNGs) so V006 fails on > 3 MiB / alpha / not 8-bit embedded
   atlases. Regression: W must turn V006 `fail` with 7 `atlas file size` findings; A1–A3 must stay without one.
2. Shared package-fix step `agr` (core = `tex_core.fix_one` lossless-first): apply only pixel-identical results
   automatically (palette_exact); a lossy result is a question to Artem with RMSE + changed-pixel share and the
   same-camera sheet. Re-embed into the FBX by re-export from the work scene (not by patching the delivery).
3. Open question for Artem: is indexed (palette) PNG acceptable in NPM for the customer checker?

Receipt: `docs/research/autoresearch-delivery-package-r205/receipt.json`; evidence
`G:/Мой диск/AGR-evidence/205-v006-embedded-bytes/` (34 files) `SHA256SUMS.txt`
`71b40809de9f97489795033b158cb32e8392652f64f66da9fd2eb366c8de7b54`.
