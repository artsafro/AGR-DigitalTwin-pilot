# R243 — does the shared `agr ucx --resolve` step clear Mashi's C2 intersections? (OBSERVE)

## Результат

**H243 опровергнута (refuted).** Общий шаг `agr ucx MODEL OUT Main --resolve` без изменений убирает 7 из 8
пересечений Mashi (5 пар срезаны, пары 004–138 и 006–017 исчезли попутно; ещё 1 пара — зазор < 3 мм), но пара **002–016 (перекрытие 43,160 мм)**
остаётся `ambiguous` во всех 3 прогонах: `intersections_after = 1`, проверка `UCX intersections` по-прежнему `fail`.
Причина в ядре (`ucx10_core._face_cut`): режется только МЕНЬШИЙ кусок (016, 159,5 м³ против 171,9 м³ у 002), и ни
одна из 6 плоскостей граней 002 не подходит (3 — кусок тоньше 20 мм ещё до среза, 2 — ошибка среза, 1 — после
float32 не выпуклый). Диагностика в обвязке (не в коде): обратный срез — БОЛЬШЕГО куска 002 плоскостью грани 016 —
проходит на 1 из 8 плоскостей и снимает 0,172 м³.

**Метрика: 5 из 5 не `pass`**, медиана 5, ряды `[5,5,5]` в обоих плечах (O — доставленный Mashi, R — Mashi после
`--resolve`), парные дельты `[0,0,0]`. Пока стоит C1 (заглушка `coverage and offsets: not_run`, PR #2199), число не
может опуститься ниже 5. Без C1 причина Mashi остаётся та же — `UCX intersections`, но 1 пара вместо 8.

Попутно измерено (только отчёт):
1. **D134 на всех трёх принятых эталонах больше 1 м уже на входе**: модель→UCX max Mashi 5,441 м, Skolkovo
   10,881 м, KPP1 1,265 м (до = после). Поэтому `agr ucx --resolve` выходит с кодом 1 на каждом принятом эталоне, и
   замена заглушки C1 правилом «fail > 1 м» (R241 next 2) сделала бы все три принятые поставки `fail`. Перед #2199
   нужно понять, что это за точки модели (части без UCX по замыслу? R12/R13 [D441]?) — вопрос к Артёму.
2. На чистых контролях шаг тоже режет: Skolkovo 22 пары `ucx_gap_small` (+5 `ambiguous`), KPP1 47 пар — зазоры
   меньше 3 мм [D098] в принятых поставках. На проверки бенчмарка это не влияет (строки совпадают до/после 3/3),
   но шаг меняет принятые коллизии сверх R09.
3. Байты OUT разные в каждом прогоне (SHA-256 не совпадают), геометрию OUT между прогонами не сравнивал.

Рекомендация (OBSERVE, не сохранена в коде): отдельной карточкой с тестом добавить в `ucx10_core.resolve` обратный
срез (большой кусок гранью меньшего), когда ни одна плоскость большего не режет меньший; принимать только при
сохранении замкнутости/выпуклости и R11–R13. Ограничение диагностики: обвязка проверяла float32-выпуклость в мировой
системе (production — в системе хранения объекта).

## Evidence

| Case | `--resolve` exit | Pairs clipped (overlap / gap<3 mm) | Ambiguous | Intersections before → after | D134 max before = after | Scorer before → after |
|---|---:|---|---:|---|---:|---|
| Mashi | 1 | 5 / 1 | 1 (002–016) | 8 → 1 | 5.441 m | fail → fail (`UCX intersections`) |
| Skolkovo | 1 | 0 / 22 | 5 | 0 → 0 | 10.881 m | open → open (C1 only) |
| KPP1 v005 | 1 | 0 / 47 | 0 | 0 → 0 | 1.265 m | open → open (C1 only) |

Identical in all 3 runs (counts, pair ids, ambiguous items). AC08 v010 `open` (C1), TOW02 export-v005 `fail`
(`UCX present`) as-is 3/3. Inputs: 5/5 SHA-256 unchanged (originals and copies). Wall 1,289.7 s (budget 2,400 s),
Mashi resolve+check 117–120 s, Skolkovo ~200 s, KPP1 ~19 s.

- Attempt 1 (`r243_attempt1`, head `5a8f5e14`) — **harness defect, inconclusive**: the OUT was named
  `<key>_resolved.fbx`, V012 could not derive the Address and every OUT got `UCX names: review`, so the control
  check failed. Fixed by keeping the delivered file name (`3fd315ac`); attempt 2 is the measured series. Side note
  for users of `agr ucx`: an OUT renamed away from the delivered name gets V012 `review`.
- Not measured: live Max, SINTEZ, R01 passages, R11–R13 per protrusion, the swap cut in the production storage
  frame, geometry equality of OUT across runs, the origin of the D134 >1 m points.
- Receipt (measured head `3fd315ac4a28ab1d43bf9bac81b6c7511409ab32`): `G:/Мой диск/AGR-evidence/243-ucx-resolve-mashi/`
  `r243/receipt.json` SHA-256 `4417a74e378a55da7071059afa6ebd4fea325cfa41477dd13afb1630568371d4`, `SHA256SUMS.txt`
  SHA-256 `7d93463327ff8faf5c1272df982ab136f11831a95f9030192e373e7ed35e70d0` (40 files, both attempts, JSON + logs,
  no FBX). Compact copy in the repo: `docs/research/autoresearch-ucx-benchmark-r243.json`.
- Replay: `uv run --offline python docs/research/autoresearch-ucx-benchmark-r243.py NEW_EMPTY_DIR` at `3fd315ac`
  (~22 min, Blender 5.1.2, private hash-pinned FBX on this PC; replay limited).

## Next

1. C2b (shared step): a card for the swap cut in `ucx10_core.resolve` (cut the larger hull by the smaller one's
   face when no face of the larger cuts the smaller), test-first on a synthetic near-equal-volume pair, then Mashi
   002–016 in the production storage frame; accept only with closed/convex readback and R11–R13 unchanged.
2. Before #2199 replaces the C1 placeholder: locate the model points behind D134 max 5.441 / 10.881 / 1.265 m on the
   accepted Mashi / Skolkovo / KPP1 (model parts without UCX by design vs real coverage holes) and ask Artem which
   parts are exempt; a "fail > 1 m" rule without that would turn 3 accepted etalons to `fail`.
3. TOW02 (C3): bind a delivered VPM Main with UCX or keep export-v005 as the missing-UCX negative control only.

## Frozen contract

- Night topic 0-TEMP of standing card #243 (Moskovsky focus still waits for Artem's 4 answers; no D-entry after
  D443). Causes so far: C1 = unconditional V010 `UCX coverage and offsets: not_run` placeholder (R241, PR #2199,
  open), C2 = 8 volumetric Mashi pair overlaps (R242, confirmed), C3 = TOW02 export-v005 has no UCX (R241).
  R242 next 1 is this round: OBSERVE the existing shared repair step `agr ucx MODEL OUT Main --resolve`
  (`ucx10_core.resolve`, #1540) on a copy of Mashi. Not duplicated: #2199 (C1), #2187/#2188 (harness reliability).
- H243: the unchanged `--resolve` step removes C2, i.e. on a fresh readback of its OUT the benchmark scorer
  (`tools/methods/methods_metrics.ucx_check`, V010+V012) reports `UCX intersections: pass` for Mashi with no other
  V010/V012 check getting worse, and `agr ucx` itself reports `intersections_after == 0`, `pairs_ambiguous == 0`.
- Known-bad control: Mashi (8 native overlap pairs). Known-good controls: Skolkovo and KPP1 v005 (R242: 0 overlaps on
  1,925 / 50 exercised pairs); expected: resolve cuts 0 overlap pairs there and their scorer rows are identical
  before/after (any cut of an R09-clean piece is reported; a `ucx_gap_small` clip is a gap action, not an R09 fix).
- ONE number: cohort count of not-`pass` (same five pinned R241 inputs), per run, median of 3, with Mashi scored on
  its `--resolve` OUT (arm R) vs on the delivered FBX (arm O); the other four rows are scored as-is in both arms.
  Expected O = [5,5,5]; R cannot go below 5 while C1 holds (all rows `open` at best), so the round also reports the
  per-row gating reason set excluding C1 (the R241 counterfactual is NOT reapplied to the metric).
- Also recorded (report only, never a gate change): per pair the resolve action/reason, removed volume; D134
  model->UCX max before/after vs 1 m limit; [D012] budget ratio; OUT SHA-256 per run (determinism); `agr ucx` exit.
  For each `ambiguous` pair, a harness-only diagnostic of `_face_cut`: per candidate face plane of the larger piece
  the rejection reason (thin / clip error / float32 non-convex), and the swap counterfactual (cut the LARGER piece by
  the smaller one's faces) - recorded as "would change", never applied to any delivered file or kept in code.
- Decision rule: **confirmed** if in 3/3 runs Mashi R09 = pass on OUT, `intersections_after == 0`, ambiguous 0,
  controls clean as above. **refuted** if in 3/3 runs at least one native Mashi pair stays overlapping or ambiguous
  with the same pair ids and controls clean. Otherwise (mixed runs, failed control, input parity failure, budget
  stop) **inconclusive**.
- Budget pilot (disclosed, not counted): one Mashi `--resolve` run before freezing, 96.8 s wall, used only to size
  the budget. Budget: 3 runs x (3 resolve cases + 5 fresh readbacks for the scorer) within 40 min wall; zero new
  candidates (no core/tolerance change). Stop before launching a new case past the budget; partial receipt kept;
  a shortened series cannot confirm.
- Fixture: exact R241/R242 native copies `C:/x/ev_t_5a655922/r241/in/<case>/` (SHA-256 pins in the script, checked
  before and after; originals and own copies must be unchanged). Blender 5.1.2. Replay:
  `uv run --offline python docs/research/autoresearch-ucx-benchmark-r243.py NEW_EMPTY_DIR` (private FBX on this PC,
  replay limited).
- Forbidden: editing production code, checks or tolerances (`OVERLAP_EPS_M`, `MIN_THICK_M`, `gap_m` default 3 mm
  [D098], D134 1 m); writing to accepted outputs; live Max; reusing R241/R242 dumps as fresh runs; claiming R01,
  R11-R13, passages or SINTEZ acceptance.
