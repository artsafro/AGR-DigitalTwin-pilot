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

**Replay.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r205/run.py C:/x/ar205`
then `... receipt.py C:/x/ar205 docs/research/autoresearch-delivery-package-r205/receipt.json`. Replay limited to
the pinned Drive + `C:/x/staropetrovskiy-maf-claude` snapshot.

## Round log

(filled after the series)
