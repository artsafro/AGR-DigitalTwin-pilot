# #191 — PSU275 native datum gate on the axis-bounded line matcher (OBSERVE)

## Кратко для Артёма

Отметки уровней на фасадах (символы СПДС «+32,200», «0,000» и т. п.) дают независимую проверку «верх/низ» каждого вида. На всех **4 из 4** фасадах ПСУ‑275 их хватает (27–47 разных отметок на вид), и наклон «значение отметки ↔ высота на листе» равен **+1,000**. У перевёрнутого вида он **−1,000**. Добавленная к сравнению линий из #190 эта проверка закрыла утечку: перевёрнутый «Г‑А», на который #190 уверенно отвечал «90°», теперь даёт отказ. Обе верные привязки сохранены. Итог: **2 верно, 0 ошибок, 2 отказа на исходных видах; 0 из 8 подмен приняты**, три прогона одинаковы. **H191 подтверждена.**

Ограничения:
- Проверка отметок не отличает зеркальный вид от исходного. Поэтому силуэт крыши (вариант A) по‑прежнему принимает 4 зеркала. Для зеркал нужна проверка порядка осей по плану, это следующий шаг.
- Перевёрнутых листов в реальных альбомах почти не бывает, это синтетическая подмена.
- Привязка неподписанных частичных видов к конкретной стене здесь не измерялась.
- Сокольники не открывались: #2001 открыт.

Рекомендация для шага «лист вид↔фасад»: проверку по отметкам уровней сделать обязательной там, где на виде ≥3 отметок. Без неё ответ не выдаётся.

## Frozen contract (committed before any measurement)

H191: gating the unchanged #190 bounded line matcher (arm B) with a native datum cue — the
Theil–Sen slope of level-mark value against sheet y, read from `СПДС_СИМВОЛЫ` level symbols in
each sheet ROI — refuses the #190 leak (vertically flipped `Г-А` answered 90°) while keeping both
clean B positives (`А-Г` → 0°, `9-1'` → 90°). Primary number: arm B+datum clean correct / 4
admitted views, together with wrong, abstain and the answered count on the 8 exercised
mirror/flip negatives. Confirmed iff B+datum clean correct ≥ 2, wrong = 0, injected answered = 0
with all 8 injections exercised, all four clean datum fits evaluated, and three identical pairs.
Otherwise refuted (or inconclusive on a run-status stop).

- Fixture: the same four titles-masked PSU275 full elevations and frozen azimuth truth as #187–#190
  (`1'-9`→270, `Г-А`→180, `А-Г`→0, `9-1'`→90; only `1'-9` independently corroborated in #187).
  Inputs pinned through #190 (`research/autoresearch-standing-190@0c642cfe075695c275240eb1070b7099b96c59b8`,
  driver SHA-256 `7c579f6bfd8308658262281948757fd06846ee43f21db75d515828c559290a28`), which pins the
  #189 receipt (DXF/FBX/Blender/lock/scorer hashes) and the #188 driver. Inputs live on the mounted
  evidence drive `G:/Мой диск/AGR-evidence/187-view-face-psu275/` (manifest
  `dd473b1fdc2ad249c99ae72a050e62b9e4f541571c36b2dfa573b5f6a2442fa3`); originals untouched.
- Qualification (read-only probe before this contract, not scored): the repaired DXF carries
  `ACAD_PROXY_ENTITY` level symbols on layer `СПДС_СИМВОЛЫ` with level text (`+32,200`, `0,000`,
  `-0,150` …) inside the four ROIs; on `9-1'` the value-vs-y relation is visibly 1:1
  (`0,000` at y≈−334.2 m, `+56,200` at y≈−278.0 m). Some symbols sit outside the axis crop
  (e.g. x≈2671/2795 on `9-1'`), so the gate reads the sheet ROI, not the crop.
- Candidate (title-blind, no truth/score access): per view, ROI = #190's sheet ROI (`1'-9` left edge
  2240 m, others #188 seams), y ∈ [−345, −258] m. Marks = `ACAD_PROXY_ENTITY` on layer
  `СПДС_СИМВОЛЫ` whose virtual entities contain exactly one `TEXT` matching
  `^[+\-±]?\d{1,3}[.,]\d{3}$`; position = that TEXT insert (m), value = parsed level (m);
  deduplicate on (value, x, y) rounded to 0.01 m. Injections receive the same geometric operation as
  the raster: mirror x' = left + right − x, flip y' = (−345) + (−258) − y. Gate passes iff ≥ 3
  distinct values and the Theil–Sen slope (median of pairwise Δvalue/Δy over pairs with distinct y)
  lies in [0.9, 1.1]. B+datum answer = #190 bounded B answer if the gate passes, else abstain.
  Secondary: A+datum the same way (expected: does not fix the 4 accepted A mirrors, the datum is
  mirror-invariant — published as a bound, not as a success).
- Parity: each pair runs #190 `measure` unmodified (pinned blob) on a fresh Blender readback and DXF
  read; its `comparison-<pair>.json` SHA-256 must equal #190's
  `56432107730c3a2bca1869090566657ea0b844b4c0137a77e529b02a16b35a0e`, and #190's own #189 coarse
  parity check runs inside it. The datum is read from a separate fresh DXF read in the same pair.
  Three pairs; datum JSON must be identical across pairs. Median and max−min wall time recorded,
  #190 measure and datum times separately.
- Positive trigger witness: flipped `Г-А` (B answered 90° in #190) must abstain. Accepted control on
  which the rule fires: the four clean views — the gate is evaluated (not skipped) on each and must
  pass on `А-Г` and `9-1'` to preserve their correct B answers. Representative perturbations: the
  8 #190 mirror/flip injections, each recorded with changed pixel counts; expected direction:
  flip slope ≈ −1 (gate fails), mirror slope unchanged (gate passes, B outcome unchanged).
  Clean views where B already abstains (`1'-9`, `Г-А`) are labelled `not_exercised` for
  preservation. No Artem-rejected PSU275 package exists, so “rejected scores worse” is not measured.
- Budget: one candidate series, 0 extra confirmation rounds, 3 fresh pairs, 1200 s per pair,
  3600 s total incl. input checks. Historical #190 pair ≈ 285 s + one extra DXF read (≈ 60 s).
  After pair 1 continue only if elapsed + 2 × 1.5 × pair1 ≤ 3600 s; otherwise `budget_stop` →
  inconclusive with the exact replay command. No retry, tuning or threshold change after pair 1.
- Forbidden: changing #188/#189/#190 code, thresholds (0.10/0.30, slack 6), layers or Blender
  command; editing customer assets or delivered packages; touching other cards' files; opening
  Sokolniki accepted outputs while #2001 is open. #2075/atlas/form/trainer separate.
- Not measured by design: real untitled partial views, wall/bay identity and finish transfer,
  handedness of mirrors (datum is mirror-invariant), rejected customer packages, STOP 04.

Replay (Windows pilot host, mounted #187 evidence; fetch `research/autoresearch-standing-139`,
`-140`, `-188`, `-189`, `-190` from `origin`):

```bash
uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-psu275-datum/run.py tmp/ar191-fresh
```

Use a nonexistent output directory. No production deployment or automatic finish transfer.

## Round log — `confirmed`, run status `finished`

- Contract frozen and pushed at `3a7c29b6b0f25fab443fc4af67f4262ff6ea299e` before any measurement; measured at that head, runner SHA-256 `72493ad712f86ed49963ff4ec833faa7d607da7d9902ed093a09cb9d8db360c7`. One series, no retry, no threshold change.
- Three fresh pairs: 295.958 / 293.459 / 293.570 s (median 293.570 s, spread 2.499 s, total 884.559 s incl. preflight). Per pair, #190 `measure` took 283.542 / 281.034 / 281.088 s; the datum read and gate took 11.169 / 11.115 / 11.153 s. Pair-1 forecast fit (no budget stop).
- Parity: every pair's #190 `comparison-<pair>.json` = `56432107730c3a2bca1869090566657ea0b844b4c0137a77e529b02a16b35a0e`, exactly #190's. #190's internal #189 coarse parity, the native-readback and segment-census checks, and all input/Blender/lock/scorer hash preflights passed before and after the series. Datum JSON identical in 3/3 pairs (`86e71f19bba1a04012cd47780362cf205a53146dfaaddcbb9285d4efb7dd7268`).
- Receipt: `docs/research/autoresearch-view-face-psu275-datum/receipt.json`, SHA-256 `540cba5790fc77afec2c9c61468a9b94bde9a75dcada05123c9b1822c5113571`. Sealed evidence: `G:/Мой диск/AGR-evidence/191-view-face-psu275-datum/` + `SHA256SUMS.txt` (25 files, `aeceb8f893a90da70ddc32bea8fe4eb343795f26f9937927744018621c8fa556`). It holds the pair/comparison/datum/timing JSON, the native logs, the pinned #190 driver copy and the run log. The DXF/FBX inputs stay in the #187 evidence.

| View / truth | Level marks (distinct) | Slope clean / mirror / flip | Gate clean / mirror / flip | B bounded (#190) clean / mirror / flip | B+datum clean / mirror / flip |
|---|---:|---|---|---|---|
| `1'-9` / 270 | 61 (41) | +1.000 / +1.000 / −1.000 | pass / pass / fail | abstain / abstain / abstain | abstain / abstain / abstain |
| `Г-А` / 180 | 56 (47) | +1.000 / +1.000 / −1.000 | pass / pass / fail | abstain / abstain / **90** | abstain / abstain / **abstain** |
| `А-Г` / 0 | 45 (27) | +1.000 / +1.000 / −1.000 | pass / pass / fail | 0 / abstain / abstain | 0 / abstain / abstain |
| `9-1'` / 90 | 64 (41) | +1.000 / +1.000 / −1.000 | pass / pass / fail | 90 / abstain / abstain | 90 / abstain / abstain |

- Primary (B+datum): clean correct/wrong/abstain **2/0/2** (answered accuracy 2/2, abstention 50%); injected answered **0/8**, refused 8/8, not_exercised 0. #190 B was 2/0/2 with 1/8 answered. Positive trigger witness (flipped `Г-А`) fired: answered → abstain. Accepted control: the gate was evaluated and passed on all 4 clean views. Preserved correct answers `А-Г`, `9-1'` = true. `1'-9` and `Г-А` = `not_exercised` (B already abstained).
- Secondary A+datum: clean 4/0/0, injected answered **4/8** (unchanged from #190). All four answered injections are mirrors, and the datum slope is mirror-invariant by construction. The 4 A flips were already refused upstream. A remains unshippable.
- Not measured: absent-datum views (all 4 had ≥27 distinct marks), real untitled partial views, wall/bay identity and finish transfer, mirror handedness, Artem-rejected packages, STOP 04 (Sokolniki held out, #2001 OPEN).

## Recommendation and next measurements

For the shared OKS step 'view<->face map sheet': record per view `datum: pass | fail | absent` from native level symbols (≥3 distinct values, Theil–Sen slope 0.9–1.1) as a required orientation precondition. `fail` or `absent` → do not answer, show candidates and ask. It is cheap (≈11 s per sheet, one DXF read) and independent of titles and axes. It does not authorize finish transfer on its own: handedness (mirrors) and wall/interval identity remain open. Next: (1) registered plan/axis order as a handedness check on the 4 accepted A mirrors (#190 next (2)); (2) datum recall on sheets without SPDS proxies (PDF/plain TEXT level marks, e.g. KPP1/ELV PDFs) before relying on the gate elsewhere; (3) blind real inner-corner transfer only after #2001 closes.

Review readiness: branch-only OBSERVE evidence, no production change. Affected tests: `docs/research/autoresearch-view-face-psu275-datum/test_datum_r191.py` 3 failed before implementation (RED), 3 passed after. Full suite: deferred to merge batch (rule 68).
