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
| 2 | regression of round 1 (63A reveal sides covered by the generic trim ring) | round 1 + trail: a job with an accepted stage-2 window recipe (`jobs/<ID>/**/hooks/`) replays it; only a job without one uses the generic `inset-glass-trim glass_recess=` (`routes/npm-oks.md` step 2) | 3 fresh runs per building @ `122d6ae3` (t_6cdb2a03, t_052d293d, t_5f6281d0); PSU275 not re-run | 63A 1.000 -> 1.000 (3/3 replay `jobs/POLY63-A/stage2-1619/hooks`); **G22 k2 0.000 -> 1.000** (891/891 x3, replay of `jobs/garibaldi22/body-training-1619/hooks` stage 2); AC09 0.000 -> 0.000 (no recipe in `jobs/TEC26-OKS`, generic path, sides missing); PSU275 0.000 (round 1 / re-baseline; not measured in round 2) | Selected for HOLDOUT, not promoted: descriptive DEV median 0.000 -> 0.500 with prior PSU275 carried forward; no regression on the three re-run buildings. |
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

PSU275: 0 / 80 passing under translation-only alignment, all labelled `through`. A roughly 90-degree rotation
with centre alignment changes some classifications but not the score (see below); this is not a verified frame fit.

Decision (round 3): the earlier run stopped after round 2 (2 of 6 rounds; DEV >= 0.95 not reached). The open
reference-frame and detection questions prevent attributing the two remaining DEV zeros to the trail with
confidence. HOLDOUT was run once on the round-2 head against a baseline on the merge base.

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

PSU275 frame (baseline, round 1 and scoped re-baseline): translation-only alignment gave 0 / 80 passing (all labelled
`through`); a diagnostic rotation of about 90 degrees plus centre alignment changes some closure classifications,
but the score still equals zero and extents differ. The frame mismatch is a hypothesis for the metric owner (#2230),
not proof that every opening is closed in the candidate. Round 2's 0.500 is a descriptive median using PSU275's
prior 0.000, not a fully measured non-regression across the frozen DEV set.

## HOLDOUT: no confirmation

One cohort on the frozen 3-building split: three fresh-context sessions per arm, `ec68ea88` (base) vs `86947d6c`
(final). Scoring used the frozen reveals metric with `--align auto`. No accepted source or reference was modified.

| Building | Base runs | Final runs | Base → final median | Interpretation |
|---|---|---|---|---|
| 63C | 0.0000 / 0.2132 / 1.0000 | 0.2132 / 0.2132 / 0.2132 | 0.2132 → 0.2132 | Final runs used the generic path, 184/836 passed each; base r3 found the shared recipe outside the job hooks and passed 836/836. |
| Vyatskaya TOW02 | 0.0000 / 0.0000 / 0.0000 | 0.0000 / 0.0000 / 0.0000 | 0.0000 → 0.0000 | Candidate is one tower; the reference bbox covers four. The frozen scorer labels all 672 reference openings `through` even when a candidate's local closure gate passes. The tie does not establish geometric equivalence. |
| ELV | 0.0000 / 0.0000 / 0.0000 | 0.0000 / 0.0000 / 0.0000 | 0.0000 → 0.0000 | 0/8 passed in each run; 7 reference detections excluded from scoring. See the separate checks below. |
| **HOLDOUT median** | | | **0.0000 → 0.0000** | No building median improved. |

Cards: `t_3062124d`, `t_738b1f9d`, `t_c1338aae`. All 18 saved FBXs were scored; the child blind audits found no
forbidden reads. No further models were generated for this aggregation.

### ELV: three separate findings from existing artifacts

1. **Registration/extent.** Auto translates by a bbox max corner. The reference is centred and spans about
   88.74 × 55.47 × 17.22 m. Every candidate is smaller (X by 0.86–1.18 m, Y by 1.39–1.91 m, Z by 0.80–3.32 m).
   Translation alone cannot match both bounds. All 48 diagnostic rotation/anchor combinations were still zero;
   don't attribute all misses to registration or infer a different object solely from a naming-stem difference.
2. **Reference exclusions.** The seven dropped records match the reference self-score exactly in all six reports.
   They are `closure_in_facade_plane` on the reference, not seven holes introduced by the candidate. The other
   eight reference openings pass 8/8 in the self-score and 0/8 in every candidate score.
3. **Candidate coverage and closure.** Final r1 has a model-local receipt of 30 listed / 30 closed with zero through
   witnesses; the frozen reference scorer reports 7/8 `through` at the reference probes for the same FBX. The
   candidate plan itself omits source features: e.g. upper arc/niche glazing and two records spanning the +4.70 m
   split. Its 31 drop records include one gate replacement, so 31 is not a count of missing facade openings.
   The local pass covers that plan's list, not source completeness; the frozen result is not a one-to-one
   diagnosis of real open holes. No verified correspondence between the eight reference openings and the
   candidate-local list was established.

## Disposition and evidence

Do not promote the combined round-2 change into the default trail/core based on this experiment: the partial DEV
lift is recipe replay, the DEV run coverage is incomplete, and the holdout did not confirm a gain. Two A/B rounds
were run, followed by an observe-only diagnosis, not six rounds and not DEV convergence.

Artem 2026-12-09 «Принимаю»: published as a report-only PR (`Refs #2231`, the issue stays open). The round-1/2
trail and core edits (`routes/npm-oks.md` step 2 and `S2-parts`, `inset_glass_trim(glass_recess_m=)`, driver
`glass_recess=`, `tests/methods/test_windows_glass_recess_2231.py`) are NOT in this PR: they stay readable in the
branch history at experiment commit `87dc62599f4e08720ca59ca49f157acc44b62ea6` and were restored to `origin/main`
before publication. Only Artem's window-mode decision is recorded, as [D456]. #2231 continues in a new cycle only
after verified etalon <-> body pairs and an independent control sample (scope diagnostic: #2389).

Evidence folder: `G:/Мой диск/AGR-evidence/train-reveals/`. `report-2231-ru.md` has the Russian round and building
log; `comparison-2231.png` shows the same view/scale per row for 63A, G22 k2 and 63C using saved FBX fingerprints
(illustration, not a geometric verdict); `measurements-2231.json` records measured scores, the ELV checks and the
render inputs. Integrity: `SHA256SUMS.txt` beside these files.
