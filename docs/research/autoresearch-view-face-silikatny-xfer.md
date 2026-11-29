# #195 — Cross-view transfer to a second album: Silikatny UVK (OBSERVE)

## Кратко для Артёма

**Итог H195: `inconclusive` (бюджет времени), но все границы выполнены в каждом замере.** Перенос сравнения линий (#194) на второй альбом — Силикатный, 2 настоящих фрагмента 1:20 без названия в рамке и 5 полных схем фасадов.

- Без доработки метод #194 на этом альбоме **не применим к фрагментам**: у них нет текстового масштаба (отметки и размеры нарисованы контурами). Это 0/2 покрытия, записано как «не измерено».
- С одной новой правкой — масштаб фрагмента подгоняется по высоте под высоту каждого полного фасада — **оба фрагмента привязаны верно (2/2)**, ошибок 0. Если убрать «правильный» фасад, оба фрагмента дают отказ (0 ошибок). 45 вырезок из полных фасадов, у которых нет пары, — все 45 отказ (0 ошибок).
- **Риски:** (1) сходство насыщено — у каждого фрагмента все 5 фасадов набирают 0,66–0,99, порог 0,30 здесь ничего не отсекает, решение держится только на отрыве 0,10; у вырезок максимальный отрыв 0,079, запас всего 0,021. (2) Зеркальный фрагмент получает тот же уверенный ответ (2/2), как и в #194 — ориентацию этот признак не различает.
- Серия не завершена: замер пары занял 84–120 с, а замороженный бюджет (120 с на пару, 420 с всего) не вмещает три пары. Обе попытки (4 пары) дали байт-в-байт одинаковый результат. Бюджет после просмотра чисел не менял.

Рекомендация для шага `view<->face map sheet`: сравнение линий с подгонкой по высоте — **подсказка-кандидат** («вероятно, фрагмент с фасада A'-K»), с показом отрыва; перенос отделки без подтверждения стороны/ориентации — нет; при отрыве < 0,10 — вопрос. Сокольники не открывал (#2001 открыт).

## Frozen contract

`research/autoresearch-standing-195`, card `t_c99e7f50`, base `e8faa2974b863921a51a4d1c7b0150ea005a16cf`. #2001 is OPEN: no Sokolniki data or accepted outputs are opened. Continues #194 next (2) ("unchanged transfer to a second album with real untitled fragments"). Not #2075's wall exercise, not the atlas fallback, not closed form research, not the parked trainer. Readiness checkpoint `2026-11-29_0842` (newest). Operator note 2026-11-29: finish this view-face round; the next round moves to package official checks.

**Fixture (never scored by a cross-view method before).** Silikatny UVK AGR album, `Альбом АГР_Силикатный_ корр. Гранель 08.04.25 (2).pdf`, SHA-256 `785e4015993482945b704de3ab2fdbfe40307300d222abded319808e3a069131` (same file as #161–#166). Five titled full schemes (p14 `1-4'`, `4'-1`; p15 `K-A`, `A-G`, `A'-K`) are the references; two real untitled-in-the-box 1:20 fragments are the queries: p16 fragment 1 (box bay) → parent `p15 A'-K`; p17 fragment 2 (stair, red truss, vertical screens) → parent `p14 1-4'`. Parents are identified by drawing content (same as #161 `gt_az`), independent of any score. Boxes, level-mark bands and parents: `autoresearch-view-face-silikatny-xfer/fixture.json` (hash recorded in the receipt). Side identity = reference VIEW (only 3 of 5 schemes have an azimuth), so `correct` = the parent view wins; any other view = `wrong`.

**Pre-scoring finding (coverage).** The fragment sheets carry no text scale: their level marks and dimension chains are outlined paths (p16/p17 `get_text` has no `0.000`/`11.000`/dimension words). The #193/#194 protocol needs a text-derived scale per view, so on this album the unchanged method can score **0/2 real fragments** — recorded as `not_measured`, not as abstain.

**H195 (new candidate, one only, no retuning):** keep the frozen #194 scorer (#193 `pair_score`/`decide`, dilation ±1 px = 0.1 m, floor 0.30, margin 0.10, `tall_cut` 2.0 m, res 0.1 m) and replace only the missing query scale with a **height fit per reference**: query scale = query drawn height (pt) / reference height (m), re-extracted per reference (protocol `H`). Bounds (all required, on the #194 arm): ≥1/2 real fragments correct; 0 wrong on the 2 real fragments; 0 wrong with the parent removed (absent-truth, 2 cases); 0 wrong on the 45 synthetic crops of the 5 full views under `H` and under the unchanged text-scale protocol `T`. Any failed bound on a finished, stable series refutes H195. Primary number: real-fragment correct / 2 (abstentions in the denominator), with abstain rate and answered precision separately.

- **Controls.** Synthetic crops (fractions 0.25/0.4/0.6 × positions 0/0.5/1, inherited `cases`) are scored with their own view excluded; Silikatny has no second scheme of the same side, so every crop is a **natural no-partner control** (any answer = wrong). Absent-truth on real fragments = injected (parent reference dropped). Mirror (left-right flip of the height-fitted fragment) = injected, diagnostic only (per-reference changed pixels and picks reported, not scored as accuracy). Positive trigger witness: p16 fragment 1 (expected correct). Paired arm: #193 radius ±2 px (0.2 m) on the identical protocol, report only; per-query changed score counts between arms, untouched queries `not_exercised`.
- **Pinned inputs.** #193 scorer blob `6eb056443925b5ef064575faf558143303530be2:docs/research/autoresearch-view-face-crossview/run.py` SHA-256 `047e48bf9e1dbc35ed8da088aee52620244ce9b5a033aa45e73dec1a11c40dbc` (runner refuses drift); #145 `word_center`/`segments`/`raster_view`/`cases` at `7f175843008e83a54b2216b2fab47d734dd05656`; PDF hash checked before and after; `uv.lock` hash in receipt.
- **Budget.** Three fresh pairs (each pair = both arms, both protocols, fresh PDF read); stop on a pair over 120 s or forecast `elapsed + 2 × 1.5 × pair > 420 s`. Incomplete series = inconclusive. Stability = byte-identical pair payloads + identical extraction parity across arms and pairs.
- **Forbidden.** Changing the floor/margin/radius after seeing scores, tuning boxes or bands after scoring, using titles as score features (titles only define the reference identity), reading scale from the fragment title «М 1:20», editing deliveries or predecessor paths, touching Sokolniki, promoting a 2D side to a physical wall.
- **Not measured.** 3D model / per-wall identity (this is view→reference-view only; A'-K/1-4' azimuths are #161's), ELV re-run of the height fit, DWG, customer-rejected packages, Sokolniki STOP 04.

```bash
git fetch origin research/autoresearch-standing-193
uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-silikatny-xfer/run.py tmp/ar195-fresh
```

## Round log and recommendation

Hypothesis **`inconclusive`** (run status: budget stop in both runs); review readiness is separate. Branch-only OBSERVE, no production change kept, no PR. Contract frozen at `45d06182576b617b9d46ebf72094c30a50a7865a`; measured runner `9dec4f325b915a332e71b13ea0f829ce8bb64021` (one pre-scoring fix: the exec'd #145 module needed `__file__`; the first launch `C:/x/ar195/run1` crashed before any score).

| Run | Pair walls (s) | Status | Pair payload SHA-256 |
| --- | --- | --- | --- |
| run2 | 84.344, 120.341 | `inconclusive_pair_timeout` (pair 2 > 120 s by 0.341 s) | `fe6bf777…1776` ×2 |
| run3 | 93.355, 95.024 | `inconclusive_forecast` (188.5 + 3 × 95.0 > 420) | `fe6bf777…1776` ×2 |

All four pairs are byte-identical (`fe6bf777568ebe1b3c78dd049047c76733743c21c541e7eb4b3a2562ce071776`); extraction parity identical across arms and pairs (`parity_ok` true). The frozen budget cannot hold three pairs at ≥ 84 s; the series was not shortened and the budget was not changed after scoring.

| #194 arm (±1 px), every measured pair | correct / wrong / abstain | absent-truth |
| --- | ---: | ---: |
| T real fragments (unchanged protocol) | not measured 2/2 (no text scale) | — |
| H real fragments (height fit) | **2 / 0 / 0** | 0 wrong / 2 abstain |
| T no-partner crops | 0 / 0 / 45 | — |
| H no-partner crops | 0 / 0 / 45 | — |
| H mirror (injected, diagnostic) | 2 answered = parent / 0 / 0 | 0 wrong / 2 abstain |

The #193 arm (±2 px, report only) gives the same outcomes except the stair mirror abstains; it has the same 2/2 real fragments, with smaller margins (0.118 / 0.109 vs 0.167 / 0.210). Score changes between arms: 94/94 scored queries exercised (380 changed reference scores), none `not_exercised`.

- **Saturation (main risk).** Best-reference scores: fragments 0.920 / 0.988, but non-parent references also score 0.66–0.85 (#194 arm), and every one of the 45 crops scores ≥ 0.30 (max 0.89). The 0.30 floor never acts on this album; only the 0.10 margin decides. Crop margin max 0.079 (H) / 0.066 (T): headroom 0.021. Cause: the dense cassette panel grid makes every scheme a near-universal line field.
- **Orientation.** Mirrored fragments still answer the parent (box bay is symmetric; the stair mirror margin 0.129). Same limit as #194: this cue does not confirm handedness or finish layout.
- **Scale cue.** Height fit used each reference's drawn height (13.86–13.96 m, ground line to parapet) against the fragment's drawn height (256.4–256.8 pt). It assumes a full-height fragment; both real fragments are full-height bays. A partial-height fragment is not measured.
- **Not measured:** finished 3-pair series, ELV re-run with the height fit, partial-height fragments, model/wall identity, DWG, customer-rejected packages, Sokolniki STOP 04.

Exact next command (completes the series under a budget frozen from these walls, e.g. 150 s/pair and 540 s total, frozen on a new card BEFORE launch):

```bash
uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-silikatny-xfer/run.py tmp/ar195-replay
```

[Receipt](autoresearch-view-face-silikatny-xfer/receipt.json) (run3) SHA-256 `5169ee9550d8e7234596d6a19266e49ad794d30d92f6d03aecde792c43631e6b` as written (CRLF; Git LF blob `1039253c3df1ac3e8218792236b6025668f980610e97acc43a4909a5d4780db5`); run2 receipt `c3c92cd2e82c64949b1c5c4c78d7622ce4d463208ff92f1c732406cf75e32566`. Runner SHA-256 `4f7512b878567c1b31e5250bda0d45afc57672997e0743f339018e56a612b7a2`, fixture `a379228e1d67790a9d5d3013d82a474835e3bdb32f55160252f2712ea04bdd8d`, `uv.lock` `ba1bb998b19d50e1a066042e6362a9ec581949f0fe928433af2008060df4d5ea`. Evidence `G:/Мой диск/AGR-evidence/195-view-face-silikatny-xfer/` (run2, run3, album PDF copy) + `SHA256SUMS.txt` `c6525edf94d305b46e1c046a9a06a9ed545fdddd63eed0565e2abaf4c39aeb6c`, 7/7 verified by readback; cloud sync not checked.

Next: (1) finish the series under a re-frozen budget (or make the #193 report-only arm optional to halve the pair); (2) a de-saturated score (minus per-query median over references, or grid-line suppression) to restore floor headroom on panel-grid albums, measured on ELV + Silikatny with 0 wrong; (3) Sokolniki STOP 04 only after #2001 closes.

Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --locked --extra pdf-review pytest -q -p no:cacheprovider docs/research/autoresearch-view-face-silikatny-xfer/test_run.py` — 4 passed. `bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — `repo_guards: GREEN`, 581 passed, 1 warning.

Full suite: deferred to merge batch (rule 68)
