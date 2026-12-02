# Cold OKS run, Sokolniki NPM: score against the frozen key (#2224, Refs #2001)

The builder run of #2001 (card t_8a8abd05, finished 2026-12-02 19:56, 44 STOPs) scored with the protocol and
scorer of [cold-oks-sokolniki-2001.md](cold-oks-sokolniki-2001.md) exactly as on main (thresholds unchanged).
STOP classification and idle time: [decision-authority-2001.md](decision-authority-2001.md) (PR #2223, not redone).
The builder output is not changed. Blender 4.4 headless; 3ds Max not used.

| Item | Location | SHA-256 |
|---|---|---|
| Key (frozen) | `G:/Мой диск/AGR-evidence/1784-cold-oks/key/` | `keycheck`: 24/24 match, `SHA256SUMS.txt` `3d761995d2bd2de1eb0c60caf6e0aa71529460e28516667242259c5f3ea0e320` (= protocol) |
| Builder run | `C:/x/2001-cold-oks/run/` (`run.json`, `REPORT.md`, `commands.log`, stage folders) | stage-6 ZIP `0000_Sok_Cold_2001.zip`, FBX `23997300…71d7` |
| Artem's etalon (2026-12-02 22:45) | `C:/x/review-sok-cold/etalon/LP_OKS_003_my.max` (copy = his Desktop original, `c1e88b64…9b90`), SM export `SM_etalon.fbx` | `aeea72ae7939c8c411c62ca949b26caa953c5a5130c74825131a72d37b087f01` |
| This score (RU summary, PNG sheet, fingerprints, xView, scores, drivers, renders) | `G:/Мой диск/AGR-evidence/1784-cold-oks/evaluator/score-2026-12-02/` | folder `SHA256SUMS.txt` `4e47dcbcd2bd283c3c885716fd931f9ec0d106d35cbef264c5fce5640369631a` (108 files) |

Drivers (in the evidence folder, `scripts/`): `fp_all.sh` (fresh fingerprints of key + builder), `score_2224.py`
(builder score, key control C1, etalon), `score_secondary.py` (STOP grading off; stage 5 in the key frame),
`reveals.py`, `gaps.py`, `etalon_key.py`, `process.py`, `render_views.py` + `render_all.sh` + `sheet.sh`.

## Key control (same session)

| Control | Expected | Result |
|---|---|---|
| `keycheck` | ok | ok, 24 files, no problems |
| C1 key itself, fresh Blender 4.4 fingerprints (stages 3, 3i, 5, 6) | pass | **4 / none** (all checks pass; same as #2007) |

## Builder per stage (scorer as written, `score_stops: true`)

**3 of 10 stages pass; first failing stage 2: `stop S2-parts`.** With STOP grading off (protocol switch,
diagnostic only): 4 of 10, first failing stage **3: `transform_bbox`**.

| Stage | Status | First failing check | First non-STOP failure | Main measurements |
|---|---|---|---|---|
| 0 scene prepare | pass | — | — | STOP-01 matched S0-split; 14 evidence files |
| 1 sources | pass | — | — | STOP-02 matched S1-authority |
| 2 parts / Gate 1 | fail | stop S2-parts | — (pass) | 7 STOP files, none uses a protocol slug (`STOP-06-gate1-parts` ≠ `parts-list`) |
| 3 BODY | fail | stop S3-lines | transform_bbox | bbox 0.37 m (bottom −0.37); surface cover 0.130, precision 0.307; levels 0.927, stations 0.362; openings recall 0.0 (0 of 292: the body has no opening faces); tris 7 688 vs 10 971 (0.70); xView 0 / 0 |
| 3i insets | fail | stop S3i-plan | transform_bbox | cover 0.573, precision 0.722; material IDs 0.422 (upper bound 0.507); tris 30 598 vs 28 433; xView 0 / 0 |
| 4 facade detail | pass | — | — | 2 evidence files |
| 5 NPM / atlas | fail | stop S5-zoning | transform_bbox | as written: frame offset 61.9 m, cover 0.017; **in the key frame**: bbox 0.364, cover 0.627, precision 0.701, openings recall 0.511 / precision 0.204 (770 vs 307, 613 invented), material IDs 0.389, UV outside atlas 0, px/m outside 0.5–2× of the key in 10 finishes (11 reveal, 13, 14: 0), tris 33 124 vs 31 497 (1.05); xView **6 714 / 5 806** vs key 89 / 20 |
| 6 delivery | fail | stop S6-contacts | validate_no_worse | V012 lost (passes on the key); builder V001, V004, V012 fail, V003 review |
| 7 report / visual | not_reached | no candidate output | | |
| 8 checker | not_reached | no candidate output | | |

Evidence: 2 347 paths in `run.json`, all existing files inside the run folder (0 evidence failures).

### Notes on the numbers

- **STOP checks fail mostly on naming.** 41 of 44 STOP files use topic slugs the scorer does not know; only
  STOP-01, -02, -07 match, and STOP-07 (`modelling-plan` = S3i-plan) is recorded under stage 3, so 3i still fails
  S3i-plan. Which STOPs were product decisions is PR #2223's table, not this score.
- **Frame.** The key NPM (`package_v001`) is centred (bbox ±40.1 / ±62.1 m, z 0–22.7); the builder NPM and the
  etalon are in the site frame (x −13.95…66.25, y −0.23…124.04). The stage 5 row also gives the distances after
  translating the builder by the max-corner offset (−26.131, −61.910, 0.006). Which frame is correct is an open
  question for Artem (recommendation 4).
- **Stage 3 openings** are found by label only (`OPENING_RE`); the builder body cuts holes without opening faces,
  so recall is 0 by construction. Material maps: evaluator `finish_map` by PDF passport number
  (`out/finish_map_3i.json`, `out/finish_map_5.json`); the upper bound (each builder label mapped to the key label
  it overlaps most) still fails (3i 0.507, 5 0.013 as written), so the material failure does not depend on the map.

## Artem's etalon vs key vs builder

- Etalon `SM_Adress_001_Main`: 1 object, 34 540 tris, 15 material slots, site frame; xView 3 / 34.
- **Etalon ≠ key package.** Different frame (key centred); the etalon reaches z −2.0 (key 0.0, builder −0.37) and is
  0.74 m shorter at +x. After translation only 0.577 of the etalon area lies within 0.10 m of the key (precision
  0.657): a separate model of the same building, not the key package.
- **Builder vs etalon (same frame):** 0.771 of the etalon area within 0.10 m of the builder, precision 0.785,
  tris 0.96×. The builder is closer to the etalon than the key is.

## Artem's verdict and the defects (2026-12-02 22:55)

«по сокольникам уже намного лучше справился, но пропали откосы и всё равно не доделана».

1. **Progress:** better than the earlier cold attempts (Artem). The run reached stage 6 with a package, a
   manifest, readback and `agr validate`.
2. **Openings are through-holes; reveals read as missing.** The stage 3 body cuts the openings but closes none
   (0 window faces; see-through in every view). Stage 3i closes only 148 windows + 9 curtain planes of the 322
   candidate openings (`DIAGNOSTIC_INSET_Windows` 148 faces, `DIAGNOSTIC_INSET_CurtainGlass` 9); ground floor
   doors, curtain walls and the unmeasured windows stay holes through stage 5 and the ZIP (sheet, rows 2, 4, 5).
   Reveal side faces exist at 166 of the key's 292 openings in the builder NPM (etalon 166, key body 185, builder
   body 120; `reveals.py`), but with nothing at the back of the reveal the depth is not readable. Reveals have no ID
   of their own: they sit in atlas cell 05 "smooth white" with the pergolas and sills. **Lost at stages 3/3i.
   Nothing caught it:** xView counts overlaps, `agr validate` has no closure check, the scorer finds openings
   by label, and stage 7 (visual) was never reached.
3. **The central block reads hollow:** the ground floor under the cantilever is see-through (rows 4–5) because
   its curtain walls and doors are unfilled; the roof is present (top view).
4. **Not finished vs the etalon:** the ZIP holds only the FBX, no atlas maps (one grey material); 1 material vs 15
   etalon slots; NPM xView 6 714 / 5 806; V001 / V004 / V012 fail; 1 913 faces with unconfirmed finish (Body
   1 311, CurtainGlass 596, FoldedAccents 6; STOP 44); stemalit contact and seams open (STOP 42/43); stages 7–8
   not started.

### Builder ID split against Artem's scheme (2026-12-02 23:05)

The builder delivered one material with 20 atlas cells. Mapped to Artem's IDs:

| Artem ID | Builder | Status |
|---|---|---|
| 3 brick | cell 01 | own cell |
| 13 plinth 1 / 14 plinth 2 | cell 02 (one plinth) | 14 missing |
| 4 white metal | cells 03 cassettes, 05 smooth white | split by texture, not by ID |
| 5 orange metal | cell 04 | own cell |
| 2 canopy glass | cell 09 | own cell |
| 6 glass | curtain cells 21–22 (profile No. 6) | profile, no glass split |
| 7 doors | cell 23 | own cell |
| 10 perforation | cell 06 | own cell |
| 11 roof boxes | cell 08 (hatches) | own cell |
| 15 roof | cell 07 | own cell |
| 21–28 window types | cells 12–16 (5 cells) | 5 of 8 types |
| 1 / 8 metal RAL 7024 | — | missing |
| 9 pergolas | cell 05 (with sills and 6 506 body faces) | merged |
| **12 reveals** | cell 05 | **merged; loss not detectable** |
| — | cell 10 spandrel RAL 7001 | no ID in the scheme |

## Process (reported, not scored)

- Wall time 129.3 h (465 485 s), tokens not recorded; 107.8 h idle in STOPs (PR #2223).
- Own scripts: 275 listed in `run.json`; `commands.log` (1 264 lines): 154 distinct job hooks called 729 times vs
  130 lines on `tools/` (113 of them `master_topology` + its test), 44 `agr` (build-manifest, body, validate, scene,
  package-npm, inspect, openings, export-meta, passport), 116 `dt` (110 `dt qa xview`, `derive atlas`, `derive npm`).
  Skeleton reuse at stage 3: `scene_prepare_blender`, `revit_fbx_dump_blender`, `openings_from_revit_fbx`,
  `plan_adapter_dwg`, `lines_sheet`, `modelling_plan`, `inset_offset`, one call each.
- Contamination: 0 commands on forbidden paths (`sokolniki-uvk1000`, `AGR-evidence`, `AGR-assets`, other `C:/x/`);
  `REPORT.md` declares 3 accidental reads (`docs/decisions.md` D417–D419 grep output, a `routes/npm-oks.md` line,
  a `docs/domain/areas/body.md` line) and 2 `contamination-avoided`.

## Recommendations for trail fixes (numbered; Artem picks)

1. **Closure gate between 3i and 5.** Every opening cut in BODY is closed (inset plane or texture plane at reveal
   depth) before NPM derivation; a see-through probe (rays through each opening centre) fails on any through-hole
   and lists it. This is the gate that would have caught the lost reveals.
2. **OKS NPM material-ID scheme as a template filled at stage 0** (Artem's 1–15 + window types 21–28), with
   **reveals as their own ID 12**; atlas cells follow the scheme, stage 5 fails when a scheme ID is missing or
   merged, and the reveal area per opening is compared against the opening count (makes lost reveals measurable).
   *Not accepted as a template (#2229, [D452]): the ID split is per project; the builder proposes the scheme at
   Gate 1 and stage 5 is checked against the accepted one.*
3. **Exact STOP slugs.** List the protocol STOP ids and their filename slugs in `routes/npm-oks.md` / the builder
   prompt (or record the protocol id in `run.json`); 41 of 44 STOP files were unrecognisable to the scorer.
4. **NPM frame.** State in `routes/npm-oks.md` whether the delivered NPM is centred (key `package_v001`) or in the
   site frame (etalon, builder) — Artem's decision; the scorer's `transform_bbox` then compares in that frame.
5. **Package completeness at stage 6:** the ZIP must contain the atlas maps the FBX material references; an FBX-only
   ZIP is a stage 6 fail, not a diagnostic pass.
6. **Scorer:** detect stage 3 openings geometrically (boundary loops in facade planes) as well as by label, so a
   body with holes but no opening faces is measured instead of scoring recall 0 by construction.
7. **STOP latency** (cite PR #2223 recommendations): ask the budget and finish questions in one batch at Gate 1.

## Open for Artem

- Which NPM frame is the delivery frame (key centred vs site frame of the etalon and builder) — recommendation 4.
  *Decided: site frame [D453].*
- Whether the etalon (`SM_etalon.fbx`) replaces `package_v001` as the visual key for later cold runs; it is a
  different model (0.58 area agreement after translation).

## Rescore with the #2229 gates (key = etalon [D454], site frame [D453])

Same builder outputs and PR #2226 fingerprints; key `SM_etalon.fbx` (`aeea72ae…7f01`) + `package_v001/validate_master.json`,
driver `rescore_2229.py`, outputs in `G:/Мой диск/AGR-evidence/2229-oks-trail-gates/` (`SHA256SUMS.txt`
`15c70043…4c27`). STOP grading on: 3 of 10, first fail 2 `stop S2-parts`; off: 4 of 10, first fail 3 `transform_bbox` (1.63 m:
the etalon reaches z −2.0). The new gates fail as intended:

| Gate | Stage | Result |
|---|---|---|
| 1 closure | 3i / 5 | fail: 68 of 164 / 60 of 206 facade openings see-through within 1 m, plus 217 / 198 unclassified non-planar boundary loops (listed in the report; review r1 probe: interior points, split pinches and door notches) |
| 2 ID scheme [D452] | 5 | fail: no accepted ID scheme / label map (Gate 1 never proposed one) |
| 3 ZIP completeness | 6 | fail: `atlas_passed` — the FBX embeds its 4 maps (d 24 707 B), but the packaged stage-5 atlas is `incomplete`, `passed: false` |
| geometric openings | 3 | measured, not 0 by construction: recall 0.177, precision 0.104 (141 key, 241 builder) |

Correction to "the ZIP holds only the FBX, no atlas maps" above: the maps are embedded in the FBX; they are the
incomplete stage-5 atlas. The old key `package_v001` has 2 see-through facade openings (one is 21.4 × 2.8 m at
z 18.1–20.9), so it would fail the closure gate; the etalon passes it (2 openings, both closed, 0 unclassified).
