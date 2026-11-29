# #185 — Size-orphan filter for elevation point registration (OBSERVE)

## Кратко для Артёма

Перед сопоставлением вида с фасадом убираем точки чертежа, которым по размеру не соответствует ни один элемент
модели (марки дверей, кружки осей, элементы, которых нет в этой версии модели). Имена блоков и видов не читаются. На KPP1
это дало **59/100 точных вместо 55, 0 неверных, 0 потерянных ответов**, все 20 подложенных зеркальных/перевёрнутых
видов по-прежнему получают отказ. Гипотеза **подтверждена** по заранее зафиксированному порогу (≥56/100), но выигрыш
небольшой (+4 узких фрагмента по 25 %), а главная цель не закрыта: четыре куска фасада `А-В` всё ещё отказ (доля 0.53–0.57
при пороге 0.6). Причина: высотные отметки — самая частая аннотация — по размеру совпадают с какими-то элементами модели
и фильтром не убираются (из 225 аннотаций убрано 28). Для шага `view<->face map sheet`: фильтр «сирот по размеру» —
дешёвый предшаг, на этом наборе ничего не испортил, но к внедрению не готов — нужен второй проект. Сокольники не открывали (#2001 открыт).

## Why this cue (pre-contract diagnosis, not a score)

#183/#184 next: the KPP1 short side `А-В` (drawn in two pieces on L01 and L02) abstains on all 4 full clusters
(true-face share 0.21–0.49 < 0.6). A pre-contract look with the pinned #181 harness (x-ray P, face 0, best bin;
script outside the branch, family names read **only** for this diagnosis) shows what the unmatched drawn points are:
L01 piece n=17: 10 level marks («Высотные отметки»), 1 grid bubble («Ось сетки»), 1 mullion; L01 piece n=41: 13 level
marks, 3 door tags («Марка_Дверь»), 1 grid bubble, 2 railings, 1 grille, 1 mullion. Annotation inserts have no 3D
counterpart but stay in the share denominator; in short pieces they are the majority. No method was scored here.

## Frozen contract (before any measurement)

- **H185:** #183 mesh visibility (MV) stays fixed (vote, tolerances, gate share >= 0.6 / margin >= 0.2 / >= 4
  matched, fixture, truth). The only change (variant **OF**): before `decide`, drop every drawn insert with extent
  >= 50 mm whose size (w, h) has **no** model point on **any** of the 4 candidate MV faces within the existing
  `SIZE_TOL` = 150 mm on both axes ("size orphan"). Metadata-free: no block, family or view names enter the matcher.
  Gate: clean exact answers **>= 56/100** (MV 55/100), all 55 MV answers retained, **0 wrong** clean, **20/20**
  injected X reflections / Z flips refused. Report full (10), synthetic crops (90) and both injected states separately.
  No threshold tuning, no second variant.
- **Fixture and parity:** identical to #184: KPP1 L01/L02 (10 labelled clusters, 90 crops at 25/40/60 %, 10
  x-reflections, 10 z-flips), L03 frame preflight only. Pins: `1ecdcd6b:docs/research/autoresearch-view-face-meshvis/
  {run.py,vis_blender.py}` (hashes checked against `a01dfe2c:.../receipt.json`), `226d08fc` #181 harness, uv.lock,
  3 DXF + 7 census + 7 FBX hash preflight, Blender 4.4 visibility hash = #183 receipt, fresh MV complete rows digest
  must equal `ff01f9f3903e131d52225728ba35bc282f917b7a01b5a27d734db1013868315e`. Both arms share one native ray
  readback per pair; case identities and perturbation counts must agree between arms.
- **Witnesses (expected direction):** positive trigger: L01/L02 `А-В` long pieces (n=41/39) — the filter must fire
  (dropped >= 1) and the true share should rise; accepted control on which the rule fires: L02 `4-1` full (MV correct)
  must stay correct with dropped > 0 (if dropped = 0 it is reported `not_exercised`); injected states: the filter
  is size-only, so mirror/flip keep the same drop set — refusals must come from geometry. Per case the runner logs
  dropped count; cases with dropped = 0 are `not_exercised`. Diagnostic only (not a gate, not a matcher input):
  share of dropped inserts whose DWG block family is an annotation family (level mark / grid / tag), and share of
  annotation inserts dropped — filter precision/recall against family labels.
- **Budget:** one candidate, 3 fresh MV/OF paired executions, 600 s from runner start; after pair 1 forecast
  1.15× its duration per remaining pair, stop `inconclusive` if it cannot fit. Record samples, median, max–min;
  a timing stop or parity error is not a refutation.
- **Forbidden:** changing truth, tolerances, gate or case list; deselecting cases; editing delivered assets or other
  cards' files; applying any assignment to a model; opening Sokolniki (#2001 OPEN). #2075, atlas/trainer/form not
  in scope. Not measured: real untitled fragments, wall/bay, finish transfer, a second project, field error rate
  (synthetic refusals are not user-rejected outputs).
- **Replay (mounted Drive):** `git fetch origin research/autoresearch-standing-183 research/autoresearch-standing-181`;
  `uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-orphan/run.py <fresh-dir>`
  (optional `--evidence-root`, `--blender`). Writes only to the new directory.

## Round log — H185 confirmed by the frozen gate; not adopt-ready

Contract and runner committed at `0c0c7b41d44fc2268b0fafa59717ce69a5f60c83` before the measurement; that commit is
the measured head in the receipt.

| State | MV correct / wrong / abstain | OF correct / wrong / abstain | Cases where the filter fired |
|---|---:|---:|---:|
| Full | 6 / 0 / 4 | 6 / 0 / 4 | 10 / 10 |
| Synthetic horizontal crops | 49 / 0 / 41 | 53 / 0 / 37 | 71 / 90 (19 `not_exercised`) |
| Injected X reflections | 0 / 0 / 10 | 0 / 0 / 10 | 10 / 10 |
| Injected Z flips | 0 / 0 / 10 | 0 / 0 / 10 | 10 / 10 |

- **Clean outcome:** 59/100 >= 56/100, 0 lost, 0 wrong. The 4 gains are all `crop25@0.0`: L01 `1-4`, L01 `А-В`,
  L02 `1-4`, L02 `А-В` (dropped 1–4 points each). Full views unchanged.
- **Accepted control (fires):** L02 `4-1` full, 4 inserts dropped (141 -> 137), still correct, true share
  0.7589 -> 0.7810. All 6 correct full views gain share (+0.03 to +0.05).
- **Positive trigger (fires, target missed):** the 4 `А-В` full pieces drop 1/6/2/3 inserts; true share
  0.2353 -> 0.25, 0.4878 -> 0.5714, 0.2105 -> 0.2353, 0.4872 -> 0.5278 — still below 0.6, all 4 still abstain.
  Short pieces (n = 16–17) stay tied with face 90 (margin 0).
- **Injected:** 20/20 transformed (filter fired on all, same size-only drop set) and refused.
- **Mechanism diagnostic (family labels, not a matcher input):** 46 unique inserts dropped over the full clusters,
  28 of them annotation families (precision 0.61: grid bubbles 16, door tags 12); the other 18 are real elements with
  no size partner in this RVT version (railing 12, door 2, mullion 2, top rail 2). Annotation recall **28/225 = 0.124**:
  level marks («Высотные отметки»), the dominant annotation in the `А-В` pieces, are never dropped — their symbol size
  coincides with some model box within 150 mm. The pre-contract diagnosis overestimated what a size-only cue removes.
- **Runtime/provenance:** 3/3 pairs complete, identical MV/OF rows, visibility and filter log hashes
  (`stable: true`); series 106.086 s of 600 s. Pair samples 34.769 / 35.013 / 34.797 s (median 34.797, max–min
  0.244); MV arm median 11.924 s (0.018), OF arm 11.778 s (0.152), Blender 4.4 3.534 s (0.167). Historical MV row
  digest `ff01f9f3…315e` and #183 visibility hash reproduced. OF rows `e0eaaa6a07ec569d3a66770185a61ea4b9f65eacf829d572e244bbf12073a41a`,
  filter log `3775d89a0175a4a26ca37bdaa00480f0403c9db30fb6ab997285917283996e50`.
- **Not measured:** a second project (out-of-sample), real untitled fragments, wall/bay, finish transfer, field error
  rate (injected refusals are synthetic), Sokolniki STOP 04.
- **Recommendation for `view<->face map sheet`:** keep MV + the 0.6/0.2 gate; the size-orphan filter is a cheap,
  metadata-free pre-step that only removed points no model element could explain and cost nothing on this fixture —
  include it as a candidate, adopt only after a second-project replay. Split short sides still need `ask`.
- **Next:** (1) a metadata-free level-mark cue (column of equal-size symbols at one x with heights on the level grid)
  frozen as its own candidate, its recall measured against family labels first; (2) second same-revision DWG/FBX pair
  for MV + OF unchanged; (3) blind Sokolniki STOP 04 after #2001 closes.

## Review receipts

- [Canonical receipt](autoresearch-view-face-orphan/receipt.json), SHA-256
  `c70a2a715663b2d1b3f21ceee54f79b6c1912a14abac1717a36f7e79f2fe007c`; runner `2820a3cf…2b01`, orphan.py
  `79e3cbe5…3ec0` (full hashes in the receipt).
- Raw 13-file bundle `G:/Мой диск/AGR-evidence/185-view-face-orphan/` + `SHA256SUMS.txt` (13/13 verified, manifest
  SHA-256 `ef4ee11811205627f6432ce7e7e6c8af20d5c75a41ee4cc8509769e44d5f2d31`); native inputs stay in the pinned
  #179/#180/#181/#183 folders. Replay limited to hosts with the mounted dataset.
- Affected tests: `uv run --offline --locked --extra cad python -m pytest -q -p no:cacheprovider
  docs/research/autoresearch-view-face-orphan/test_orphan.py` — RED with a no-filter stub 3 failed / 2 passed,
  GREEN 5 passed.
- Full suite: deferred to merge batch (rule 68).
- Review readiness: evidence-only branch, no PR, no change to the OKS trail or production.
