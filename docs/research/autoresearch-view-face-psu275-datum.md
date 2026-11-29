# #191 — PSU275 native datum gate on the axis-bounded line matcher (OBSERVE)

## Кратко для Артёма

(заполняется после замера; см. «Round log»)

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

## Round log

(filled after the measurement)
