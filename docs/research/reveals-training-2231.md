# Reveals & openings training cycle, phase B: DEV/HOLDOUT training loop (#2231)

Refs artsafro/AGR-DigitalTwin-pilot#2231. Phase A (#2230, PR #2234 + #2246): dataset `C:/x/train-reveals/`, metric
`docs/research/reveals-training-2230/reveals_metric.py` @ `4a3351c8` (frozen, unchanged here), split
`C:/x/train-reveals/SPLIT.json` (DEV 4: 63A, G22 k2, PSU275, AC09; HOLDOUT 3: 63C, Vyatskaya, ELV - not 6/4 as the
issue text assumed). Baseline = DEV median of 3 fresh-context runs per building (phase A report).

## Window mode per project [D456]

Artem 2026-12-03 «Иногда окна плейном, иногда окна геометрией»: no global answer to C35/C25. Per project the
window is either `plane` (one glass plane at reveal depth) or `geometry` (frame face, glass recessed behind it,
inner frame returns). The builder proposes it at Gate 1 with the ID scheme [D452]; Artem accepts.

The metric already scores each etalon in its own mode: reference openings and their depth come from the etalon, per
opening, so a geometry etalon is scored at its frame face + glass recess and a plane etalon at its reveal depth. No
metric change. Etalon depth (most common, m) from `sc2/*_self.json`:

| Etalon | Openings | Most common etalon depth | Mode read from the etalon |
|---|---|---|---|
| G22 k2 s2 v002 | 891 | 0.04 (639), 0.03 (225), 0.14 (18) | geometry: panes 30-40 mm behind the frame face |
| AC09 | 1 | 0.03 | geometry |
| PSU275 main | 80 | 0.04 (39), 0.06 (36) | geometry |
| 63A s2 v001 | 940 | 0.38 (338), 0.04 (223), 0.28 (139) | mixed: deep reveals + panes in frames |
| 63C s2 v001 | 836 | 0.11 (486), 0.82, 0.70 | plane at reveal depth (mostly) |
| Vyatskaya | 672 | 0.06 (556) | plane (glass in the Main mesh) |
| ELV | 8 | 0.10 (3) | plane |

## Round log

| Round | Failure class picked | ONE change | DEV runs | Result | Kept |
|---|---|---|---|---|---|
| 1 | wrong depth / missing sides on geometry-mode panes (G22 k2 864 of 891, AC09 1 of 1; baseline cards) | window mode per project [D456]: core `inset_glass_trim(glass_recess_m=)` + driver `glass_recess=` (glass set back, 4 inner returns welded to the ring; 0 = plane, unchanged) + trail Gate 1 proposes the mode (`routes/npm-oks.md` step 2, stop `S2-parts`) | pending (run cards on this branch) | pending | pending |

Core change RED: `c9df85b3` (collection error: `GLASS_RECESS_MAX_M` / `glass_recess` missing), fix on the next
commit; `tests/methods/test_windows_glass_recess_2231.py` (incl. a 200-opening seeded probe).

## PSU275 scope finding (round-1 observe)

Orchestrator 2026-12-03 11:50: the run prompt names the one building the etalon covers. Evidence that scope alone
does not explain the baseline 0: the baseline candidates already cover main building No 1 by bounding box
(r1 108.5 x 112.9 x 66.0 m, site frame X 142.3-250.8) against the etalon 116.8 x 113.2 x 66.1 m (centred frame), and
`baseline/psu275/diag_align.py` gives 0 / 80 for min-corner and centre translations too. The 8.3 m X difference and a
possible rotation (the source note says the S3 frame differs from Revit by an offset and possibly a rotation,
`docs/sources/psu275.md`) remain open; the round-1 PSU275 prompt names the building and its source box, and a PSU275
re-baseline with the same prompt runs on origin/main so the comparison stays like for like.

## Per-building before / after

| Building | Baseline median | Round 1 median |
|---|---|---|
| 63A | 1.000 | pending |
| G22 k2 | 0.000 | pending |
| PSU275 | 0.000 (re-baseline with the scoped prompt pending) | pending |
| AC09 | 0.000 | pending |
