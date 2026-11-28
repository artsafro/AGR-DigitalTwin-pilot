# Autoresearch #176 — Upper-band corroboration (OBSERVE)

## Кратко для Артёма

**Не использовать совпадение верхних двух третей как подтверждение привязки.** На Щёлковской перепроверка сохранила оба правильных ответа на полных видах, но также сохранила все пять ложных ответов на отсутствующих в модели корпусах: один полный вид и четыре искусственные обрезки. Для шага OKS сначала нужно независимо определить корпус и стену по плану, осям или разрезу. Если подтверждения нет, показать координаты вида на листе и задать открытый вопрос, не переносить отделку. Внутренние углы и перенос на Сокольники ещё не проверены; ключ #2001 не открыт.

## Frozen protocol (before candidate and scoring)

**H176.** An independent vote from the upper two thirds of a full-height raster elevation can veto #175's false matches to a low annex without sacrificing the exact A/C full-view answers. The upper band is an ablation of the same cue, not independent source evidence; success would only justify a test on an independent album. Donskoy page 3 was visually screened: its five axonometric panels show several walls per panel, so this is not a valid replacement 2D elevation test. #2001 is OPEN; do not read Sokolniki outputs. #2073–#2075 separately owned; atlas/form/trainer parked.

- Baseline: unmodified #175 B (`face_score` and `decide` from #140). Candidate U: score the identical view and face inputs again, but crop the view to its first `floor(2h/3)` raster rows, keeping its full width and scale. Leave native model rasters and `face_score` unchanged; it searches its normal offsets (U does not claim same-offset corroboration). No synthetic strokes at the new bottom edge. An existing answer survives only if the unchanged `decide` (0.30 / 0.10) returns exactly the same face on the ablation. Disagreement or missing vote -> abstain; no new answers. One candidate, zero threshold search, three fresh paired passes (PDF decode, Sobel, Blender rays, both scores; shared readbacks within each pair).
- Fixture: all 80 #175 Shelkovskaya rows (16 native views, 16 injected reflected, 48 horizontal crops), L/R FBX and original labels untouched, including pair-only oracles. The absent view `7/full` is the fixed wrong-answer witness; all five absent wrongs on full/crops are the calibration negatives. `A/full -> L270`, `C/full -> L090` are the two exact positive controls, both must reach the upper-band vote and survive. Full and crops are separate from reflection. Report per-view/candidate removed ink counts and reflected changes; no removal or unchanged mirror -> not exercised. No Sokolniki, actual untitled partial, wall/bay ID, accepted-vs-rejected delivery quality, or production effect claim.
- Primary metric: correct / answered on clean rows (exact and pair-compatible reported separately), plus abstain / total by class, null accuracy if no answers. Confirm only if `7/full` refuses, zero absent full wrongs and at most one absent crop wrong remain, both exact positives survive with changed ink, all 16 mirrors are exercised and no group gains a wrong answer. Preserve exact 80-row historical baseline, including emitted score and mirror counts, on every run. Include the positive and negative cases in full even if the candidate drops them.
- Inputs: #175 runner, fixture and historical receipt from `f5106a62b66dec8046acd072656e3b4f508b1b8f` (Git blobs `9eaa5b96402c1b0364fb32e755bbc0cd53ab363d`, `2c5a173d9bfc9d6ebff1fa1ffe0b197248a96d4d`, `8f7083801feae1ea465ae8b6ba19ee6befa469d9`); upstream #139/#140 hashes and Blender executable as pinned by #175. Use PDF/FBX copies from `G:/Мой диск/AGR-evidence/175-view-face-absent/inputs`; preflight each selected asset against #175 fixture. `uv.lock` normalized LF SHA-256 `ba1bb998b19d50e1a066042e6362a9ec581949f0fe928433af2008060df4d5ea` (base `eb55ef8aa0e24e6f0ffb7d9c8bca6c17c315ada0`). Pin candidate by measured commit and hash. No secret key, edits to delivered work, weaker gates, changing GT, or fixture substitution. Replay limited to a host with these pinned inputs and Blender.
- Replay: `uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-upper/run.py tmp/ar176-fresh`. Fetch standing branches #139/#140/#175 (or otherwise obtain the above revisions). Require byte-equivalent paired rows for three fresh pass outputs. After pair 1 stop inconclusive if elapsed + `1.5 * pair1_seconds * remaining` exceeds 480 seconds, or upon parity failure; no shortened series. Status, wall times, median and spread reported independently of hypothesis. No production step or PR in this OBSERVE round.

## Result — H176 refuted; no adoption, evidence ready for review

On measured head `a9c9c4ac18de4d9b9002ebdb8e5bd358237209b2`, three fresh pairs finished (exit 0), with exact historical baseline parity on 80/80 rows, PDF samples and native-readback metadata in each pair. Paired rows share SHA-256 `873bff686f73bab83d884c5abc09b95fbf0fe882aadfb44a83a29ce4fde4cf4d`. Pair wall times 87.777 / 93.734 / 103.261 s, median **93.734 s**, spread **15.484 s**; elapsed including preflight 285.615 s. Runner LF SHA-256 `5dc41df5db7d1981c2d477bcf241ba12795486fdd151cf5e42d2bb298032afdf`. [Receipt](autoresearch-view-face-upper/receipt.json) SHA-256 `bcfc7167291621d1fef0b571b93b8d51f78dcf7f2fb925f40c476e3dacc0439b`.

| Cohort | Baseline and U: exact / pair-only / wrong / abstain |
|---|---:|
| Clean full, in model | 2 / 0 / 0 / 6 |
| Clean full, absent | 0 / 0 / 1 / 7 |
| Clean synthetic crops, in model | 2 / 0 / 0 / 22 |
| Clean synthetic crops, absent | 0 / 0 / 4 / 20 |
| Injected mirrors, in model | 0 / 0 / 2 / 6 |
| Injected mirrors, absent | 0 / 0 / 1 / 7 |

Clean accuracy among answers is unchanged (4/9); abstentions 55/64. Reflection changed pixels on all 16 mirrors and remained 3 wrong, 13 abstentions. Band treatment removed ink from 640/640 view/candidate trials, with no unexercised band trial and 0/80 changed final decisions. `7/full` still incorrectly chose L090 even after 2,647 edge pixels were removed on that candidate (score 0.734845 → 0.746236). A and C retained their exact full answers after 3,032 and 2,961 edge pixels were removed on their winning candidates. Therefore the upper vote is not sufficient corroboration, even without the discarded lower-third signal; this does not establish what causes the match or identify a shared winning offset.

Not measured: independent-project transfer, real untitled partials, inner-corner wall or bay localisation, accepted-vs-rejected delivery quality, and Sokolniki/STOP 04. Replay is limited: at publication #175 was not on origin (its owner is blocked); the pinned revision is available in the shared pilot Git object store. The runner preflights all selected #175 assets and executable blobs; it does not require modifying #175. Raw paired JSON, native projection arrays and logs are sealed under `G:/Мой диск/AGR-evidence/176-view-face-upper/` (`SHA256SUMS.txt`).

| Harness check | Expected | Verification |
|---|---|---|
| Upper band and activation | Preserve pixel columns and retained rows; count removed ink; distinguish empty upper band from no-op | `test_band_keeps_width_and_edges_without_using_the_bottom_ink`, `test_no_op_and_empty_upper_support_are_distinct` |
| Refusal routing | A distinct, absent or unsolicited vote cannot assign; agreeing vote preserves baseline answer | `test_vote_can_only_retain_or_abstain` |
| Parity and activation | Three exact 80-row historical replays and matching treated row bytes; wrong and correct examples both affected at the ink level | Receipt `runs`, `rows`, `bounds` |

Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --locked --extra pdf-review pytest -q --basetemp tmp/ar176-green docs/research/autoresearch-view-face-upper/test_run.py tests/test_blender_exit_code_guard.py` — 43 passed, 1 warning (basetemp redirected by repository fixture). Initial test-first run failed at collection (candidate module not yet present).

`bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — 572 passed, 1 warning; `repo_guards: GREEN`.

Full suite: deferred to merge batch (rule 68).
