# #193 — cross-view localisation: fragment -> full elevation of the same album (ELV, OBSERVE)

## Кратко для Артёма

**Гипотеза H193 опровергнута** (по одному обязательному пункту), но получен самый безопасный результат серии.
Идея: неподписанный фрагмент ищется не в 3D-модели, а внутри полных фасадов того же альбома (они уже привязаны по
названиям/осям) — линии чертежа против линий чертежа. ТЦ «Среда» (ЭЛВ), 3 свежих прогона, байт-в-байт одинаково.

- Синтетические обрезки (63, поиск в ДРУГИХ фасадах): **29 верно, 0 ошибок, 34 отказа** (метод #145 по модели:
  15 верно, 13 ошибок). Верная сторона на 1-м месте в 49 из 54 обрезков, у которых в альбоме есть парный вид.
- **Контроль «верной стороны нет среди фасадов» (это и есть случай внутреннего угла Сокольников): 0 ошибок из 66** —
  метод отказывается, а не угадывает. 9 обрезков фасада А-И (у него нет пары) — тоже все отказы.
- Реальные фрагменты 1:100: верная сторона на 1-м месте в 2 из 2 (Д-Г: 0,991 против 0,895; 8-9: 0,961 против 0,907),
  и Д-Г находится в ОБОИХ листах (p18 и p21) в одном и том же месте (17,4 м от левого края). Но отрыв 0,097 и 0,053 —
  ниже замороженного порога 0,10, поэтому оба отказа; обязательное «Д-Г верно» не выполнено → H193 опровергнута.
  Фрагмент 1:20/1:33 с обрезанным верхом — отказ (как ожидалось).
- Вариант B (масштаб без подписей осей, перебор стандартных масштабов) — непригоден: при 1:10 фрагмент становится
  крошечным и «совпадает» везде (оценка 1,0 на всех сторонах) → всегда отказ. Нужен нижний предел размера.

**Рекомендация для шага OKS «view<->face map sheet» (не реализован, OBSERVE):** порядок — (1) оси/ключевой план/название;
(2) для неподписанного фрагмента — поиск внутри уже привязанных полных фасадов альбома (этот метод): при отрыве >= 0,10
отвечать, иначе вопрос Артёму с двумя лучшими сторонами и местом на фасаде; если фрагмент нигде не найден — это
признак «стена не видна на главных фасадах» (внутренний угол) → всегда вопрос. Оценка насыщается (0,85–0,99 у всех
сторон) — следующий раунд: заморозить более строгую версию (без допуска 0,2 м или с вычитанием «случайного» уровня) и
проверить, что Д-Г проходит, не теряя 0 ошибок. Сокольники не открывались (#2001 открыт).

## Frozen contract (committed before any scoring)

Card `t_bd7320e2`, branch `research/autoresearch-standing-193`, pilot base `e8faa2974b863921a51a4d1c7b0150ea005a16cf`.
Focus 0 (Artem 2026-11-27 ~15:05). #2001 is OPEN: Sokolniki is held out and is not opened.

**Why this target.** #145-#192 matched views to the *model* (mesh edges, finish types, ElementIds, boxes, datum).
Real fragments stayed the weak spot: #145 B answered 1/3 (p23 D-G), #192's datum gate lost even that. Never measured
(backlog grep): matching a fragment against the album's own FULL elevations in drawing space. In the operational
situation (Sokolniki STOP 04) the main elevations are already tied to faces by their titles/axes; an untitled
fragment drawn by the same author in the same line language may be found inside one of them and inherit its face.
The density attractor of #145 (Revit curtain-wall edge field) does not exist in drawing-vs-drawing space.
The danger is the inner-corner case: a fragment of a wall that appears in NO main elevation. So the main safety
control is **absent truth**: the same query with every reference of its true side removed must abstain.

**H193:** variant A below gives, on ELV, p23 D-G correct, zero wrong answers on all clean queries and on all
absent-truth controls, and at least 16/63 synthetic crops correct (#145 B frozen: 15/63 with 13 wrong).
Refuted if any bound is missed on a finished stable run.

- **Inputs (fresh read per pair):** ELV booklet PDF SHA-256 `49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545`
  (owner path in #145 fixture, or the byte-identical copy `G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf`
  via `--pdf`). #145 `run.py` and `fixture.json` are loaded from git object `7f175843008e83a54b2216b2fab47d734dd05656`
  (blob hashes printed in the receipt); its `segments`, `raster_view`, `scale_pt_per_m`, `cases` and the tall-span
  cut are reused verbatim. No FBX, no Blender, no model.
- **References:** the 7 full views (#145 boxes, label scale, tall-span raster at 0.1 m/px), each labelled with its
  #145 `gt_az` - a stand-in for the title/axis assignment of main elevations that the operational step already has.
- **Queries (clean):** 3 real fragments (p23 D-G az 0, p24 8-9 az 270, p20 9-10 az 270 top-cut 1:33) against all 7
  references; 63 synthetic crops (#145 scheme, 9 per full view) against the 6 OTHER full views (leave-one-view-out).
  Natural partner availability: p18/p21 I-A pair (az 0), p18 1-10/p21 1-12 pair (az 270), 10-1/6-1 (az 90, 6-1 is a
  sub-span); A-I (az 180) has no partner, so its 9 crops are natural absent-truth and must abstain.
- **Absent-truth controls (injected):** every clean query again with all references of its true side removed
  (3 + 63). Any answer is wrong. **Mirror** of the 3 real fragments: reported only (side-level answer of a mirrored
  fragment is undefined; changed-pixel count, `not_exercised` if 0).
- **Score (frozen):** Q = query mask, V = reference mask, dil = 5x5 square dilation (0.2 m). For every translation
  (full 2D FFT correlation, integer px, rounded): f = |Q and dil(V)| / |Q|, r = |dil(Q) and V| / |V inside Q's window|,
  s = 2fr/(f+r) (0 if either is 0 or the window holds < 20 reference px). Reference score = max over translations;
  side score S(az) = max over that side's references (0 when none). Decide = #140 frozen rule: best side if
  S >= 0.30 and S - (best other side) >= 0.10, else abstain.
- **Variant A:** query scale from #145 axis labels (as #145). **Variant B (label-free scale, reported separately,
  same bounds on real fragments + their absent-truth controls only):** the query segments are re-rasterised at each
  nominal scale pt/m = 2834.645669/N, N in {10,20,25,50,75,100,150,200,250,300,400,500}; per side keep the best
  scale; ties -> smaller N. Crops are not run in B (they inherit the reference scale by construction).
- **Witnesses / controls:** positive trigger witness = p23 D-G (must be correct); accepted control on which the rule
  fires = crops of p18 I-A finding p21 I-A; perturbations = absent-truth (expected: all abstain) and mirror
  (reported). Real negatives from rejected customer packages: none exist for this question - not measured.
- **Primary number:** correct / wrong / abstain per group (real fragments, crops, absent-truth fragments, absent-truth
  crops, mirror) and answered precision. Safety = wrong count.
- **Repeatability / budget:** 1 frozen candidate (A) + 1 reported diagnostic (B), 0 confirmation series beyond the
  3 fresh pairs (each a new PDF open/parse + scoring), pair outputs must be byte-identical (content SHA-256). Budget
  120 s per pair, 420 s total; after pair 1 continue only if elapsed + 2 x 1.5 x pair <= 420 s, otherwise stop as
  `inconclusive` with the replay command. Wall time and run status are reported separately.
- **Parity:** label scales (pt/m, 4 decimals), widths and segment counts of all 10 views must equal the #145 receipt
  rows; inputs re-hashed after the run.
- **Forbidden:** changing thresholds, dilation, boxes, scale set or the rule after the first score; tuning on the
  result; editing deliveries, #145 files or other cards' files; opening Sokolniki outputs (#2001 OPEN); deselecting
  tests; presenting synthetic crops or absent-truth injections as real views.
- **Not measured by design:** within-face localisation as a scored quantity (best offset is recorded only), raster
  PDFs, DWG, other albums, finish-callout transfer, STOP 04.

Replay (pilot worktree):

```bash
uv run --offline --extra pdf-review python docs/research/autoresearch-view-face-crossview/run.py tmp/ar193-fresh [--pdf <copy>]
```

## Round log

**Hypothesis result: H193 `refuted`** (p23 D-G abstained, margin 0.096586 < 0.10). Run status: `finished`,
3/3 pairs byte-identical, parity exact. Review readiness is separate (branch-only OBSERVE report, no PR).

- Contract frozen at `3c77cf06ca254ee2a32a27e77b24f1fb74b9ee38`; measured driver at
  `ff620e815c0c2c1f1b27ab52deb6759093e5ff17`, `run.py` SHA-256 `047e48bf9e1dbc35ed8da088aee52620244ce9b5a033aa45e73dec1a11c40dbc`.
  Run `C:/x/ev_t_bd7320e2/run1`: pair wall 79.049 / 78.090 / 78.250 s (median 78.250 s, range 0.959 s; total
  235.624 s incl. staging). Forecast after pair 1 (79 + 2 x 1.5 x 79 = 316 s <= 420 s) did not stop the run. Pair
  content SHA-256 `3ded90df0e0f879302d7ec1092e33341b1158326de29a5ea382c022a61c09545` (x3). Parity vs the #145 receipt:
  pt/m, width and segment count equal on 10/10 views. PDF re-hashed after the run: unchanged.
- Receipt: [receipt.json](autoresearch-view-face-crossview/receipt.json), Git LF SHA-256
  `bd286e4f0147728895b7199769ede030c700ae3a8319fab8ceb7c3554259df21` (evidence copy, CRLF as written:
  `e7c0b792ebc432c3c9445648e0d95063c5e9e23fd91431d5ae6438d8f19adfaa`). Evidence copy (receipt, pair JSONs, staged #145
  `run.py`): `G:/Мой диск/AGR-evidence/193-view-face-crossview/` + `SHA256SUMS.txt`
  `b8abdf8749bc5e6a53245eb70bcfb701bbd7ebb506f7b4d90951e56d48d55b03` (5 files). The PDF is at
  `G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf` (hash-checked by the runner).

| Group (variant A) | correct / wrong / abstain | absent-truth wrong / abstain | Bound | Outcome |
|---|---:|---:|---|---|
| Real fragments 1:100 (p23 D-G, p24 8-9) | 0 / 0 / 2 | 0 / 2 | p23 correct | **missed** |
| Real top-cut fragment (p20 9-10) | 0 / 0 / 1 | 0 / 1 | reported | expected abstain |
| Synthetic crops, leave-one-view-out (63) | 29 / 0 / 34 | 0 / 63 | >= 16 correct, 0 wrong | met |
| Mirror of real fragments (3, exercised) | 0 / 0 / 3 | 0 / 3 | reported | - |
| Variant B, real fragments (3) | 0 / 0 / 3 | 0 / 3 | p23 correct | missed (degenerate) |

Per-view facts (receipt rows):
- p23 D-G (az 0): side scores 0 0.991 / 270 0.895 / 90 0.882 / 180 0.856; p18 I-A 0.991 and p21 I-A 0.990 at the same
  column offset 174 px (17.4 m) - consistent cross-sheet location. p24 8-9 (az 270): 0.961 vs 0.907 (az 90), margin
  0.053. Both true sides rank 1. p20 top-cut: all sides 0.998-1.000 (small sparse query saturates).
- Crops by source: 1-10 8/9 and 1-12 8/9 correct, I-A 5/9 each, 10-1 2/9, 6-1 1/9, A-I 0/9 (no partner: 9/9 abstain,
  as required). True side rank 1 on 49/54 crops that have a partner (diagnostic, not a bound).
- Absent-truth (66 A queries): 0 answered. Best remaining-side scores reach 0.92 (A-I crops) and 1.0 (p20), but the
  margin rule refuses because several remaining sides are equally high.
- Variant B: the smallest nominal scale (1:10) shrinks every query to a few px, scores 1.0 on all sides, tie -> 1:10
  wins, margin 0 -> always abstain. Design flaw of B (no minimum query size), not a property of the cue.
- Diagnosis: with 0.2 m tolerance on dense line rasters the harmonic score saturates (0.78-0.99 on all sides);
  safety comes from the margin, discrimination is compressed. A post-hoc lower threshold would answer p23/p24 but
  is NOT a keep (tuning on the result).

Clean vs injected vs not measured:
- Measured clean: 3 real fragments, 63 synthetic crops (synthetic, labelled), all on ELV only.
- Injected: 66 absent-truth (A) + 3 (B), 3 mirrors (changed pixels > 0 on all 3).
- **Not measured:** other albums (KPP1/AC08/OBR22/G22/Vatutino), real inner-corner walls missing from all main
  elevations (simulated only by absent-truth), raster PDFs/DWG, within-face localisation as a scored quantity,
  finish-callout transfer, STOP 04, Sokolniki (held out, #2001 OPEN). No rejected customer package exists for this
  question.

Next (appended to the backlog): (1) frozen de-saturated variant (tolerance 0.1 m or score minus per-query median over
all references) on the same fixture: p23 D-G must answer, 0 wrong on clean + absent-truth; (2) transfer of the
cross-view cue to a second album with real untitled fragments (Silikatny / Olimpijsky); (3) blind Sokolniki STOP 04
only after #2001 closes.

## Checks

Affected tests: `env -u PYTEST_ADDOPTS uv run --offline --extra pdf-review pytest -q -p no:cacheprovider --basetemp C:/x/pt_t_bd7320e2 docs/research/autoresearch-view-face-crossview/test_run.py` - 4 passed.
`bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` - GREEN (581 passed).
No product code changed.

Full suite: deferred to merge batch (rule 68)
