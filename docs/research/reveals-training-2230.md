# Reveals & openings training cycle, phase A: dataset + calibrated metric (#2230)

Refs artsafro/AGR-DigitalTwin-pilot#2230. Trigger: the Sokolniki cold run (#2001, score PR #2226) lost the reveals
and left openings see-through. Phase A = dataset + a metric that separates Artem's accepted outputs from rejected ones.
No trail, core or #2229 file is changed here.

## Metric

`docs/research/reveals-training-2230/reveals_metric.py` (stdlib; input = the `fingerprint` JSON of
`docs/research/cold-oks-sokolniki-2001/cold_oks_score.py`, Blender 4.4 headless). Reference openings come from the
etalon: a vertical face group 0.3..30 m that is reachable from 1.5 m in front and has a facade plane 0.03..0.80 m in
front of it on >= 3 sides (the recess). Per reference opening the same ray probes run on the etalon and on the candidate:

| Part | Probe | Fail classes |
|---|---|---|
| closure at reveal depth | 5 rays (centre + 4 at 25/75 %) from 1 m in front of the etalon facade, along -n; reach = detection recess + 0.30 m | `through` (< 3 hits), `flush` (filled with wall, < 0.01 m: closure where the etalon has an opening), `wrong_depth` (> ±0.02 m from the etalon) |
| reveal on every side | per side 3 rays from 4 cm inside the etalon edge toward it (max 8 cm) at 25/50/75 % of the depth; >= 2 of 3 must hit a face facing the opening | `missing_sides` |
| own material ID | per project: required only when the etalon's reveal label differs from its facade and closure labels | `id_fail` (reveal label = facade / closure label) |
| invented | candidate recesses matching no etalon opening | counted in the denominator |

`score = openings passing all three / (etalon openings + invented)`. `--align auto` translates the candidate by the
bbox-max-corner difference when it exceeds 1 m (frame offset of a centred NPM) and reports it.

Reference drops: a recess whose own closure probe stops at the facade plane (median < 0.01 m: glass parapet or frame
in the facade plane in front of a recessed window, ELV and Vyatskaya) cannot be told from a flush fill. It is not a
reference opening; it is listed in `ref_dropped` with reason `closure_in_facade_plane` and counted in
`parts.ref_dropped`.

RED tests `tests/test_reveals_metric_2230.py` (18): through-hole, missing reveal side, merged reveal ID (and the
per-project case where the etalon itself merges), depth ±1.5 cm pass / +5 cm fail, flush fill, invented recess,
61.9 m frame offset, fail-closed inputs (empty, NaN, inf, no openings), CLI fresh process + output guards, and the
two calibration repairs below.

### Calibration repair (this run)

With the delivered packages added, two etalons failed against themselves: ELV 0,533 (7 `flush`) and Vyatskaya 0,893
(69 `flush`, 10 `wrong_depth`). Both were metric faults, not model faults:
1. `flush` on the etalon itself: a facade-plane element covers >= 3 of 5 closure rays. Now dropped from the reference
   with its reason (RED `test_red_etalon_self_score_with_facade_plane_closure`).
2. `wrong_depth` on the etalon itself: detection cast the closure rays with reach `recess + 0.30 m`, scoring with
   `closure depth + 0.30 m`; on a mixed frame/glass closure the median changed. The opening now stores `recess` and
   scoring uses the same reach (RED `test_red_score_probes_closure_with_detection_reach`).

RED commit `f8754f11` (2 failed / 16 passed), fix `4a3351c8` (18 passed).

## Dataset `C:/x/train-reveals/` (read-only copies)

`SHA256SUMS.txt` (37 entries: 18 FBX copies + 18 fingerprints + `SPLIT.json`), sha256
`f0cf20fc37a08454af7c033ed522fed17e62f6c282cd1823ae944c78fb5cd99a`. Score JSONs: `sc2/` (fixed metric), `sc1/`
(first run, superseded). Positives follow the orchestrator decision 2026-12-03 00:20 (from Artem's recorded
acceptances): G22 k2 stage 2 v002, 63A and 63C stage 2 v001 (Artem 2026-11-20, #1619), and every package Artem
delivered to the customer (windows read as they are in the delivery).

| File | Object | Role | Source |
|---|---|---|---|
| `etalon/63a_s2_v001.fbx` | 63 tower A | positive, stage 2 accepted (#1619) | `AGR-evidence/1855-trainer-v0/bank/63a-stage1/63A_Stage2_v001.fbx` |
| `etalon/63c_s2_v001.fbx` | 63 tower C | positive, accepted [D355]/[D356] | `AGR-evidence/1619-body-training/stage2-63C/v001/` |
| `etalon/g22k2_s2_v002.fbx` | G22 korpus 2 | positive, stage 2 v002 accepted (#1619) | `C:/x/review-k2/k2_stage2_v002.fbx` |
| `etalon/elv_SM_Elevatornaya_1.fbx` | ELV | positive, delivered VPM (`jobs/elv-tc-vpm/PASSPORT.md`, [D377]) | `C:/x/elv-delivered/SM_Elevatornaya_1.zip` |
| `etalon/vyat_0213_05.fbx` | Vyatskaya tow02 | positive, delivered NPM (Artem's hand finish, [D185]) | `…/26_Vyatskoe/…/for_placement/0213_Vyatskaya_Vl_47_49_05.fbx` |
| `etalon/psu275_main_quads_v001.fbx` | PSU275 main | positive, delivered quad master (delivery-v003 accepted 2026-10-07) | `AGR-evidence/1616-mesh-quality/psu275-conversion/` (Artem's `LP_2PSU275_VPM_NPM_quads_v001`) |
| `etalon/ac09_SM_Sakv_1.fbx` | TEC26 AC09 | positive, delivered VPM | `AGR-evidence/tec26-oks/FINAL-2026-10-22/AC09_SAKV/VPM/SM_Sakv_1.zip` |
| `etalon/ac04_SM_Los_1.fbx` | TEC26 AC04 | excluded: no detectable recessed opening | `…/FINAL-2026-10-22/AC04_LOS/VPM/SM_Los_1.zip` |
| `etalon/sok_SM_etalon.fbx` | Sokolniki UVK 1000 | control positive (Artem's etalon 2026-12-02) | `C:/x/review-sok-cold/etalon/SM_etalon.fbx` |
| `negative/sok_cold_2001_builder.fbx` | Sokolniki | control negative (builder NPM #2001) | `C:/x/review-sok-cold/0000_Sok_Cold_2001_01.fbx` |
| `etalon/63b_s2_v001.fbx` | 63 tower B | NOT a positive (63B accepted only at stage 1 v007); reference frame for the 63B rows only | `…/stage2-63B/v001/` |
| `etalon/63a_v005.fbx`, `63b_v007.fbx`, `g22k2_v002r1.fbx` | 63A, 63B, G22 k2 | accepted stage-1 bodies (reveal tunnels, no closure) | `AGR-evidence/1855-trainer-v0/bank/` |
| `negative/63b_v004..v006.fbx`, `g22k2_v001.fbx` | 63B, G22 k2 | rejected stage-1 versions (#1619) | same bank |

Finding (first run): the accepted stage-1 bodies have no closure at all - the windows come in stage 2, so a closure
etalon needs a stage-2 / delivered output.

### DEV / HOLDOUT (frozen in `C:/x/train-reveals/SPLIT.json`)

| Split | Building | Etalon openings (dropped) | Type |
|---|---|---|---|
| DEV | 63A tower (stage 2 v001) | 940 (0) | residential tower |
| DEV | G22 k2 (stage 2 v002) | 891 (0) | mid-rise block |
| DEV | PSU275 main | 80 (0) | industrial low block |
| DEV | TEC26 AC09 | 1 (0) | industrial low block (coarse: 1 opening) |
| HOLDOUT | 63C tower (stage 2 v001) | 836 (0) | residential tower, same project as 63A |
| HOLDOUT | Vyatskaya tow02 | 672 (68) | residential tower |
| HOLDOUT | ELV | 8 (7) | low block, glazed |
| control | Sokolniki (etalon / builder #2001) | 257 (0) | school, brick + cassettes |

7 buildings, not 10: 4 DEV / 3 HOLDOUT per the orchestrator decision (b) ("freeze what you have; with fewer keep
>= 3 in HOLDOUT"). Excluded: AC04 (no recessed opening in the delivery), 63B stage 2 (not accepted), OBR22-K02 (the
accepted NPM v012 `.blend` named in `jobs/OBR22-K02/APPROVED_VERSIONS.json` is not on disk), 4bk-k3 (no accepted
reveal-bearing output), Skolkovo / KPP1 / AC08 / Mashi / Vatutino (held out by the parallel cold-run swarm).

## Калибровка (эталоны против негативов), метрика `4a3351c8`

| Модель | Эталон | Балл | Проёмов | Отброшено | Закрыто на глубине | Насквозь | Заложено | Не та глубина | Откосы 4 стороны | Свой ID (треб.) | Лишние |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 63A этап 2 v001 (принят) | 63A | **1,000** | 940 | 0 | 940 | 0 | 0 | 0 | 940 | 940 (122) | 0 |
| G22 к2 этап 2 v002 (принят) | G22 к2 | **1,000** | 891 | 0 | 891 | 0 | 0 | 0 | 891 | 891 (0) | 0 |
| PSU275 главный (сдан) | PSU275 | **1,000** | 80 | 0 | 80 | 0 | 0 | 0 | 80 | 80 (0) | 0 |
| AC09 (сдан) | AC09 | **1,000** | 1 | 0 | 1 | 0 | 0 | 0 | 1 | 1 (0) | 0 |
| 63C этап 2 v001 (принят) | 63C | **1,000** | 836 | 0 | 836 | 0 | 0 | 0 | 836 | 836 (0) | 0 |
| Вятская tow02 (сдана) | Вятская | **1,000** | 672 | 68 | 672 | 0 | 0 | 0 | 672 | 672 (0) | 0 |
| ЭЛВ (сдан) | ЭЛВ | **1,000** | 8 | 7 | 8 | 0 | 0 | 0 | 8 | 8 (2) | 0 |
| Эталон Сокольники | Сокольники | **0,992** | 257 | 0 | 257 | 0 | 0 | 0 | 257 | 255 (45) | 0 |
| Выход сборщика #2001 | Сокольники | **0,204** | 257 | 0 | 92 | 75 | 3 | 87 | 138 | 212 (45) | 8 |
| G22 к2 тело v002r1 (принято, без окон) | G22 к2 этап 2 | 0,000 | 891 | 0 | 0 | 891 | 0 | 0 | 27 | 891 (0) | 0 |
| G22 к2 v001 (отклонено) | G22 к2 этап 2 | **0,000** | 891 | 0 | 0 | 0 | 891 | 0 | 27 | 891 (0) | 0 |
| 63B тело v007 (принято, без окон) | 63B этап 2 (не принят) | 0,003 | 1282 | 0 | 4 | 1278 | 0 | 0 | 558 | 1282 (13) | 0 |
| 63B v004 / v005 / v006 (отклонены) | 63B этап 2 (не принят) | **0,000** | 1282 | 0 | 4 | 1278 | 0 | 0 | 385 / 385 / 467 | 1269 (13) | 2 |

Условие калибровки выполнено: все 8 эталонов (7 зданий + Сокольники) >= 0,95 против самих себя; выход сборщика
Сокольников 0,204, отклонённые версии 0,000. Ограничения: (1) балл эталона против самого себя проверяет только, что
зонды не ломаются на его геометрии; (2) на 63A/63C/G22 детектор считает и отдельные стёкла внутри рамы, поэтому
«проёмов» больше, чем окон; доли от этого не меняются; (3) тела этапа 1 (принятые и отклонённые) одинаково
«насквозь» - окна приходят на этапе 2; отклонение этапа 1 было по форме, не по откосам; (4) AC09 даёт 1 проём -
грубый балл; (5) отброшенные проёмы (Вятская 68, ЭЛВ 7: стекло или рама в плоскости фасада) не проверяются.

Commands (from `C:/x/train-reveals`): `python <metric> score fp/<ref>.json fp/<cand>.json sc2/<out>.json [--align none]`;
fingerprints: `blender -b --factory-startup --python-exit-code 1 --python cold_oks_score.py -- fingerprint <fbx> fp/<n>.json`.

## Baseline (current trail, fresh context, DEV)

Measured data point: the Sokolniki cold run #2001 is a fresh-context run of the current trail and scores **0,204**
(75 through, 87 wrong depth, 3 flush, 8 invented). The DEV runs (median of 3 where one run takes <= 25 min) are
dispatched as fresh-context board cards, blind to the etalons: 63A `t_758d3c75`, G22 k2 `t_d30599b2`, PSU275
`t_3c31d4d2`, AC09 `t_e4d3a69e`; aggregation into this report: `t_af3e459c` (its PR is based on this branch).
Not measured in this PR.

## Open items

1. Baseline on the 4 DEV buildings: running on the cards above (each run is a full body + insets build).
2. 10 buildings: 7 found (exclusions above). OBR22-K02 needs the v012 `.blend` path; 4bk-k3 needs an accepted output.
3. Pane merge in the detector (limit 2); the "source wall/window offset where the etalon simplifies" fallback for the
   depth reference is not implemented (only the etalon depth is used).

## Trail proposal (for after #2229 merges; not applied)

Closure gate between 3i and 5 = this metric with the stage-1 body as the reveal reference and the assembly as the
candidate: every reveal tunnel of the body ends in a closure at its depth (±2 cm), 4 sides kept, reveals on their own
ID when the project split says so; failures listed per opening.
