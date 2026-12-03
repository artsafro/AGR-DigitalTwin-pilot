# Reveals & openings training cycle, phase B: DEV/HOLDOUT training loop (#2231)

Refs artsafro/AGR-DigitalTwin-pilot#2231. Phase A (#2230, PR #2234 + #2246): dataset `C:/x/train-reveals/`, metric
the phase-A reveals metric @ `4a3351c8` (frozen, unchanged here), split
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
| 1 | wrong depth / missing sides on geometry-mode panes (G22 k2 864 of 891, AC09 1 of 1; baseline cards) | window mode per project [D456]: core `inset_glass_trim(glass_recess_m=)` + driver `glass_recess=` (glass set back, 4 inner returns welded to the ring; 0 = plane, unchanged) + trail Gate 1 proposes the mode (`routes/npm-oks.md` step 2, stop `S2-parts`) | 3 fresh runs per building @ `3896253e` (t_1b07085f, t_a90d2388, t_7a300609, t_92f34dd5) | G22 k2 0.000 -> 0.029 (depth fixed: wrong_depth 0, flush 0, closed_ok 891/891; sides_ok 27); AC09 0.000 -> 0.000 (depth ok 3/3, sides missing); **63A 1.000 -> 0.703 (regression: 276 narrow windows lose reveal sides; the runs dropped the job stage-2 hooks for the generic `inset-glass-trim` named by the new Gate 1 line)**; PSU275 0.000 -> 0.000 | **no** - 63A regressed |
| 2 | regression of round 1 (63A reveal sides covered by the generic trim ring) | round 1 + trail: a job with an accepted stage-2 window recipe (`jobs/<ID>/**/hooks/`) replays it; only a job without one uses the generic `inset-glass-trim glass_recess=` (`routes/npm-oks.md` step 2) | 3 fresh runs per building @ `122d6ae3` (t_6cdb2a03, t_052d293d, t_5f6281d0); PSU275 not re-run (pinned at 0 by the etalon frame, see below) | 63A 1.000 -> 1.000 (3/3 replay `jobs/POLY63-A/stage2-1619/hooks`); **G22 k2 0.000 -> 1.000** (891/891 x3, replay of `jobs/garibaldi22/body-training-1619/hooks` stage 2); AC09 0.000 -> 0.000 (no recipe in `jobs/TEC26-OKS`, generic path, sides missing); PSU275 0.000 (round 1 / re-baseline) | **yes** - DEV median 0.000 -> 0.500, no building below its baseline |
| 3 | OBSERVE only: the remaining DEV failures (AC09 sides, PSU275 through) | none - no trail/core-actionable class left under the frozen metric (see "Round 3 observe") | - | - | stop the loop, run HOLDOUT on round 2 |

Caveat on G22 k2 1.000 (t_052d293d): the accepted v002 was most likely built by the same stage-2 recipe the runs
replay (1729 objects in both), so 1.000 shows that the trail now makes a fresh agent find and replay a job's accepted
recipe; it does not show that the generic `inset-glass-trim glass_recess=` path generalises. AC09 (no recipe) is the
only DEV building on the generic path.

## Round 3 observe: why AC09 and PSU275 are not training signals under the frozen metric

AC09 (`round2/ac09/diag_sides.py`, `diag_faces.py`; side probes and faces in the etalon opening frame):
- The etalon's single detected opening is the **interior** face of window B: az 180 (normal -X) at x = +1.003 while
  the etalon's exterior walls are at x = +/-1.225 (wall 0.222 m); the "facade" at s = 0 is the interior wall face
  (the candidates label the same plane `INTERIOR`), the 0.034 m depth is interior wall face -> glass. The exterior
  side of the windows is not detected in the etalon at all.
- The etalon rect is the glass, which is larger than the frame's inner opening (glass behind the frame); the
  candidate's pane equals the ring inner opening, so the bottom/top side probes (4 cm inside the etalon rect,
  z 1.1906) start below the candidate's inner return (z 1.197) and miss. r1/r3 have no interior shell at all, so
  every side ray hits nothing.
- 3-4 `invented` recesses per run are the candidate's panel fields (0.0917 m behind the edging) on 4 facades; with
  them the best possible AC09 score is 1 / (1 + 4) = 0.2 whatever the windows do.
- A core change that fits this (an interior reveal cut at the source opening, glass larger than the ring) would be
  shaped by one interior-side etalon opening; the issue forbids special-casing and the metric is frozen. Reported to
  the metric owner (#2230): AC09 scores the interior side only.

PSU275: 0 / 80 `through` in 9 runs under every translation; only a ~90 deg rotation moves openings to closed. The
etalon fingerprint frame is the metric owner's open item (#2230); a rotation search would be a metric change.

Decision (round 3): the loop stops after round 2 (2 of 6 rounds; the DEV >= 0.95 stop is not reached). The two DEV
buildings below 0.95 fail for etalon-frame / detection reasons outside the trail; the 4 remaining rounds would only
fit them. HOLDOUT (63C, Vyatskaya, ELV) runs once on the round-2 head against a baseline on the merge base.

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

| Building | Baseline median | Round 1 median (discarded) | Round 2 median |
|---|---|---|---|
| 63A | 1.000 | 0.703 | 1.000 (1.000 x3) |
| G22 k2 | 0.000 | 0.029 | 1.000 (1.000 x3) |
| PSU275 | 0.000 (scoped re-baseline t_73179af7: 0.000 x3) | 0.000 | 0.000 (not re-run, frame) |
| AC09 | 0.000 | 0.000 | 0.000 (0.0 x3) |
| **DEV median** | **0.000** | 0.014 | **0.500** |

PSU275 frame (round 1 and the scoped re-baseline): translation-only `--align auto|min|centre` gives 0 / 80 (all
through) in all 9 runs; only a 90 deg rotation + centre alignment moves openings to closed / wrong depth. The etalon
fingerprint sits in an origin-centred frame rotated about 90 deg against S3, so PSU275 cannot leave 0 until the
metric owner (#2230) resolves that frame. The metric is unchanged here (a rotation search is a metric change).
