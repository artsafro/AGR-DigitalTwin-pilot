# Autoresearch #209 — official V001–V007 vs stored SINTEZ verdicts on the same real ZIPs (OBSERVE)

## Frozen contract (written before any measurement)

Card t_9a63252c, readiness `2026-11-30_0848` blocker 3 (package passes the official checks without Artem).
Rounds #196–#208 tried package fixes; the card number never moved because the remaining failures are by design
(pilot without Ground/GeoJSON, D235) or need a user decision (conflict #44). Before another fix round the card asks
to "first prove each check flags a known-bad control". Real known-bad controls with an independent oracle exist:
SINTEZ 1.6.1 (customer checker) verdicts stored next to the exact ZIPs they checked. No SINTEZ, Max or Blender
DCC session is started for the oracle; only the stored files are read. Sokolniki (#2001 open) is not opened.

**H209.** On every fixture below, each V001–V007 stage that SINTEZ fails (≥ 1 mapped requirement `failed`) is also
`fail` in the official `validate_package.py --scene` (0 misses). Secondary: list the stages our validator fails
where SINTEZ fails no mapped requirement (`ours_only`), the card number per fixture (median of 3) and the
rejected→accepted direction (earlier version must not score better than the later one on either checker).

**Metric.** Per (fixture, stage) cell: `agree_fail` (SINTEZ fail, ours fail), `miss` (SINTEZ fail, ours not `fail`;
split by our status), `ours_only` (ours fail, SINTEZ no mapped failure), `agree_ok` (neither), `not_measured`
(no mapped SINTEZ requirement auto-checked / all `undefined`). The ONE number = misses over all cells; every
cell is reported. Card number = failed V001–V007 count, median of 3 fresh processes per fixture.

Command per run (code at the branch head; it is unchanged from `origin/main` 1adcb647):
`uv run --offline --locked python tools/qa/validate_package.py <copy>.zip --scene --profile npm|vpm --json`.
Runner: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r209/run.py NEW_DIR`
(full-manifest SHA-256 preflight of 14 ZIPs + 7 oracle files; each ZIP copied alone into `NEW_DIR/in/<id>/`).

**Fixtures** (Drive `G:/Мой диск/AGR-evidence/`, SHA-256 in `run.py:FIXTURES`): KPP1 #1278 `sintez-v001..v004`
NPM `0000_Kpp_1.zip` + VPM `SM_Kpp_1.zip` with raw `agr_check.json` (per-requirement `verified/failed/undefined`);
TEC26 AC08 `pilot-v007/v009/v010` NPM `0000_Nku_1.zip` + VPM `SM_Nku_1.zip` with `sintez-summary.json`
(failures only: unlisted mapped requirements are `not_failed`, verified vs undefined unknown). v010 = accepted
pilot (AC08); KPP1 #1278 v001–v004 are pre-acceptance iterations (accepted KPP1 is #1609 v004, no stored SINTEZ).
Binding = co-location in one directory (SINTEZ output carries no ZIP hash). Frozen binding checks, reported as
results, not repaired: identical ZIP bytes must give an identical oracle side (v002/v003 NPM share bytes `c5e0a867`);
different ZIP bytes with a byte-identical oracle file (v003/v004 `agr_check.json` `16d849ab`) are `binding_suspect`.

**Mapping** (frozen, `run.py:MAP`; hp = VPM, lp = NPM; all other auto requirements are outside V001–V007 —
naming, GeoJSON fields, UV, TD, glass, pivots, UCX, lights, placement — and are listed, not scored):
V001 archive: lp 2.1.1, 2.1.2, 2.1.6; hp 2.1.1, 2.1.2, 2.2.1 (GeoJSON presence/syntax), 2.5.1.1.
V002 format/units: 1.1.1, 1.2.1. V003 triangulation/polycount: lp 2.3.11, 2.3.6; hp 2.3.17, 2.3.9.
V004 transforms/duplicates: lp 2.3.7, 2.3.14; hp 2.3.11, 2.3.18. V005 Flora maps: lp 2.5.13.
V006 NPM textures: lp 2.5.1–2.5.12 set, 4.1.2. V007 VPM textures: hp 2.5.1.2–2.5.1.9, 2.5.3.x, 4.1.2.
Known limitation: SINTEZ 2.1.1 includes the УКЭП signature, which no package step can provide.

**Expected direction / bounds.** H209 predicts misses = 0. A miss is a check that does not flag a known-bad control
→ candidate stricter check (never weaker). `ours_only` cells are stricter-than-customer rules; they are not
evidence that our check is wrong (SINTEZ is not the regulation) — they rank fix steps by customer impact.
Determinism: stage statuses identical in 3/3 runs per fixture, else that fixture is `unstable`.

**Budget / stop.** One series, 3 runs × 14 fixtures, cap 45 min wall; no candidate, no tuning, no rerun after
reading results except an infrastructure crash (recorded). Over budget → `inconclusive` with the remaining command.
Forbidden: editing validators, tolerances, mapping after measuring, packages or oracle files; deselecting tests;
touching other cards' files (#1507/#2124/#2135, #2001, #432 parity harness).

## Addendum frozen after the main series, before running T and P (commit before their first run)

Main series result (raw in the round log): 5 misses = 4 × KPP1 VPM V001 (SINTEZ 2.1.1 УКЭП `.sig` file +
2.2.1 `fno_code` pattern) + 1 × KPP1 v002 VPM V007 (SINTEZ 2.5.3.1 «одноцветная текстура 2048x2048»). Two follow-ups:

**T — transfer of the same mapping to a second family.** Staropetrovskiy VPM `site5/sintez_vpm/pkg_customer`,
`pkg_v001..v007` (v007 = delivered `32e415f8`, the #201 fixture) with raw SINTEZ `result_*.json` whose `folder`
names the package directory. Archive-only official run (no `--scene`; V003/V004/V005 `not_measured`), 3 runs each,
`run_transfer.py`, pins in `PINS`. Prediction: no V007 miss, V001 misses only from 2.1.1 (D163 signature).
Budget 40 min; over budget → inconclusive.

**P — report-only candidate for the V007 miss** (`predicate.py`, not wired into any validator): a VPM PNG that is
exactly one colour and not 256×256 would be flagged. Positive witness: KPP1 #1278 v001/v002 VPM (expected: fires on
the four Diffuse 1004–1007, plus any one-colour ERM/Normal). Must not fire: KPP1 v003/v004 (256 px placeholders).
Accepted controls (collateral): KPP1 #1609 v004 VPM `d84d1df0`, ELV delivered `23aac6a5`, AC08 v010 VPM `2fe98379`,
Star VPM v007 `32e415f8`; all T packages. If P fires on an accepted control, the rule is a user decision
(one-colour full-size maps accepted by Artem), not a stricter check to adopt. 3 runs, identical output required.

## Round log — result

**Кратко (RU).** Впервые сверили наши официальные проверки V001–V007 с **сохранёнными** вердиктами SINTEZ 1.6.1
на тех же реальных ZIP (KPP1 #1278 v001–v004 NPM+VPM, AC08 пилот v007/v009/v010; перенос — Старопетровский VPM
customer + v001–v007). SINTEZ, Max и пакеты не трогали. **H209 опровергнута:** 5 промахов вместо 0. Разбор:
4 промаха KPP1 VPM V001 — это SINTEZ 2.1.1 (нет файла подписи `.sig`; по [D163] это ответственность заявителя,
только info) и 2.2.1 (формат `fno_code`), который наша V011 ловит («FNO_code empty») — реального пробела V001 нет.
**1 настоящий пробел V007:** в KPP1 v002 (и v001 — те же байты PNG) четыре одноцветные Diffuse 2048×2048
(UDIM 1004–1007) — SINTEZ 2.5.3.1 «одноцветная текстура», наша V007 `pass`; в v003 команда заменила их заглушками
256 px. Ложных срабатываний наших архивных стадий (`ours_only`) — 0. Перенос на Старопетровский: 8/8 промахов только
2.1.1 (подпись), 0 промахов V007 — предсказание подтвердилось. Кандидат P (только отчёт, не подключён): «PNG VPM
одного цвета и не 256×256» — срабатывает 4/4 на KPP1 v001/v002, 0 на v003/v004 и 0 на 13 других VPM, включая все
принятые (KPP1 #1609 v004, ELV, AC08 v010, Старопетровский v007); 3/3 одинаково, совпадает с SINTEZ везде, где
SINTEZ дал вердикт. Число карточки (провалено V001–V007, медиана 3) на этих архивах не меняется: KPP1 NPM 1, VPM 0,
AC08 NPM 1, VPM 2. С P ранняя KPP1 v002 получила бы 1 > 0 у v003 — отвергнутая версия станет хуже принятой.
Рекомендация ниже; без PR в продуктовый код.

### Main series (14 fixtures × 3 fresh official `--scene` runs, 249.9 s, all 14 stable 3/3)

Cells (fixture × V001–V007 = 98): agree_fail 13, **miss 5**, ours_only 0, agree_ok 59, not_measured 21.

| Fixture | failed V001–V007 (3 runs) | non-ok cells (our status / SINTEZ failed mapped reqs) |
| --- | --- | --- |
| KPP1 #1278 v001–v004 NPM | 1,1,1 each | V001 agree_fail (2.1.1, 2.1.2, 2.1.6) |
| KPP1 #1278 v001, v003, v004 VPM | 0,0,0 each | V001 miss (`not_run` / 2.1.1, 2.2.1) |
| KPP1 #1278 v002 VPM | 0,0,0 | V001 miss (as above); **V007 miss (`pass` / 2.5.3.1)** |
| AC08 v007/v009/v010 NPM | 1,1,1 each | V001 agree_fail (2.1.1, 2.1.2, 2.1.6) |
| AC08 v007/v009/v010 VPM | 2,2,2 each | V001 agree_fail (2.1.1, 2.2.1); V003 agree_fail (2.3.17) |

SINTEZ failures outside V001–V007 (listed, not scored): NPM 2.10.3.1 archive code (all), 4.1.4 height (AC08),
KPP1 v001 2.10.3.5 / 2.4.3; VPM 2.2.6 GeoJSON fields (KPP1), 2.10.4.1 GeoJSON name (AC08).

Miss decomposition (post-hoc, read from SINTEZ `errors`/`recommendations`): 2.1.1 = «файл подписи не найден …
SM_Kpp_1.sig» (D163: info only, no package step can sign); 2.2.1 = «fno_code: код не соответствует шаблонам» on a
present GeoJSON with empty FNO fields — our V011 fails `FNO_code empty` and has a `FNO_code format` rule
(`src/twinqa/geojson.py:155`), so the mapping 2.2.1 → V001 over-assigns. V007 miss: PNG decode confirms
Diffuse 1004–1007 are exactly one colour at 2048 px in v001/v002 (identical PNG set), 256 px in v003/v004.

Binding (frozen checks): v002/v003 NPM share bytes and the oracle side is identical (consistent);
v003/v004 `agr_check.json` is byte-identical for different ZIP bytes → `binding_suspect` (v004 oracle may be a
copy). SINTEZ itself returned 2.5.3.x `undefined` on v001 but `failed` on v002 for identical PNG bytes, so v001 is
not an oracle-confirmed witness; v002 is.

### T — Staropetrovskiy VPM transfer (8 packages × 3 archive-only runs, ~6 s each, all stable)

56 cells: miss 8, agree_ok 16, not_measured 32 (scene stages). All 8 misses = V001 `not_run` vs SINTEZ 2.1.1 only;
V007 `review` vs SINTEZ 2.5.x verified → agree_ok. Prediction confirmed. Not measured here: V003/V004 — #201
measured Star VPM v007 `--scene` V003 `fail` and V004 `fail`, while this oracle has 2.3.17 / 2.3.11 / 2.3.18
`verified` on v007: those are stricter-than-SINTEZ (`ours_only`) cells, cited from #201, not re-measured.

### P — report-only candidate (`predicate.py`, 3/3 byte-identical outputs)

| Package | PNG | would flag |
| --- | --- | --- |
| KPP1 #1278 v001 / v002 VPM | 21 / 21 | Diffuse 1004–1007 (4) / same 4 |
| KPP1 #1278 v003 / v004 VPM | 21 / 21 | 0 / 0 |
| AC08 v007 / v009 / v010 VPM | 12 / 15 / 15 | 0 |
| KPP1 #1609 v004 VPM (accepted, `d84d1df0`) | 24 | 0 |
| ELV delivered (`23aac6a5`) | 96 | 0 |
| Star VPM customer, v001–v007 (v007 delivered `32e415f8`) | 93–147 | 0 (SINTEZ 2.5.3.1 `verified` on all 8) |

No accepted control fires, so the collateral test is **not exercised** (no accepted package carries a one-colour
full-size map); the rule's effect on an accepted delivery with such a map is unknown.

### Recommendation (OBSERVE)

1. Issue + PR (stricter, not weaker): V007 fails a VPM PNG that is exactly one colour and not the 256 px
   placeholder, citing SINTEZ 2.5.3.1 and `standards/VPM_STANDARD.yaml` `flat_placeholder`; regression = KPP1 #1278
   v002 VPM (fail) vs v003 (pass). Before adopting, confirm the regulation text requires the placeholder (not only
   allows it) — otherwise it is a SINTEZ-parity `review`. Also correct `docs/domain/validation.md` inventory row
   `hp_png` («same» is contradicted for 2.5.3.1 on real bytes).
2. Shared package-fix step that follows from it: replace one-colour full-size VPM maps by the 256 px placeholder
   (what KPP1 did by hand v002→v003), pixel-gated on the same-camera sheet (a uniform map renders identically).
3. The remaining official failures on delivered packages are not archive defects SINTEZ sees: V001 is composition
   by design (pilot without Ground/GeoJSON, D235/D163), V003/V004 on Star are stricter than SINTEZ (#201). Next
   round: score V003/V004 `ours_only` with `--scene` on the Star family (8 oracles, ~11 min/run) before any further
   geometry fix — a fix that SINTEZ does not require should not be ranked first.

Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r209/run.py NEW_DIR`. The
follow-up scripts (`analyze.py`, `run_transfer.py`, `predicate.py`, `receipt.py`; hashes in `receipt.json` and the
Drive `SHA256SUMS.txt`) live in `G:/Мой диск/AGR-evidence/209-sintez-calibration/scripts/` because the #1614
docs-visibility budget (`tests/test_search_noise_1614.py`) allows only three new files here; copy them into
`docs/research/autoresearch-delivery-package-r209/` (they resolve the repo root from that location) and run `analyze.py NEW_DIR/raw.json OUT.json`, `run_transfer.py NEW_DIR2`,
`predicate.py OUT.json <zips>`, `receipt.py MAIN TRANSFER PREDICATE OUT.json` from the repo root. Inputs: Drive
`AGR-evidence` (pinned in `run.py`) + local `C:/x/staropetrovskiy-maf-claude/site5/sintez_vpm` (pinned in
`run_transfer.py`; replay limited to this host). Evidence: `G:/Мой диск/AGR-evidence/209-sintez-calibration/`
`SHA256SUMS.txt` `f17c4805bcc6409401f412218bb2e762aab6ddf5c11bb4518b3e773a1fd960b3` (85 files). Receipt:
`docs/research/autoresearch-delivery-package-r209/receipt.json`. Validator code: `1adcb647` (unchanged).
