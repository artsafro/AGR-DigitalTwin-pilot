# #194 — Cross-view matching with tighter line tolerance (OBSERVE)

## Кратко для Артёма

**H194 подтверждена на ELV:** допуск 0,1 м вместо 0,2 м дал 46/66 верных назначений вместо 29/66, без ошибок. Реальных фрагментов сопоставлено 1/3 вместо 0/3: p23 Д–Г найден на обоих полных фасадах на отметке 17,3 м от левого края. При исключении верной стороны — ни одного ответа. Но зеркальный Д–Г тоже получил уверенный ответ на ту же сторону: **перенос отделки по этому результату небезопасен**.

Для `view<->face map sheet` рекомендую использовать сравнение линий как подсказку: показать кандидатов, отрыв и место на опорных листах, но не переносить отделку без независимой проверки ориентации и физической стены (например, по зарегистрированному плану и порядку осей). При недостатке подтверждения — вопрос, не угадывание. Команду и OKS-маршрут не менял. Сокольники не открывал: #2001 открыт, STOP 04 не проверен.

## Frozen contract

`research/autoresearch-standing-194`, card `t_1951bd3f`, base `e8faa2974b863921a51a4d1c7b0150ea005a16cf`. #2001 is OPEN; no Sokolniki data or accepted outputs may be opened. Continue #193 (not #2075's different wall exercise, the atlas fallback, closed form research or parked trainer work). Readiness checkpoint: `2026-11-29_0842`.

**H194:** On the same ELV album and ground truth, reducing the square dilation in #193 A from ±2 px (0.2 m) to ±1 px (0.1 m) should reduce spurious line matches enough to recover p23 D–G without permitting wrong assignments. Primary metric is correct assignments / 66 known-answer clean queries (abstentions stay in denominator), with abstain rate and answered precision reported separately. Required: candidate p23 correct; quota ≥29/63 correct synthetic crops; no wrong on 66 clean or 66 absent-truth cases; p20 top-cut abstains. Any failed bound on a finished stable series refutes H194. This is a development-album test, not independent transfer.

- **Pinned inputs:** Git `6eb056443925b5ef064575faf558143303530be2` for #193 `run.py`, published `receipt.json` and historical tests (`docs/research/autoresearch-view-face-crossview/`); #145 `run.py` and `fixture.json` at `7f175843008e83a54b2216b2fab47d734dd05656` (`docs/research/autoresearch-view-face-elv/`); `uv.lock` at the base above; ELV PDF `G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf`, SHA-256 `49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545`. Replay uses the committed #194 driver; it emits blob digests and refuses PDF or lock drift.
- **Scope and parity:** reproduce all 69 #193 A rows exactly (3 real, 63 synthetic, 3 mirrored real) plus 10 extraction rows each pair. Compare baseline and candidate on the same boxes, queries, reference pool, raster resolution, translations, score floor 0.30, margin 0.10 and absent-truth removal. Require identical view IDs, labels, extracted statistics and non-score row metadata. #193 B's nominal-scale search is intentionally OUT OF SCOPE; not a test deselection (historical unit tests run unchanged).
- **Native witnesses:** p23 D–G (baseline abstains, expected correct); active accepted control: the exact baseline-correct p18 I–A crops (must retain at least one); p20 top-cut (must abstain). Zero errors required with correct-side references removed (expected all abstain, including the natural no-partner controls). Real-fragment mirror is injected and diagnostic only: report per-query pixel changes and picks, not mirror side accuracy. Count per-input changed reference scores, changed winning offsets and dropped references; no-op states are `not_exercised` for that comparison. Customer-rejected packages and real missing-wall views not available in this protocol: not measured; an injected absent-truth control is not a customer rejection.
- **Budget:** one new tolerance candidate, no retuning, no separate confirmation series; three fresh PDF readbacks in each arm, sequentially paired. Stop on parity failure, over 150 s for a completed pair, or forecast after pair 1 `elapsed + 2 * 1.5 * pair1 > 540 s` (total limit 540 s). Incomplete series is inconclusive. Report median and range of paired wall times and exact paired metric spread, content hashes and run status separately.
- **Forbidden:** changing decision cutoffs, filtering difficult rows, using titles as score features (the inherited metric scale remains label/axis-calibrated), editing deliveries or predecessor paths, touching Sokolniki or promoting a 2D side to physical wall/bay identity. Not measured: second album, independent hand/pose cue, native 3D renderer, automatic finish transfer and STOP 04.

```bash
git fetch origin research/autoresearch-standing-193
uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-crossview-radius/run.py tmp/ar194-fresh
```

## Round log and recommendation

Hypothesis `confirmed` on the frozen development fixture only. Run `finished`; branch-only OBSERVE, no production change kept and no PR. Contract `2a322e2313e562d42a095a6edd6f3444d16c4325`, measured driver `e514d19af2f0f5a87bf7b8867202da5eca5c47a4`. Three fresh pairs (six PDF reads), exact baseline parity on 69/69 score rows and 10/10 extraction rows on each pair; three byte-identical paired payloads. Wall 88.410 / 83.424 / 83.067 s; median 83.424 s, range 5.343 s, total 255.516 s. First-pair forecast allowed continuation; a replay exceeding the contract budget is inconclusive. The paired gain is +17 correct / 66 on each pair (range 0).

| Query group | Baseline correct / wrong / abstain | Candidate correct / wrong / abstain |
| --- | ---: | ---: |
| Clean real fragments | 0 / 0 / 3 | 1 / 0 / 2 |
| Synthetic crops | 29 / 0 / 34 | 45 / 0 / 18 |
| Total clean | 29 / 0 / 37 | 46 / 0 / 20 |

Clean accuracy 43.94% → 69.70%; abstain rate 56.06% → 30.30%; answered precision 29/29 → 46/46. All 29 correct crops survived, including all five historical p18 I–A positives; four more p18 I–A crops became correct. p23 D–G margin 0.096586 → 0.206265; p18 and p21 best horizontal offsets both 173 px. p24 8–9 stayed just below the unchanged margin (0.099609); p20 top-cut stayed abstained (0.007750).

- **Injected absent-truth:** zero answers from either arm over 57 exercised clean cases (54 removed one reference and 3 removed two). Nine naturally unpaired A–I crops removed nothing (`not_exercised`) and abstained in both arms. This is not calibration against a user-rejected delivery.
- **Injected mirror:** 7,954 / 5,346 / 564 changed pixels (p23 / p24 / p20). Candidate answered p23 at azimuth 0, margin 0.148052, versus 0/3 mirror answers from baseline. This is a pose-safety regression, not a scored side error; both orientations find the same horizontal position and would not distinguish a reflected finish layout. Do not authorize finish transfer from this cue alone.
- **Activation / parity:** reference scores changed on all 69 queries (420 score changes, 398 argmax offsets changed). Per-query counts and exact proposed scores are in `pair-*.json`. No-op removal rows are separately marked. The retained result is the measurement, not the candidate in production.
- **Not measured:** second album, independent registration/handedness, within-wall/bay truth, direct 3D readback, raster pages, DWG, customer-rejected packages, real absent-from-all-main-views walls, or Sokolniki STOP 04.

[Receipt](autoresearch-view-face-crossview-radius/receipt.json) SHA-256 `bdcad23d48e751b80ff8bd2384e09f6b51ac7d16aa790733629d77ce392bed7f`. Per-query data with identical SHA-256 `eb33b6e4a293371c737dd7e0f8333e2e5d95c9a9750ffadd1e0b0a70597389f5` for all three pairs. Mounted Drive location: `G:/Мой диск/AGR-evidence/194-view-face-crossview-radius/`; `SHA256SUMS.txt` SHA-256 `037fc7992717644e9d78576814f0f31c7f77eb1beb343083cb2576a2338856ad`, verified all four member hashes by readback; cloud sync not checked.

Next: (1) freeze a plan/axis-order corroboration check that preserves original p23 and refuses its mirror; (2) transfer to a second album with real untitled fragments, without retuning; (3) blind Sokolniki only after #2001 closes.

Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --locked --extra pdf-review pytest -q -p no:cacheprovider docs/research/autoresearch-view-face-crossview-radius/test_radius194.py tmp/ar194-historical-tests/test_run.py` — 6 passed (two RED before enabling the radius binding; historical `test_run.py` and adjacent `run.py` staged verbatim from the pinned #193 head). `bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — `repo_guards: GREEN`, 581 passed, 1 warning.

Full suite: deferred to merge batch (rule 68)
