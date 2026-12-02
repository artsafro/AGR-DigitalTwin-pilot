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
| closure at reveal depth | 5 rays (centre + 4 at 25/75 %) from 1 m in front of the etalon facade, along -n | `through` (< 3 hits within depth + 0.30 m), `flush` (filled with wall, < 0.01 m: closure where the etalon has an opening), `wrong_depth` (> ±0.02 m from the etalon) |
| reveal on every side | per side 3 rays from 4 cm inside the etalon edge toward it (max 8 cm) at 25/50/75 % of the depth; >= 2 of 3 must hit a face facing the opening | `missing_sides` |
| own material ID | per project: required only when the etalon's reveal label differs from its facade and closure labels | `id_fail` (reveal label = facade / closure label) |
| invented | candidate recesses matching no etalon opening | counted in the denominator |

`score = openings passing all three / (etalon openings + invented)`. `--align auto` translates the candidate by the
bbox-max-corner difference when it exceeds 1 m (frame offset of a centred NPM) and reports it.

RED tests `tests/test_reveals_metric_2230.py` (16): through-hole, missing reveal side, merged reveal ID (and the
per-project case where the etalon itself merges), depth ±1.5 cm pass / +5 cm fail, flush fill, invented recess,
61.9 m frame offset, fail-closed inputs (empty, NaN, inf, no openings), CLI fresh process + output guards.

## Dataset `C:/x/train-reveals/` (read-only copies)

`SHA256SUMS.txt` (24 entries: 12 FBX copies + 12 fingerprints) sha256 `13544d5d7752acaabfc3119744b66bebdcea8226e37fd813fd35287116396e1a`.
Excluded by the orchestrator (parallel cold-run swarm): Skolkovo, KPP1, AC08, Mashi, Vatutino.

| File | Object | Role | Source |
|---|---|---|---|
| `etalon/sok_SM_etalon.fbx` | Sokolniki UVK 1000 | positive (Artem's etalon 2026-12-02) | `C:/x/review-sok-cold/etalon/SM_etalon.fbx` `aeea72ae…` |
| `negative/sok_cold_2001_builder.fbx` | Sokolniki | negative (builder NPM #2001) | `C:/x/review-sok-cold/0000_Sok_Cold_2001_01.fbx` `23997300…` |
| `etalon/63c_s2_v001.fbx` | 63 tower C | positive, accepted [D355]/[D356] | `AGR-evidence/1619-body-training/stage2-63C/v001/` |
| `etalon/63a_s2_v001.fbx` | 63 tower A | positive candidate: stage 2 on the accepted body v005, **review draft** | `…/stage2-63A/` |
| `etalon/63b_s2_v001.fbx` | 63 tower B | positive candidate: stage 2 on the accepted body v007, **review draft** | `…/stage2-63B/v001/` |
| `etalon/63a_v005.fbx`, `63b_v007.fbx`, `g22k2_v002r1.fbx` | 63A, 63B, G22 k2 | accepted stage-1 bodies (reveal tunnels, no closure) | `AGR-evidence/1855-trainer-v0/bank/` |
| `negative/63b_v004..v006.fbx`, `g22k2_v001.fbx` | 63B, G22 k2 | rejected stage-1 versions (#1619) | same bank |

Finding: the accepted **stage-1 bodies have no closure at all** (0 openings detected in 63A v005 and G22 k2 v002r1;
openings are reveal tunnels open at the back - the windows come in stage 2). A closure etalon therefore needs a
stage-2 / NPM output. Of Artem's outputs only the Sokolniki etalon and 63C stage 2 are accepted reveal-bearing models
found so far; 63A/63B stage 2 are review drafts on accepted bodies.

## Калибровка (эталоны против негативов)

| Модель | Эталон | Балл | Проёмов | Закрыто на глубине | Насквозь | Заложено | Не та глубина | Откосы 4 стороны | Свой ID | Лишние |
|---|---|---|---|---|---|---|---|---|---|---|
| Эталон Сокольники (сам с собой) | Сокольники | **0,992** | 257 | 257 | 0 | 0 | 0 | 257 | 255 (из 45 треб.) | 0 |
| Выход сборщика #2001 | Сокольники | **0,204** | 257 | 92 | 75 | 3 | 87 | 138 | 212 | 8 |
| 63C этап 2 v001 (принят) | 63C | **1,000** | 836 | 836 | 0 | 0 | 0 | 836 | 836 | 0 |
| 63A этап 2 v001 (черновик) | 63A | 1,000 | 940 | 940 | 0 | 0 | 0 | 940 | 940 | 0 |
| 63A тело v005 (без окон) | 63A этап 2 | 0,000 | 940 | 0 | 940 | 0 | 0 | 664 | 940 | 0 |
| 63B этап 2 v001 (черновик) | 63B | 1,000 | 1282 | 1282 | 0 | 0 | 0 | 1282 | 1282 | 0 |
| 63B тело v007 (принято, без окон) | 63B этап 2 | 0,003 | 1282 | 4 | 1278 | 0 | 0 | 558 | 1282 | 0 |
| 63B v004 (отклонено) | 63B этап 2 | **0,000** | 1282 | 4 | 1278 | 0 | 0 | 385 | 1269 | 2 |
| 63B v005 (отклонено) | 63B этап 2 | **0,000** | 1282 | 4 | 1278 | 0 | 0 | 385 | 1269 | 2 |
| 63B v006 (отклонено) | 63B этап 2 | **0,000** | 1282 | 4 | 1278 | 0 | 0 | 467 | 1269 | 2 |

Условие калибровки выполнено на имеющихся данных: все эталоны >= 0,95; сборщик Сокольников 0,204, отклонённые 63B
v004-v006 0,000. Ограничения: (1) балл эталона против самого себя проверяет только, что зонды не ломаются на его
геометрии; (2) на 63A/63B/63C детектор считает и отдельные стёкла внутри рамы (940 «проёмов» на 63A), поэтому
счёт проёмов выше числа окон; доли от этого не меняются, но перед циклом нужен порог слияния стёкол в один проём;
(3) отклонённые 63B и принятое тело v007 почти одинаково «насквозь» (этап 1 без окон) - различаются только частью
«откосы» (385-467 против 558); отклонение этапа 1 было по форме, не по откосам.

Commands (from `C:/x/train-reveals`): `python <metric> score fp/<ref>.json fp/<cand>.json sc1/<out>.json [--align none]`;
fingerprints: `blender -b --factory-startup --python-exit-code 1 --python cold_oks_score.py -- fingerprint <fbx> fp/<n>.json`.
Score JSONs: `C:/x/train-reveals/sc1/`.

## Open items (not done in this run)

1. **10 buildings, DEV 6 / HOLDOUT 4 not frozen.** Only 2 accepted + 2 draft reveal-bearing outputs are found (above).
   Candidates to check for accepted stage-2/NPM with Revit FBX: G22 k2 stage 2 (`k2_stage2_v001.fbx`, #1630), ELV
   delivered, PSU275, OBR22-K02, TEC26 AC04/AC09, vyatskaya-tow02, 4bk-k3. Needs Artem's confirmation which count as
   accepted.
2. **Baseline (current trail by a fresh-context subagent on the 6 DEV, median of 3): not run** - depends on item 1.
3. Pane merge in the detector (limit 2 above); the "source wall/window offset where the etalon simplifies" fallback
   for the depth reference is not implemented (only the etalon depth is used).

## Trail proposal (for after #2229 merges; not applied)

Closure gate between 3i and 5 = this metric with the stage-1 body as the reveal reference and the assembly as the
candidate: every reveal tunnel of the body ends in a closure at its depth (±2 cm), 4 sides kept, reveals on their own
ID when the project split says so; failures listed per opening.
