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

(filled after the series)
