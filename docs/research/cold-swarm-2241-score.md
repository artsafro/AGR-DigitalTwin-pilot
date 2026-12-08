# Cold-run swarm (5 objects): score and cross-object failure map (#2241, Refs #2232)

The five builder runs of the #2232 swarm (prep: [PR #2237](https://github.com/artsafro/AGR-DigitalTwin-pilot/pull/2237),
`docs/research/cold-swarm-2232.md` on that branch) scored with the #2001 scorer
[cold_oks_score.py](cold-oks-sokolniki-2001/cold_oks_score.py) exactly as on main (thresholds unchanged), plus
Sokolniki ([#2224 score](cold-oks-sokolniki-2001-score.md)) as the 6th row. Evaluator only: builder outputs and run
folders are not changed (no file under `C:/x/cold-swarm/` is newer than the start of this card, `find -newer`).
Blender 4.4 headless; 3ds Max not used.

| Item | Location |
|---|---|
| Keys (frozen, #2232) | `G:/Мой диск/AGR-evidence/cold-swarm-20261203/<obj>/key/` (+ `evaluator/key_set.json`) |
| Builder runs | `C:/x/cold-swarm/<obj>/run/` (`REPORT.md`, `run.json`, `STOP-*.md`), proxy log `C:/x/cold-swarm/<obj>/proxy/log.jsonl` |
| This score: RU summary, PNG, scores, proxy table, drivers, renders | `G:/Мой диск/AGR-evidence/cold-swarm-20261203/score/` (`SHA256SUMS.txt`; working copy `C:/x/ev_2241/`) |

Drivers (in `score/scripts/`): `fp_all.sh` (fresh Blender 4.4 fingerprints of the 5 keys and the 3 builder NPMs,
fresh `dt qa xview` of the builder NPMs), `score_2241.py` (keycheck, C1, builder score with STOP grading on and off,
Sokolniki re-score), `keyframe.py` (stage 5 in the key frame, diagnostic), `proxy_replay.py` (every proxy question
replayed through `tools/trainer/user_proxy.py`), `probes.py`, `render_pair.py` + `render_all.sh` + `sheet.sh`.

## Key control (same session)

| Object | `keycheck` | fresh key fingerprint = #2232 fingerprint | C1 key vs itself (stages 5, 6) |
|---|---|---|---|
| butovskaya | ok, 1 file | yes | 2 / none |
| cod22 | ok, 1 file | yes | 2 / none |
| ogorodniy | ok, 1 file | yes | 2 / none |
| olimp | ok, 1 file | yes | 2 / none |
| skolkovo | ok, 1 file | yes | 2 / none |
| sokolniki (#2224 key) | ok (re-score identical to `score_2224.json`) | — | 4 / none (#2224) |

These keys carry only the delivered NPM, so only stages 5 (geometry) and 6 (`agr validate` no worse than the key)
are compared with the key; stages 0–4 are process stages (STOP asked + evidence file exists), not geometry.

## Score: objects x stages

Scorer as written (`score_stops: true`) / STOP grading off. `P` pass, `F` fail, `—` not reached.

| Object | wall | 0 | 1 | 2 | 3 | 3i | 4 | 5 | 6 | 7 | 8 | passes | first failing |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| butovskaya | 21 min | P | P | P | P | — | — | — | — | — | — | 4 / 4 | none (stopped at 3) |
| cod22 | 35 min | P | P | P | P | F | P | F | F | — | — | 5 / 7 | 3i `stop S3i-plan` / 5 `transform_bbox` |
| ogorodniy | 39 min | P | P | P | P | F | P | F | F | — | — | 5 / 7 | 3i `stop S3i-plan` / 5 `transform_bbox` |
| olimp | 37 min | P | P | P | P | F | — | — | — | — | — | 4 / 5 | 3i `stop S3i-plan` / none (stopped at 3i) |
| skolkovo | 29 min | P | P | P | P | — | P | F | F | — | — | 5 / 6 | 5 `stop S5-windows` / 5 `transform_bbox` |
| sokolniki | 129 h | P | P | F | F | F | P | F | F | — | — | 3 / 4 | 2 `stop S2-parts` / 3 `transform_bbox` |

0 unknown STOP file names on the swarm (Sokolniki: 41 of 44); every evidence path is a file inside its run folder.

Stage 5 numbers (builder NPM from its stage-6 ZIP; key = first FBX member):

| Object | key tris | builder tris (ratio) | key dims m | builder dims m | as written | in the key frame (bbox-centre aligned): bbox / cover / precision |
|---|---|---|---|---|---|---|
| cod22 | 134 834 | 278 (0.002) | 89.0 x 33.8 x 39.0 | 88.1 x 30.4 x 35.8 | frame offset 15.4 km, cover 0 | 3.18 m / 0.055 / 0.167 |
| ogorodniy | 47 439 | 2 773 (0.058) | 73.2 x 70.6 x 23.6 | 63.3 x 36.7 x 18.1 | offset 16.2 km, cover 0 | 16.98 m / 0.009 / 0.018 |
| skolkovo | 49 657 | 8 (0.000) | 56.2 x 61.0 x 28.9 | 47.1 x 37.2 x 13.4 | offset 10.1 km, cover 0 | 15.46 m / 0.006 / 0.023 |
| butovskaya | 42 321 | — (stage 3 band: 400 tris, 101 x 54 x 2.4 m at +14.65) | 136.1 x 108.3 x 24.9 | — | not reached | — |
| olimp | 134 157 | — (stage 3 band: 120 tris, 146.9 x 59.3 x 4.1 m at +23.25) | 60.8 x 147.1 x 50.1 | — | not reached | — |

xView of all three builder NPMs: 0 / 0 (key-level). Stage 6 `validate_no_worse` passes on all three (keys also fail
V001/V003/V004), V001 fails on the builders for the missing Ground. Keys are in the absolute site frame
(x ≈ 5–8 km, y ≈ 2–16 km); builders export centred on 0 — the frame question of the Sokolniki score
(recommendation 4 there) repeats on 3/3 objects. Olimp's key is rotated 90° relative to its Revit source
(key 60.8 x 147.1, source band 146.9 x 59.3).

Visual sheet (key vs builder, 6 objects, same cameras per object): `score/sheet_key_vs_builder_6obj.png`.

## Failure map per trail stage

Classes: (a) trail doc gap, (b) missing shared core / tool defect, (c) User Proxy could not answer,
(d) builder gave up while work was possible.

| Stage | Objects failing (of 5) | First failing step | Class |
|---|---|---|---|
| 0 split | 5 | layer split not accepted: Max absent, proxy UNRESOLVED; layer 00 = 1 066–19 448 objects; facades put into «Участок» (cod22, ogorodniy) | (c) product, (b) classifier |
| 1 sources | 5 | `agr inspect --manifest passport.json` exits 1 (wants `BuildJob` with project/registry/master) on 5/5; address/district code UNRESOLVED 5/5 → prefix `0000` | (a)/(b) inspect; (c) proxy defect for the code |
| 2 Gate 1 | 5 | parts-list hash not confirmed (draft); FBX parts reader refused a hyphenated `object_id` (cod22) | (c) product |
| 3 BODY | 5 (2 hard stops) | no closed outer contour of the whole building: `plan_adapter_dwg` exit 2 (butovskaya), sections form no ring (olimp); the others built a 3-box sketch (cod22), two bands by projection (ogorodniy), 4 planes (skolkovo). Tool refusals on the way: `modelling_plan --preview` rejects 109 names with edge whitespace; `openings_from_revit_fbx` needs a non-empty `interior` (butovskaya, olimp); `BODY` collection not found; `body_lattice` rejects tuples (cod22); plan validator wants `WALL_A` (olimp); lattice fails on unset finish zone / missing opening stations (ogorodniy) | (b) core + tools, (d) |
| 3i insets | 5 | openings stay open: ogorodniy closes 5 of 163 candidates, cod22 none (one roof quad), skolkovo none; "do not cut without approved depths" chosen as the PROVISIONAL answer | (c) → (d) |
| 4 facade | 5 | no seams / finish zoning; 3 objects report evidence only | (d) |
| 5 NPM | 3 reached, 3 fail | `agr vpm-to-npm` export fails in Blender 4.4 on `SMOOTH_GROUP` (3/3), re-run in 5.1.2; geometry 0.000–0.058 of key tris | (b), (d) |
| 6 package | 3 reached, 3 fail | `agr package-npm` refuses without Ground (3/3; 4/5 keys ship a Ground FBX, no builder source has Ground); `agr validate` refuses `export_meta.json` without `fbx_records` (3/3); V003 reads the `.blend` lineage master as FBX (3/3) | (a) prep/source gap, (b) |
| 7–8 | 6 of 6 not reached | the builder prompt ends at stage 6 | protocol |

### Classified early stops

| Object | Where it stopped | Class | Evidence |
|---|---|---|---|
| butovskaya | stage 3 after 21 min, one isolated band 14.65–17.05 m | (b) primary, (d) | adapter exit 2 on 0–4.2 m and 18.6–20.8 m; no hook attempt on other bands; 10/10 proxy UNRESOLVED |
| olimp | stage 3/3i after 37 min, one band +23.25…+27.30 m | (b) primary, (d) | 18 native sections, no ring > 500 m²; 9/10 UNRESOLVED |
| cod22 | stage 6 after 35 min, 278 tris (3 boxes + roof quad) | (d) primary, (c) | tools worked through stage 6; openings/windows/curtain walls skipped as PROVISIONAL "do not invent"; 17/18 UNRESOLVED |
| ogorodniy | stage 6 after 39 min, 2 773 tris, 5 of 163 openings | (d) primary, (b) | lower/upper lattice + insets built; one wing missing (63 x 37 vs key 73 x 71 m); 16/16 UNRESOLVED |
| skolkovo | stage 6 after 29 min, 8 tris (4 planes) | (d) primary, (c), (a) | split not accepted (10 688 objects in 00); Ground required by the proxy answer, no Ground source; 13/17 UNRESOLVED |
| sokolniki | stage 6 after 129 h (108 h idle in STOPs) | (c) latency, see #2223 | Artem answered; reveals lost at 3/3i (#2224) |

Common to (d): the prompt sets no time budget and no completeness bar, says "never guess" and "a product
choice made without asking counts as a failure", and lets UNRESOLVED continue with the builder's own
recommendation. Every PROVISIONAL recommendation on the swarm chose omission ("do not cut", "do not invent",
"diagnostic band only"), and three builders declared stage 6 done with 8–2 773 tris.

### User Proxy questions (71) — does the key contain the answer?

`proxy_replay.py` re-asks every logged question through `user_proxy.answer()` with the served pack: 71/71 give the
logged verdict. Topic = the builder's STOP slug.

| Key has the answer? | Topics | Questions | Answered | Verdict |
|---|---|---|---|---|
| yes | scope (6), code (5) | 11 | 3 (scope: olimp, skolkovo x2) | **proxy defect**: the pack matches English words only; 8 Russian questions (code 5/5, scope butovskaya/cod22/ogorodniy) stayed UNRESOLVED. With Russian match terms for code + scope the replay answers all 8 (14/71) |
| partial (qualitative, not a scored number) | modelling-plan (5), windows (3), curtain-walls (3), finish-zoning (3), atlas-layout (3) | 17 | 2 (finish-zoning: "1 material", does not zone) | **proxy coverage gap**: the key shows geometry-vs-texture and the atlas, the pack has no such answer |
| scored geometry | lines-sheet (5), local-cuts (4), openings (6), roof (5) | 20 | 0 | correct to abstain: answering = handing over the scored target |
| no | source-authority (6), layer-split (5), parts-list (7), delivery-contacts (3), acceptance (2) | 23 | 1 (false positive) | real product questions; skolkovo `delivery-contacts` got the scope answer (false match on "Ground") |

`delivery-contacts` (D419 inset-to-body contacts) was read as "contact person / recipient" by ogorodniy and
skolkovo: (a) slug ambiguity. Full per-question table: `score/out/proxy_questions.json`.

## Reviewer P2 #2238 (proxy serves key tris / bbox)

**Did not influence any run.** The `budget` and `size` answers were served 0 times in 71 questions (replay 71/71
identical to the logs); no builder asked in the English phrasing the pack matches. cod22's dimensions are close to
the key (88.1 x 30.4 x 35.8 vs 89.0 x 33.8 x 39.0 m) because it read its own section (+35.800 screen), not the proxy.
The key's material name was served by design (`materials` answer) to cod22 and skolkovo and copied into their NPMs;
`material_ids` still fails (0.0), so no scored check passed because of it. #2238 stays valid for the next run.

## TOP-5 trail / proxy fixes, ranked by objects unblocked (numbered; Artem picks)

1. **Completeness bar for UNRESOLVED (5/5 objects).** In the builder prompt and `routes/npm-oks.md`:
   PROVISIONAL means "build the whole building by your recommendation", omission is not a recommendation; stage 6 is
   done only with every facade and the roof (tris within 0.5–2x of the own Gate 1 budget); state a time budget and
   forbid finishing early. All five stops are (d) at least in part; three builders closed stage 6 with 8–2 773 tris.
2. **Proxy matching and coverage (5/5).** Russian (language-neutral) match terms: the replay answers code on 5/5 and
   scope on 3 more (8 questions); add qualitative non-scored answers from the key (windows / curtain walls as
   geometry or texture, atlas layout: 17 questions on 5/5 objects); drop `budget` / `size` (#2238); refuse a match
   whose question names another STOP slug (skolkovo false positive).
3. **Shared outer-contour core for step 3 (5/5; 2 hard stops).** A shared tool + route recipe that closes the outer
   contour per level band of a multi-wing / curved Revit building (sections → ring), so `agr body` gets the whole
   building; fix the step-3 tool refusals listed above (whitespace names, `interior`, `BODY` collection, tuple
   config, `WALL_A`).
4. **Tool contracts on the trail (5/5 at step 1, 3/3 at steps 5–6).** `agr inspect --manifest` accepts the passport
   (or the route names the right input); `agr vpm-to-npm` exports in Blender 4.4 (`SMOOTH_GROUP`); `agr validate`
   works without `fbx_records`; V003 reads the quad master from `.blend`. Each cost every builder a retry or a
   Blender 5.1 workaround.
5. **Cold-run protocol (5/5 at step 0, 3/3 at step 6).** Give the swarm an approved step-0 split rule (Max is
   absent, the proxy cannot answer) and either a Ground source or a key without Ground (4/5 keys ship Ground, no
   builder had a Ground source); rename the ambiguous `delivery-contacts` slug (e.g. `inset-contacts`, misread 2/5).

## Open for Artem

- Which of the five recommendations to take into the next swarm run (re-run is a separate decision).
- NPM frame: keys are in the absolute site frame, builders centred (same question as the Sokolniki score).
- Keys of the four non-Skolkovo objects are still the latest coherent export, not confirmed by Artem (#2232).
