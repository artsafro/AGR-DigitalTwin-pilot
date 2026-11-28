# #178 — Two horizontal halves as a building-identity veto (OBSERVE)

## Кратко для Артёма

**Гипотеза опровергнута.** На Щёлковском шоссе требование, чтобы обе половины вида указали на один корпус, убрало ошибку на виде чужого корпуса, но одновременно отклонило оба правильных полных вида. Среди 16 полных видов исходный метод дал 2 верных ответа, 1 ошибку и 13 отказов; новый фильтр отказался на всех 16. Точность среди выданных ответов поэтому не определена. Все три прогона дали одинаковые результаты.

Для общего шага OKS «view ↔ face map sheet» **не делать согласие двух половин обязательным**: одна асимметричная деталь может быть единственным различием между корпусами. Для автоматического переноса отделки сначала подтвердить корпус и участок стены независимым источником (план или разрез, либо исходный вид Revit, если можно связать его с листом), а при отсутствии такой привязки показать кандидатов и задать вопрос. Успешный перенос на внутренний угол не показан; Сокольники (#2001) не открывались. Ничего не внедрено, PR нет.

## Frozen contract (before implementation or measurement)

Question: can an unsigned raster elevation corroborate the **building**, not the wall, by having its two horizontal halves independently vote for the building in the original face answer? This tests distributed evidence, not independent source corroboration. #176 removed the bottom third and retained all wrong answers; split left/right here so an annex at one end does not by itself supply both votes. Expect fewer false answers but possible loss of the clean A/C annex controls. No retuning. #2073–#2075 own separate experiments; no atlas/form/trainer work. #2001 OPEN at preflight: Sokolniki is excluded and unopened.

- Fixture: #175 (`f5106a62b66dec8046acd072656e3b4f508b1b8f`) 16 native raster PDFs and two separately imported delivered FBXs, 8 model directions, 80 rows (16 full, 16 injected mirrors, 48 injected crops at 40%). Exact face truth is available for A/C only; pair labels elsewhere do not establish physical wall or bay. The historical absent labels use storey rhythm and aspect, not the candidate's half votes; the annex used in A/C truth is not independent of raster evidence. Absence is against this package, not a customer rejection of a delivery. #176 helper frozen at `2b6031acb4dcb98760d55c85aeda08fd342898eb`, runner blob `98725482cbf7e89eda2026589fa2b5d00cec5726`; reuse its preflight. It verifies LF `uv.lock` SHA-256 `ba1bb998b19d50e1a066042e6362a9ec581949f0fe928433af2008060df4d5ea`, #175 Git blobs, #139/#140 executable SHA-256, Blender SHA-256 and every PDF/FBX file from `G:/Мой диск/AGR-evidence/175-view-face-absent/inputs`. Local locked environment; replay limited to hosts with these assets and Blender.
- Baseline = exact historical #175 B scores, decisions, reflected-cell counts, source raster hashes and native metadata; verify exact 80-row parity on every fresh pair. Variant H: after unmodified baseline scores, for answered rows only, split the same preprocessed candidate raster at `width // 2`. Keep original pixel scale/height; do not add seams, rethreshold ink or independently rescale halves. Score each half with unchanged #140 `face_score` (independent offset searches, not registration), max-pool scores by tower, apply unchanged #140 `decide` with 0.30 minimum and 0.10 gap between tower scores. Retain the original face only when both tower votes equal its tower. This veto cannot rescue an abstain or promote a new face. Log per-face ink removed for each half, votes, and actual answer change; baseline abstains do not exercise the split. Mirror change counts are separate from split activation.
- Primary metric: exact correct / answered from rows with exact truth or known absence (null for zero answers); report clean full separately from injected crops and mirrors, abstain / total, and answers compatible with pair-only truth separately. Confirm H178 on this fixture only if `7/full` wrong becomes abstain, zero absent full wrong and at most one absent crop wrong remain, **both** A/full=L270 and C/full=L090 survive, with changed ink in both halves on each of the three witnesses, no new wrong answer, and all 16 original injected mirrors are exercised. A loss of either correct native control refutes, even if precision rises. Unexercised rows are not measured for half-support.
- Budget: one new candidate, zero tuning or exploratory variants; three fresh paired runs (PDF extraction, Blender import and projection, baseline and candidate). Preserve exact paired-row equality and report run status separately from hypothesis, per-pair wall times, median and range/spread. After first pair stop inconclusive if `elapsed + 1.5 * first_pair_seconds * 2 > 360 s`, or if any baseline/pair parity fails. Do not shorten the series and do not reuse cached projection dumps.
- Forbidden: changes to originals, deliveries, production code, thresholds, historical labels or other cards' files; no Sokolniki access; no release/keep based on this scratch experiment. Unmeasured: accepted vs rejected quality, new-project transfer, genuine partials, physical wall/bay, Revit view readback.

Replay on the pilot: `git fetch origin research/autoresearch-standing-139 research/autoresearch-standing-140 research/autoresearch-standing-175 research/autoresearch-standing-176` then `uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-halves/run.py tmp/ar178-fresh` (choose a new output directory for every attempt).

## Result — H178 refuted; measurement finished (review only)

Measured at `8173844ca6ae9faf7fa73a8c98523688e25e3202`. All three pairs completed (exit 0), with exact historical parity on 80/80 baseline rows, native metadata and source sample hashes in each pair. Wall: 69.045 / 76.660 / 65.898 s, median **69.045 s**, spread **10.762 s**, elapsed with preflight **212.440 s** (shared pilot host; guards overlapped the series). All three paired row files have SHA-256 `18028e2f0788cdebae06ba67a5efb7c6dbd9f67707ae2af762cc6e2f20339e29`.

| View class | Baseline exact / pair-only / wrong / abstain | Two-half veto exact / pair-only / wrong / abstain |
|---|---:|---:|
| Native full, in model | 2 / 0 / 0 / 6 | 0 / 0 / 0 / 8 |
| Native full, absent | 0 / 0 / 1 / 7 | 0 / 0 / 0 / 8 |
| Injected 40% crops, in model | 2 / 0 / 0 / 22 | 0 / 0 / 0 / 24 |
| Injected 40% crops, absent | 0 / 0 / 4 / 20 | 0 / 0 / 0 / 24 |
| Injected mirrors, in model | 0 / 0 / 2 / 6 | 0 / 0 / 0 / 8 |
| Injected mirrors, absent | 0 / 0 / 1 / 7 | 0 / 0 / 0 / 8 |

Native full answered accuracy: 2/3 → null; abstention: 13/16 → 16/16. Injected crop accuracy: 2/6 → null, abstention 42/48 → 48/48; mirror accuracy: 0/3 → null, abstention 13/16 → 16/16. All mirrors changed raster cells on all candidate faces. The split was skipped on 68 original abstentions. Of the 12 attempted rows, 10 had ink in both halves on the originally chosen face; the other two (`A partial40@0.0`, `C partial40@1.0`) had an empty half and are `not_exercised` for corroboration. All 12 attempted rows changed from an answer to abstain, but only 10 exercised two-sided ink. No independent new-project or physical-wall/bay check was measured.

| Native full witness | Original | Tower votes (left / right) | Ink removed (left-only / right-only) | Observed |
|---|---|---|---:|---|
| `7` (absent) | L090, wrong | abstain / abstain | 3873 / 5420 | Correctly refused; both tower gaps below 0.01. |
| `A` (present) | L270, exact | L / abstain | 6984 / 2572 | Lost positive; right-half tower gap below 0.02. |
| `C` (present) | L090, exact | abstain / L | 2566 / 6736 | Lost positive; left-half tower gap below 0.02. |

The frozen `A_and_C_exact_survive` bound fails. The non-voting half of each positive fits both buildings closely; requiring two votes discards the discriminating half. This result is for an abstention-only filter on one fixture, not evidence that a building gate based on independent sources fails.

| Harness behavior | Expected | Verification |
|---|---|---|
| Odd-width split and empty ink | Preserve all pixels in order; log actual per-half removals, including zero | `test_split_keeps_native_pixel_grid_and_counts_each_loss` |
| Max-pool by building and refuse | Retain the same face only for two agreeing tower votes; never rescue a missing proposal | `test_corroboration_pools_faces_by_building_and_never_invents_an_answer` |
| Replay and exercise | Three exact baselines and identical paired results; native positive and negative with changed ink; keep empty-half rows distinct | Receipt `runs`, `bounds`, `rows` |

Receipt: [`receipt.json`](autoresearch-view-face-halves/receipt.json), SHA-256 `5040818bafbe3b341551e0fe4c81a59237597e762f23893b57370657a8fed510`; runner LF SHA-256 `6a9f5a8d7868524b4672a2e22f37620494283bd8f87ab7df2a5ac5dbc8d2f759`. Mounted Drive readback: `G:/Мой диск/AGR-evidence/178-view-face-halves/` (22 files: fresh Blender logs/projection arrays, upstream executables and fixture, paired row files); `SHA256SUMS.txt` SHA-256 `34a8f484edf3f982795af8884fda6142699e6a3c7365c1721410a86197c97c7a`. Input PDF/FBX copies remain in the pinned #175 evidence, not duplicated.

Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --locked --extra pdf-review pytest -q --basetemp tmp/ar178-green docs/research/autoresearch-view-face-halves/test_run.py tests/test_blender_exit_code_guard.py` — 39 passed, 1 warning (fixture redirected the in-repo basetemp). Initial test-first collection failed on the as-yet-unwritten harness.

Full suite: deferred to merge batch (rule 68).
