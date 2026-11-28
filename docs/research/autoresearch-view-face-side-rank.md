# Autoresearch #172 — ELV side rank on abstention (OBSERVE)

## Кратко для Артёма

**Гипотеза опровергнута.** На шести отказах ЭЛВ правильная сторона вошла в список двух лучших сторон только
в **1 из 6** случаев (нужно ≥5/6; прежний список стен — 2/6). Даже без ограничения длины списка оценка отделки дала
положительный балл правильной стороне только в **2 из 6**. На фрагменте `p24 8-9` правильная сторона третья, а у
четырёх других отказов её вообще нет среди положительных оценок. Ответы системы не менялись: **4/4 верных из
данных, 6/10 отказов**. Это оценка направления на одном альбоме, не привязка конкретной стены.

Для `view<->face map sheet` при отказе не сужать вопрос по баллам отделки. Показывать лист и рамку вида и задавать
открытый вопрос. Если есть независимо привязанная метка ключевого плана, её можно показать как подсказку о стороне,
но не переносить по ней отделку на стену без подтверждения. До внедрения нужна независимая разметка реальных
фрагментов по стене и участку между осями. #2001 открыт; Сокольники и STOP 04 не проверялись.

## Frozen contract (before implementation or scoring)

H172: collapsing the existing D′ finish scores by model side can turn #171's misleading wall shortlist into a small, useful question. This probes side information, not a wall assignment.

- Fixture: all ten title-masked ELV views and their clean, mirrored, and blank states from #171. Primary denominator is its six clean fused abstentions. Truth is the pinned axis-order azimuth, not a physical wall ID. Four clean correct fused answers are collateral controls; p24's exercised wrong mirror is a rejected prediction, not an Artem-rejected model. No opened or modified delivery. #2001 remains open; no Sokolniki inputs or outputs.
- A: the unchanged #171 historic wall question, scored by side. B: for each side, maximum strictly positive finite D′ score among all candidate walls; no use of glass or truth in ranking. Never fill with zero/invalid evidence. Ask about at most the top two distinct sides on fused abstentions. If a score tie straddles the cutoff (absolute tolerance 1e-12), give an open question. Record the strict and pessimistic rank of the true side over all positive scores, or null if absent, even on answered controls (diagnostic only). On clean abstentions, report the count with any positive true-side support to separate a cutoff failure from missing evidence.
- Primary number: correct-side inclusion divided by all six clean fused abstentions (open questions are misses). Keep threshold: B >=5/6, strict improvement over A, and no more than two sides. Positive native trigger: `p24 frag 8-9` yields a nonempty question after abstention (not required to contain truth separately). No changes to assignment: historical clean answered accuracy 4/4 and abstention 6/10 must hold, with exact #171 pair digest and 30-row state parity. `p24 frag 8-9` mirror must be exercised and retain the known wrong fused answer (scope control, not a goal). All ten blanks must have empty questions; if no deletion is detected, report that row not exercised. Retain each view/state's changed glass/finish cells from #170 replay. Reverse wall traversal on every scored row: no rank/shortlist changes allowed; report changed input positions, not exercised if zero.
- Fresh paired runs: reuse #171's `pair()` and #170 comparison; extract the PDF and score it anew against three sealed native projection sets. Hash the canonical A payload against *each* published #171 pair hash, and require byte-identical new payloads over all three fresh pairs. One candidate, two confirmation pairs, no retuning. Budget: if elapsed + 1.25 × first pair × remaining would exceed 360 s, stop inconclusive; a parity stop is also inconclusive. Record individual wall times, median and max−min. No new Blender or model-render stability claim.
- Pins: #171 published `0722e6af7c0ebc077fc0d7f47a2fb4a9dddb0f7d`, #171 measured `ce0825cfa6bbcf1e3d73f99e1f2659c0f0531c70`; runner from measured Git blob, receipt and transitive code/lock pins from published Git blobs. ELV PDF SHA-256 `49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545`; #168 mounted evidence manifest SHA-256 `e82a82807a4f45ac9aa75c9e5f2dc7940b73ace7cf5000dab809834187f3bc02`. Check all manifest members and the PDF before and after. Check #171-derived transitive run metadata against its receipt, including lock. Replay limited without mounted evidence and published research refs 163/165/166/167/168/169/170/171.
- Replay (fresh output, from measured or publishing revision): `uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-side-rank/run_side_rank.py "G:/Мой диск/AGR-evidence/168-view-face-wall-fusion" "G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf" tmp/ar172-new`.
- Forbidden: adjusting cutoffs or truth after measurement, deselecting required tests, weakening checks, modifying source/delivered assets or other cards' files, implementing production OKS step, opening Sokolniki. Not measured: independent albums, actual unlabeled inner-corner truth, DWG transfer, physical wall/bay accuracy, native render stability, STOP 04, human question effort. #152 already found no qualifying marks on this ELV cohort; #2075 is separately owned. Atlas, form and trainer are parked.

## Acceptance table (research only)

| Input | Expected output | Test / evidence |
|---|---|---|
| Three high-scoring walls on one side and a distinct second side | At most two distinct sides; rank by maximum | `test_distinct_sides_not_top_walls` |
| Three sides tied across cutoff | Open question, retain pessimistic rank | `test_tie_across_cutoff_opens_question` |
| Scores -1, 0, NaN | Open question, null rank | `test_missing_evidence_is_not_ranked` |
| Reverse candidate order | Exact same rank and options | `test_distinct_sides_not_top_walls` and native receipt |
| Fresh ELV changed states, clean controls and all six clean abstentions | Exact #171 parity; separately grade native clean and injected rows | 3 paired payloads and receipt |

## Observed result

- `finished`; H172 **refuted**. Measured head `6a4397626030a71487553d078937e0640e8934dd`, runner
  SHA-256 `b34fd34ee3ced0d5d69e61637c01dedf5f00ca68e0ceeb359c585304c1aa0856`.
  Three pairs: 21.334 / 21.490 / 20.850 s, median 21.334 s, spread 0.640 s, elapsed 63.675 s (no budget stop).
  All three A digests matched #171 exactly (30/30 states each); all three B payloads were byte-identical.
  All 124 manifest members and the pinned PDF verified before and after. See [receipt](autoresearch-view-face-side-rank/receipt.json),
  SHA-256 `5796bd02a6ff801413a7937c1dd55f2ac0868bba36f127890d4ee81666cdaab6`.
- Clean: 4 correct / 0 wrong / 6 abstain (unchanged), or 4/10 correct over all views. A hit 2/6; B hit 1/6
  (only recall bound failed). Removing the size cap could at most recover the two positive-rank rows within this score definition.

| Clean refusal | Truth azimuth | B options | Truth rank |
|---|---:|---|---|
| `p18 1-10` | 270 | open | absent |
| `p19 10-1` | 90 | open | absent |
| `p19 A-I` | 180 | 90, 270 | absent |
| `p21 1-12` | 270 | 90 | absent |
| `p24 frag 8-9` | 270 | 180, 90 | 3 |
| `p20 frag 9-10` | 270 | 270, 180 | 1 |

- Injected: ten exercised blanks, all open; ten exercised mirrors, of which five abstained (0/5 truth-side
  inclusions), four answered correctly and the original wrong `p24 frag 8-9` remained wrong (2,608 finish and 178
  glass cells changed). Glass-only perturbation for `p21 1-12` was not exercised (0 changed glass cells in each injected
  state); finish was exercised. Per-state counts are in the receipt. Reversal changed 34 input positions per row,
  30/30 row-states, with zero rank or shortlist changes.
- Not measured: independent album, physical walls/bays, DWG, fresh Blender readback, human effort and Sokolniki STOP 04.
  The rejected example here is a wrong prediction under reflection, not a customer-rejected delivery.
- Review scope: branch-only OBSERVE receipt, no production change, no PR. Replay requires the pinned mounted evidence.
