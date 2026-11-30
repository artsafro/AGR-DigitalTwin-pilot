# Autoresearch #211 — V007 one-colour full-size map: per-PNG oracle agreement, tolerance margin, collateral breadth (OBSERVE)

## Frozen contract (written and committed before any measurement)

Card t_217e9235, readiness `2026-11-30_1650` blocker 3 (package passes the official checks without Artem).
Continues #209 (branch `research/autoresearch-standing-209@98aec631`, candidate P) and #210 next (1): «stricter V007
calibration for full-size one-colour PNG, real v002/v003 plus full-size near-flat negative». #209 measured P **per
package** on 17 VPM ZIPs and found no accepted control on which it fires (collateral `not_exercised`). Open before a
stricter V007 can be proposed: (a) does P agree with SINTEZ **per PNG**, (b) is SINTEZ's «одноцветная» exact or
tolerant (a near-flat full-size map SINTEZ verified bounds the tolerance), (c) does P fire on any other delivered
VPM ZIP on the evidence drive. Not taken: V003/V004 Star `ours_only` scene series (~11 min/run, budget), Ground
production work (#1507/#2124/#2135), V006 wiring (#205). Sokolniki (#2001 open) is not opened. No SINTEZ/Max run;
stored SINTEZ outputs are read only. Production `src/twinqa/png.py` and `tools/qa/validate_package.py` are not edited:
P lives only in the harness and is injected into the official CLI process by an OBSERVE wrapper.

**Candidate P (frozen, identical to #209 `predicate.py`).** A VPM PNG in the ZIP is flagged when PIL
`Image.getcolors(1)` is not `None` (exactly one colour over all channels of its mode) and its size is not 256×256.
Finding for the wrapper: V007 `fail` «flat placeholder size», reg p.22 / p.31 §3.1 (requirements 2.5.3.1 + 2.5.3.4).

**H211a (primary number = per-PNG disagreements).** On every PNG of the 15 VPM packages with a stored SINTEZ verdict
(KPP1 #1278 sintez-v001..v004, AC08 pilot v007/v009/v010, Staropetrovskiy `pkg_customer`, `pkg_v001..v007`), P equals
the SINTEZ 2.5.3.1 «одноцветная текстура» per-PNG set: FN = 0 and FP = 0. SINTEZ per-PNG set = file names in the
2.5.3.1 `errors` text (raw `agr_check.json` / `result_*.json`); for AC08 `sintez-summary.json` (failures only) an
unlisted 2.5.3.1 = no PNG flagged.

**H211b (tolerance margin, reported, no threshold tuned).** Per PNG: size, mode, distinct colours (capped at 65),
max per-channel range (max − min over all pixels and channels). Report the 10 non-P full-size PNGs with the smallest
(distinct, range) among packages where SINTEZ verified 2.5.3.1. A verified PNG with range r refutes any SINTEZ
tolerance ≥ r; if the smallest verified range is large, tolerance is **not measured** below it.

**H211c (collateral breadth).** Every `SM_*.zip` ≥ 50 kB under `G:/Мой диск/AGR-evidence/` (Sokolniki excluded by
path), deduplicated by SHA-256, plus the Staropetrovskiy local set: count PNGs where P fires. Labels: `accepted` only
for KPP1 #1609 v004 (`d84d1df0`), ELV delivered (`23aac6a5`), AC08 v010 (`2fe98379`), Star v007 (`32e415f8`);
`witness` = KPP1 #1278 v001/v002; every other ZIP `unlabelled`. A fire on an `accepted` ZIP = collateral (user
decision, not a stricter check); a fire on an `unlabelled` ZIP = open question with the path, not a result.

**H211d (card number, wrapper).** `tools/qa/validate_package.py <copy> --profile vpm --json` (archive-only: V003–V005
are `not_run` in this scope — stated, not hidden) with and without P injected, 3 fresh processes each, on: KPP1 v002
(witness), KPP1 v003 (fixed), AC08 v010, KPP1 #1609 v004, ELV. Count = failed stages among V001–V007, median of 3.
Expected: v002 0→1 (V007), all others unchanged; any other change refutes the wrapper scope.

**Perturbations** (from the real KPP1 v002 `T_Kpp_1_Diffuse_1.1004.png`, written by the harness, P per PNG,
expected in brackets): s1 original 2048 one-colour [fire]; s2 s1 with one pixel R+1 [no fire — exact rule; marks the
FN risk if SINTEZ is tolerant]; s3 256 one-colour [no fire]; s4 512 one-colour [fire]; s5 RGBA one-colour 2048 [fire];
s6 256 with one pixel R+1 [P no fire; existing V007 «flat placeholder» fail unchanged].

**Determinism.** Every measurement 3×; outputs must be identical (else `unstable`). Pins: per-ZIP SHA-256 preflight
written by stage 0 (hashing only; no PNG decoded) before stage 1; oracle files hashed in the receipt.

**Budget / stop.** One series, 60 min wall for stages 1–3; no tuning, no rerun after reading results except an
infrastructure crash (recorded). Over budget → `inconclusive` for the unfinished stage with the exact command.

**Forbidden.** Editing validators/tolerances/standards, delivered packages or oracle files; deselecting tests;
opening Sokolniki; touching #1507/#2124/#2135/#2001/#432 files.

**Addendum (before measuring, after listing the drive).** The drive listing (`find`, 72 paths; a first listing
returned only 24 while Drive was indexing) shows `tec26-oks/FINAL-2026-10-22/*/VPM/*.zip` (TEC26 finals). They are
labelled `delivered-by-path` (folder name only, no acceptance receipt): a P fire there is reported as probable
collateral, still an open question for the user, not a result. AC08 `sintez-summary.json` lists failures as
`failed.hp[].req`; the per-PNG set is taken from its text.

**Replay.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r211/run.py OUT_DIR`
(stages `pins`, `scan`, `oracle`, `perturb`, `card`; `receipt.json` beside it). Inputs: Drive `AGR-evidence` +
`C:/x/staropetrovskiy-maf-claude/site5/sintez_vpm` (replay limited to this host for the Star set).

## Round log — result

**Кратко (RU).** Проверили кандидата P («PNG VPM ровно одного цвета и не 256×256 → V007 fail», как SINTEZ 2.5.3.1)
**попиксельно-по-файлам** против сохранённых вердиктов SINTEZ на 15 пакетах (KPP1 #1278 v001–v004, AC08 v007/v009/v010,
Старопетровский customer + v001–v007; 1 239 PNG). Расхождений с **определёнными** вердиктами SINTEZ — 0 (TP 4: четыре
Diffuse 1004–1007 в v002; FN 0). Формально FP 4 — те же байты PNG в v001, где SINTEZ по 2.5.3.1 вернул `undefined`
(не проверял), это не измерено, а не ложное срабатывание. Допуск SINTEZ «одноцветности» снизу **не измерен**: самая
«плоская» полноразмерная карта, которую SINTEZ пропустил, — 2 цвета с размахом 69 уровней (KPP1 v003 Diffuse 1001),
почти-плоских карт с размахом 1–68 в корпусе нет. Побочный эффект: 56 уникальных VPM ZIP на Drive (кроме Сокольников)
+ локальный Старопетровский — P срабатывает на 10, **все** — ранняя линия KPP1 до замены на заглушки (r1, corner-pairs,
msk77, mutation-корпус, shared-packaging v001, #1278 v001/v002); 0 на принятых (KPP1 #1609 v004, ELV, AC08 v010,
Старопетровский v007) и 0 на финалах TEC26 `FINAL-2026-10-22`. Число карточки (провалено V001–V007, архивный режим,
медиана 3): KPP1 v002 0→1 (только V007), остальные 4 пакета без изменений, все 3/3 стабильны. Возмущения 6/6 как
заморожено. **H211a подтверждена** на определённых вердиктах (0 расхождений), **H211b не измерена**, **H211c**:
коллатерали на принятых нет, но и правило на принятом пакете не срабатывает (`not_exercised`), **H211d подтверждена**.
Рекомендация — issue + PR «V007 fail для одноцветной карты не 256» (строже, не слабее); продуктовый код здесь не менялся.

Measured at `a5e27506` harness (+ the `profile("vpm")` fix in the same commit chain before `perturb` ran);
`run.py` SHA-256 in `receipt.json`. Wall: pins 42.1 s, scan 3 × ≈ 88 s (264.9 s, byte-identical `4da2fda7…`), oracle
0.1 s, perturb 0.9 s, card 62.1 s — inside the 60 min budget, no rerun.

### H211a — per PNG vs SINTEZ 2.5.3.1 (15 packages, 1 239 PNG)

| Package | SINTEZ 2.5.3.1 | SINTEZ flagged | P | FN / FP |
| --- | --- | --- | --- | --- |
| KPP1 #1278 v001 | `undefined` | — | Diffuse 1004–1007 | 0 / 4 (oracle undefined → not measured) |
| KPP1 #1278 v002 | `failed` | Diffuse 1004–1007 | same 4 | 0 / 0 |
| KPP1 #1278 v003, v004 | `verified` | 0 | 0 | 0 / 0 |
| AC08 v007, v009, v010 | not failed (summary) | 0 | 0 | 0 / 0 |
| Star customer, v001–v007 | `verified` | 0 | 0 | 0 / 0 |

Strict count TP 4, FN 0, FP 4, TN 1 231; on defined verdicts FP 0. v001 and v002 PNG bytes are identical (#209), so the
v001 «FP» is SINTEZ not evaluating, not a disagreement.

### H211b — tolerance margin (not measured below range 69)

Smallest non-P full-size PNGs in packages where SINTEZ verified / did not fail 2.5.3.1 (of 1 125):
KPP1 v003/v004 Diffuse 1001 (2048, 2 colours, range 69), 1003 (2, 81), 1002 (2, 94); AC08 v007/v009/v010 ERM
1001/1002 (4096, 2 colours, range 102). A SINTEZ tolerance ≥ 69 levels is refuted; between 0 and 68 nothing in the
corpus decides, so P stays exact (`getcolors(1)`), which is the regulation's literal «единственный цвет» (2.5.3.4).

### H211c — collateral breadth (56 unique ZIPs)

P fires on 10 ZIPs, all KPP1 pre-v003 lineage with the same four Diffuse 1004–1007: `1230-kpp1-r1` (+`r1-v002`),
`1246-kpp1-corner-pairs`, `1255-kpp1-msk77/site-v003`, `site-v004` (= #1278 v001 bytes), `1261-checker-mutation`
corpus (missing/oversized texture variants), `1278-kpp1-package/package-v002` (= witness), `site-r1-v003`,
`1361-shared-packaging/kpp1-v001`. Accepted (4) and `delivered-by-path` TEC26 finals: 0. Collateral on an accepted
package: none found, `not_exercised` (no accepted package carries such a map).

### H211d — card number with P injected (archive-only, V003–V005 `not_run`)

| Package | base (3 runs) | with P | changed stages |
| --- | --- | --- | --- |
| KPP1 #1278 v002 (witness) | 0,0,0 | 1,1,1 | V007 pass → fail «flat placeholder size» |
| KPP1 #1278 v003 | 0,0,0 | 0,0,0 | none |
| AC08 v010 | 1,1,1 | 1,1,1 | none (V001 fail, V007 review) |
| KPP1 #1609 v004 | 1,1,1 | 1,1,1 | none |
| ELV delivered | 0,0,0 | 0,0,0 | none (V007 review) |

### Perturbations (3/3 identical)

s1 2048 flat → P fires (existing V007: no finding); s2 one pixel R+1 → no fire (exact rule); s3 256 flat → no fire;
s4 512 flat → fires (existing: «map size» fail); s5 RGBA 2048 flat → fires (existing: none); s6 256 one pixel → no
fire (existing «flat placeholder» fail unchanged). All as frozen.

### Recommendation (OBSERVE)

1. Issue + PR: in `src/twinqa/png.py:vpm_texture_findings` fail a one-colour PNG whose side is not 256
   («flat placeholder size», reg p.22 / p.31 §3.1, requirements 2.5.3.1 + 2.5.3.4); regression KPP1 #1278 v002
   fail / v003 pass; correct the `hp_png` row of `docs/domain/validation.md` (not «same» for 2.5.3.1).
2. Shared package-fix step after (1): one-colour full-size map → 256 placeholder of the same colour (what KPP1 did by
   hand v002 → v003); FBX unchanged (0 m vertex move), sheet pixel gate still to bind (#210: V009 must be re-checked
   because the Diffuse side feeds texel density).
3. NPM analogue not measured: the stored SINTEZ lp side has only 2.5.7 «Заглушки m и r» (M/R placeholders), no
   one-colour full-size rule; V006 scene path does not read embedded bytes (#205), so NPM stays out of this round.

Receipt `docs/research/autoresearch-delivery-package-r211/receipt.json`; evidence
`G:/Мой диск/AGR-evidence/211-v007-one-colour/` (16 files, `SHA256SUMS.txt`
`4a3ffb5fe025bdca14ec4800c0c509ff813bd87d0ab84e2a413f36097bf560d7`). Replay:
`uv run --offline --locked python docs/research/autoresearch-delivery-package-r211/run.py NEW_OUT all` after copying
`drive_vpm_zips.txt` from the evidence folder into `NEW_OUT` (pins rebuilt from it; compare with `pins.json`).
Limited to this host for the Star set (`C:/x/staropetrovskiy-maf-claude`).
