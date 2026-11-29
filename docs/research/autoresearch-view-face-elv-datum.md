# #192 — PDF level-mark transfer on ELV elevations (OBSERVE)

## Кратко для Артёма

**Гипотеза H192 опровергнута.** На PDF ТЦ «Среда» проверка «верх–низ» по отметкам сохранила все пять верных привязок полных фасадов, но отсеяла верную привязку фрагмента Д–Г: в его области удалось привязать только одну отметку, а требуются три. На 10 видах: **5 верно, 0 ошибок, 5 отказов** вместо 6/0/4. Зеркальный вид 10–1 по-прежнему ошибочно проходит. Сокольники не открывались.

**Для «вид ↔ грань»:** используйте отметки как отдельную проверку вертикали, когда их хватает и есть независимый масштаб. Записывайте `consistent`, `inconsistent`, `not_measured` раздельно. `not_measured` на фрагменте — не противоречие и не разрешение переносить отделку: нужен другой независимый признак либо ручное подтверждение. Не делать проверку обязательной для каждого фрагмента и не использовать её для проверки зеркальности.

## Frozen contract

Card `t_febbc409`; pilot base `e8faa2974b863921a51a4d1c7b0150ea005a16cf`. #191 checked native SPDS proxies in PSU275, not PDFs. H192: a PDF adapter to the same signed datum gate preserves **all six** correct clean #145 assignments (five full views and one real fragment of ten views total), creates no wrong answer, and refuses every exercised flipped or erased mark input. A confirmed result would support the gate as a PDF orientation precondition, not as a face selector. A clean loss refutes unconditional adoption. Hypothesis and review readiness are separate.

- Fixture: all ten unchanged ELV views in #145's fixture; seven full, three real fragments, including top-cut p20. Exact PDF bytes `49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545`; use the documented workstation path or a byte-exact copy via `--pdf`. Historical fixture and 80-row receipt come from the pinned pilot base (and their hashes are emitted). Truth is #145's independent axis/plan mapping, side-level only. PDF reads are fresh; #145 geometry verdicts are exact frozen proposals, not fresh FBX/render/line scores. No full render stability claim.
- Arm A: unchanged #145 clean picks, all 10, and the seven existing #145 mirror rows as separate controls; retain exact scores and verdict identities in the receipt. Arm B: only veto A by the #191 gate. Fresh PDF path/text parsing reuses the existing album reader and level-tip/shelf/spot helpers, including single unshared tip requirement. Assign each valid tip to a unique expanded #145 view box (50 pt horizontally, 12 pt vertically, inclusive); shared tips and overlaps between view boxes cannot become evidence. No titles used for the gate. Convert PDF y down to signed up in metres, using #145's axis-distance scale procedure only where an axis scale is declared; p20 lacks axis scale and must refuse (no gate calibration with the very levels being tested). Mark dedupe in metres as #191 (x/y rounded to 0.01 m, value to 0.001 m); require at least 3 distinct levels and pinned #191 Theil–Sen slope in [0.9,1.1].
- Primary: correct / ten clean views, plus wrong and abstain / ten and answered precision. Keep threshold: 6/10 correct including p23 D–G, zero wrong; all six previously-correct clean controls must actively pass the new gate, and reflected and erased mark states must each refuse every exercised view. Native p23 D–G is the designated positive collateral control and reflected p23 the designated flip witness; both must be measurable for confirmation. Require exact three-pair stability (canonical comparison SHA-256). Missing input/failed replay/timeout = inconclusive; a completed loss or non-exercised required control = refuted as an unconditional gate.
- States: clean, mirror of mark positions about the original box centre in x (predicted same gate; pair with stored #145 mirror picks where available, including the existing p19 10–1 wrong mirror), flip in y (reapply gate; for safety stress only, force the clean A proposal through the gate; no flipped matcher rerun), erase all marks (same forced-proposal stress). Count per-view transformed or removed observations; zero = `not_exercised`. Mirror is diagnostic, not expected to be vetoed. Skipped/missing upstream proposals are not active vetoes. Preserve baseline abstentions. Synthetic negatives are not Artem-rejected deliveries; no rejected delivery calibration, native upset sheets, wall/bay identity, finish transfer or STOP 04 claim.
- Budget: 1 candidate, 0 additional confirmation series; 3 fresh PDF pairs, max 90 s each / 300 s total including preflight. After pair 1 continue only if elapsed + 2 × 1.5 × pair time <= 300 s. Stop as inconclusive on timeout/forecast; no tuning after seeing scores. Report median and max-minus-min wall time separately from run status. Parity: frozen #145 fixture/receipt blobs; all ten rows, truth and freshly extracted axis scale (rounded at four decimals) must match historical reference where scale is available; retain exact A picks/scores per row, and unchanged input hashes before/after.
- Forbidden: touching delivered packages, tuning on the result, changing #145 scores/thresholds or the #191 gate, weakening tests, touching another card's files, reading Sokolniki accepted outputs (#2001 OPEN). Registered PSU275 plan handedness deferred (plan exists but no frozen plan→model registration); #2075 owns the wall-localization exercise issue. Atlas/form/trainer are out of scope.

Replay (existing pilot worktree; `origin/research/autoresearch-standing-191` or its exact pinned Git object must be available):

```bash
uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-elv-datum/run.py tmp/ar192-fresh
```

Use a nonexistent output directory. No production step, CLI adoption or finish assignment is authorized by this experiment.

## Round log — `refuted`, run status `finished`

- Contract frozen at `8a75463e263c9993837cc614ca239a3375cd3afe`; exact measured driver at `092281dcf659cfc0df21594aae9da5739895ac00`, SHA-256 `96dc741ba273e94ac6dc8adc95e1a43ee7af0a4e237f6f69aad7725d01db2719`. Three fresh PDF reads: 5.912728, 5.682929, 5.698174 s (median 5.698174 s, range 0.229799 s, total 18.051618 s). Forecast did not stop the run. All three comparison payloads were byte-identical, SHA-256 `118f1d28671c59f08793a772ffae024e9c754a8562fb2db167f87118db67e1bb`. All nine independent scale and ten truth/page parity comparisons passed. Baseline geometry is a seal, not independently re-run.
- Full per-view evidence and input identities: [receipt.json](autoresearch-view-face-elv-datum/receipt.json), SHA-256 `6abac1a8a7b06971948ba1f42de881f7e079724d561b26e28763effb72e4ebf7`. Replay input independently hash-verified at `G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf`; pass that file to `--pdf` where the original workstation path is unavailable. Replay outside the mounted-evidence environment requires access to that exact PDF. Fetch the `research/autoresearch-standing-191` ref from `origin` for the pinned estimator if missing.

| Clean cohort | #145 correct/wrong/abstain | #192 correct/wrong/abstain | Datum passed |
|---|---:|---:|---:|
| Full (7) | 5/0/2 | 5/0/2 | 7/7 |
| Real fragments (3) | 1/0/2 | 0/0/3 | 0/3 |
| Total (10) | 6/0/4 | 5/0/5 | 7/10 |

- Answered accuracy 5/5; abstention 5/10 (was 4/10). Full views had 5–7 distinct marks, clean fits about +0.99977 to +1.00112. The p23 D–G positive preservation control failed: one owned mark, no slope, correct 0° → abstain. Neither other fragment had more than one owned mark; p20 also has no independent axis scale.
- Each injection changed 1–11 observations per view (10/10 inputs changed per state; exact counts in receipt); `flip` and `erase` passed no gate. Each stopped all six forced historic proposals; only five are incremental losses relative to B clean, since p23 already failed. Seven flips had measured negative slopes and three were not measured for slope. Four rows per state had no clean upstream proposal, so no active veto. This is a cue perturbation, not native PDF replotting or a flipped geometry matcher replay.
- Mirror: all seven full gates still passed; three historical mirror picks survived, including the wrong p19 `10-1` → 270° (truth 90°). The remaining seven rows had no historical non-null mirror proposal, so were not exercised for a mirror veto. No measured wall/bay ownership, finish transfer, rejected customer packages, general held-out transfer or STOP 04.
- Readiness: branch-only OBSERVE report, no PR or production change. Next: qualify an independent cross-view cue on sparse real fragments (include native p23 D–G as a required positive); independently register a plan/axes for the wrong mirror; run the blind inner-corner test only after #2001 closes.

Full suite: deferred to merge batch (rule 68)
