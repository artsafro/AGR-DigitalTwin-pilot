# Autoresearch #171 — ask-set on abstained views (OBSERVE)

## Кратко для Артёма

**H171 опровергнута: список кандидатов из оценки отделки не годится как вопрос пользователю.** На ЭЛВ метод отказался
на 6 из 10 видов. Если вместо отказа показать стены с оценкой не ниже лучшей минус 0,10, правильная сторона попала в
список только в 2 из 6 случаев (нужно было не меньше 5), и оба раза в длинный список: 4 стены на 3 сторонах. На трёх
видах список пуст: у двух нет нанесённых меток отделки, у третьего все оценки ниже 0,30. Это правильный «открытый вопрос», но без подсказки. На `p19 A-I` список из
двух стен (W11, W27) вообще не содержит правильной стороны: такой вопрос подталкивает к ошибке. Три лучшие по оценке
стены (контрольный вариант) содержат ответ в 1 из 6. Пустые входы дали 10 из 10 пустых списков; ответы на 4 вида не
изменились (сверка с #170 — 30 из 30).

Рекомендация для шага `view<->face map sheet`: при отказе не показывать варианты по оценке отделки. Нужен вопрос по
стороне здания: метка ключевого плана (#152) или открытый вопрос «какой стороне соответствует вид». Сокольники не открывались (#2001
открыт), STOP 04 не проверялся.

## Frozen contract (before scoring)

Question. The ELV wall stack (#163 → #165 → #166 glass + #149 finish D′ of #169/#170) answers 4/10 clean title-masked views
correctly and abstains on 6. For the shared OKS step `view<->face map sheet` an abstain must become a question for the user.
H171 measures whether that question is small and contains the answer: **ask-set** A = walls whose D′ finish score is
>= 0.30 and >= best − 0.10 (the frozen #140 `decide` constants, not tuned), plus the glass answer when it conflicts.
Diagnostic arm B = the top 3 walls by D′ score, no thresholds (bound not applied).

- Primary metric: truth-side recall of A on the 6 clean abstains (side-level truth, the only ELV truth); report set size
  (walls) and side count per view, median size.
- Confirm only if all hold: (parity) every fused answer and outcome equals the #170 receipt ledger (30 rows, `f_prime`/`new`);
  (witness) at least one clean abstain yields a set of >= 2 walls (the rule actually fires); (recall) >= 5/6 clean abstains
  have a true-side wall in A; (size) median |A| <= 3; (blanks) all 10 blank inputs abstain with an EMPTY set (an open
  question, never a fabricated candidate list). Mirrors: reported per view, no bound (injected, not delivery rejects).
  Answered views are untouched by construction (A is computed only when the fused answer is None) — collateral impact on
  accepted answers is 0 by design; the parity check proves the answers are the #170 ones.
- Fixture: same ELV inputs as #170 — evidence `G:/Мой диск/AGR-evidence/168-view-face-wall-fusion/` manifest SHA-256
  `e82a82807a4f45ac9aa75c9e5f2dc7940b73ace7cf5000dab809834187f3bc02` (member hashes verified by the #170 code), PDF SHA-256
  `49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545`, code from #170 `799f5c0c966bf8bf0614d6491d99a9241d87b816`
  (and its transitive pins #169/#168/#167/#149/#145), executed unchanged from Git objects. Fresh PDF extraction + D′ scoring
  per pair on sealed native projections (no new Blender renders: not native-render stability).
- Budget: 3 pairs, zero extra candidates, stop `budget_stop` (inconclusive) if elapsed + 1.25 × first pair × remaining > 360 s;
  any digest mismatch = `parity_stop`. Report times, median, spread.
- Forbidden: tuning delta/floor/k after seeing scores, editing deliveries, other cards' files or tests, deselecting tests,
  opening Sokolniki outputs (#2001 open).
- Replay: `uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-askset/run.py
  "G:/Мой диск/AGR-evidence/168-view-face-wall-fusion" C:/x/ar171/<new> --pdf "G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf"`
  (fetch `origin/research/autoresearch-standing-16{3,5,6,7,8,9}` and `-170` first; replay limited without the evidence mount).
- Not measured: Silikatny (#163 receipts carry no D′ per-wall scores), any independent album, physical-wall or bay truth,
  Sokolniki STOP 04, user effort of answering a question.

| Runner acceptance | Concrete input | Expected / test |
|---|---|---|
| Blank gives open question | all scores −1 | `[]` (`test_blank_scores_give_empty_question`) |
| Margin set | 0.62/0.55/0.51/0.29 | W01, W02 (`test_margin_set_keeps_walls_within_delta_above_floor`) |
| Floor | 0.33/0.28 | W01 only (`test_floor_excludes_near_best_below_floor`) |
| Glass conflict joins | finish W01, glass W02 | both (`test_conflicting_glass_answer_joins_the_question`) |
| Arm B | four scores | top 3 by score (`test_top_k_is_independent_of_thresholds`) |
| Side grading | two walls on one side | size 2, sides 1, hit (`test_grade_counts_side_recall_and_size`) |

## Round log and result

- Measured head `ce0825cfa6bbcf1e3d73f99e1f2659c0f0531c70` (contract + runner frozen before the run). Status `finished`,
  3 pairs, byte-identical payload `2c85a6970d6a873837d4a1bf62a6129cc737ad2523522d3be767534c84600592`; 20.828 / 20.420 /
  20.605 s, median 20.605 s, spread 0.408 s, elapsed 61.854 s (budget 360 s not approached).
- Checks: parity True (30/30 fused answers = #170 ledger), witness True, **recall False (2/6)**, size True (median 1, sizes
  0/0/2/0/4/4), blanks True (10/10 empty). Hypothesis **refuted**. Note: the frozen size bound counts empty sets as 0,
  so it passes on emptiness; over non-empty sets only, sizes are 2/4/4 (median 4 > 3). The bound is reported as frozen.
- Per clean abstain (truth az -> arm A set): p18 1-10 (270) and p19 10-1 (90) -> `[]` (all D′ scores −1: no drawn finish
  labels); p21 1-12 (270) -> `[]` (best 0.135 < 0.30); p19 A-I (180) -> W11, W27 (0.396 / 0.335, 2 sides, **truth absent**);
  p24 frag 8-9 (270) -> W19, W20, W11, W33 (4 walls / 3 sides, hit); p20 frag 9-10 (270) -> W30, W21, W12, W16 (4 / 3, hit).
- Arm B top-3 (diagnostic): 1/6 hit. Mirrors (exercised abstains, no bound): arm A 0/5, arm B 0/5.
- Receipt [autoresearch-view-face-askset/receipt.json](autoresearch-view-face-askset/receipt.json) SHA-256
  `3a15abb15b2efbd7fd6c165e541d062989486b09313fc9fc56ee1402fda69737`; mounted copy + pairs
  `G:/Мой диск/AGR-evidence/171-view-face-askset/` + `SHA256SUMS.txt` (4 files, manifest
  `96cf9fb5a787edf9bc11385a8c9fd0d98805eaf7838081ea06cb690bebf1501f`).
- Tests: the six acceptance tests were written together with the runner, not before it (no separate red phase is
  recorded). No product code changed.
- Not measured: rank of the best true-side wall below the top 3, Silikatny, independent albums, physical-wall truth,
  Sokolniki STOP 04.

Research conclusion: **refuted**. Review scope: branch-only OBSERVE receipt, no production change retained, no PR.
