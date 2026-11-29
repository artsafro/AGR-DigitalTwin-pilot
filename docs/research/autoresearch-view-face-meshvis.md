# #183 — True mesh visibility for view-to-face point registration (OBSERVE)

## Кратко для Артёма

На KPP1 видимость по настоящему мешу (лучи по сетке 50 мм через FBX-группы Revit) вместо габаритных коробок дала
**55 точных назначений из 100 вместо 27**: 6/10 целых видов (было 1) и 49/90 синтетических фрагментов (было 26).
Неверных назначений **0**, все 20 искусственно отражённых/перевёрнутых видов метод отказался назначать. Порог был 56/100
(не менее 50 фрагментов) — не хватило одного фрагмента, поэтому гипотеза формально **опровергнута**, подстройки не делал.
Все три длинных фасада (1-4, 4-1, В-А) на обоих листах теперь назначаются уверенно; спрашивает метод на узких
фрагментах (25 % ширины) и на коротком фасаде А-В, нарисованном двумя кусками. Рекомендация для шага
`view<->face map sheet`: видимость считать по мешу, автоматически назначать виды шире ~40 % фасада, узкие куски —
спрашивать. Сокольники (#2001 открыт) не вскрывались.

## Frozen contract (written before the candidate code and before any scoring)

- **Why this target.** #181 PV (bbox occlusion) and #182 OA (aperture relief on bboxes) left 73/100 and 70/100 KPP1
  views abstaining; both reports name *true mesh visibility at the unchanged gate* as next (1). The census
  `census-v001` that #181 projects is a per-object bbox dump of the KPP1 Revit-FBX groups `source-v001/*.fbx`
  (`jobs/KPP1/scripts/dump_source.py`). Qualification probe (`C:/x/ev_t_64714288/probe_map.py`, not a score): Blender 4.4
  import of the 7 used groups gives exactly the census multiset of (group, world bbox rounded 4 dp, tris) — 1040/1040
  objects, 0 unmatched; order equal in 6 groups, `stairs_rails_equip` differs only in order (25 duplicate keys, identical
  boxes, so point-neutral). The ElementId gap (#181: 0 common ids with the DWG album) remains: this is *not* a
  same-version pair; the same-version transfer stays unmeasured.
- **H183:** with the #181 extraction, truth, translation vote, size/position tolerances and gate (share >= 0.6,
  margin >= 0.2, >= 4 points) unchanged, replacing PV's bbox-centre occlusion by mesh visibility raises exact
  outward-side assignments on the 100 clean KPP1 cases (10 full + 90 crops) to **>= 56/100 (>= 6 full and >= 50 crops)**,
  the PV-correct full witness (L02 `4-1`) stays correct, **0 clean wrong**, and **20/20 injected perturbations**
  (10 x mirrors, 10 z flips) abstain. Otherwise refuted. Abstention is never counted correct. No production change.
- **Candidate MV (one, no tuning).** Per face az (0/90/180/270; normal n = (cos az, sin az), right r = (-sin az, cos az),
  viewer at +n, same convention as #181 `face_points`): cast parallel rays along -n from a regular grid in (u, z) with
  **50 mm** step (cell centres) covering the projected bbox of all 1040 objects, origin 1 m in front of the max depth.
  The first hit (any facing, Blender `BVHTree.ray_cast` over all world-space polygons) marks its object visible.
  An object contributes its #181 point (bbox centre u, z and extent w, h on that face — unchanged formula) **iff it has
  >= 1 hit** on that face. Visibility is computed in a fresh Blender 4.4 subprocess in every MV arm from the hash-pinned
  FBX copies; mapping to census rows by (group, bbox, tris) multiset, fail-closed on any mismatch.
- **Baseline:** #181 PV from pinned blob `226d08fce6895cf3c2f5adf5879704e3339de572:docs/research/autoresearch-view-face-pointreg/run.py`
  (SHA-256 `536ee3dd…efd73`); fresh baseline rows must equal the historical PV canonical payload
  `db475443bd0c0d8cc2ebe01ed6083839d60044d56bd42b09091df5e4b1a7fecb` (as in #182). Historical: full 1/0/9, crops 26/0/64,
  perturbations 0/0/20. Reference only (not re-run): #182 OA 30/100; #181 P (no occlusion) 43/100 with 6/10 mirrors wrong.
- **Fixture:** #181/#182 KPP1 L01/L02 (10 view clusters incl. split short side), L03 frame preflight only; 90 synthetic
  x-crops, 10 mirrors, 10 flips; 120 cases in fixed order. DXFs from mounted Drive (`G:/Мой диск/AGR-evidence/`
  `180-view-face-dwg-suffix/{L01,L03}.dxf`, `179-view-face-elementid/dxf/L02.dxf`), census
  `181-view-face-pointreg/census-v001/*.objects.json` (7 hashes pinned by #181 `preflight`), FBX copies
  `183-view-face-meshvis/source-v001/*.fbx` (byte copies of `jobs/KPP1/outputs/source-v001/`; full SHA-256 per file in `run.py` `FBX`, e.g. walls_ext
  `905860ad985dee450382e945862892a1735982b7b83456137eb1614c5642a947`).
  Paper labels used only for #181 truth, never by the matcher.
- **Witnesses (before scoring, unit tests on synthetic meshes):** object behind a solid wall -> hidden; object behind a
  wall with a hole -> visible (PV would hide it); a sliver of >= 1 grid cell -> visible; object entirely behind another
  larger object -> hidden; parallel-to-ray polygon not a blocker for objects beside it. **Native exercise** must show at
  least one PV-hidden object restored and at least one PV-kept object dropped *or* explicitly report that direction as
  `not_exercised`; log per face counts kept/restored/dropped vs PV and per-group restored counts. The L02 `4-1` full
  witness logs its true-side share before/after; if its true-side point set is unchanged it is `not_exercised` as an
  active collateral control. Perturbations log changed drawn-point counts; zero-change states are `not_exercised`.
- **Budget and stop:** 3 paired fresh replays (PV then MV, both reparse DXF/census, MV re-runs Blender), 1 candidate,
  no tuning on the 120 cases, no second candidate in this card. After pair 1, project remaining time; stop at
  **600 s** from runner start or if the projection exceeds it -> `inconclusive` (budget stop is not a hypothesis
  outcome). MV payload and visibility trace must be byte-identical across pairs; log per-pair and per-arm seconds,
  median and max-minus-min, Blender seconds separately.
- **Forbidden:** changing #181 thresholds, tolerances, truth or case list; deselecting cases; editing deliveries,
  `jobs/`, other cards' files; opening Sokolniki (#2001 OPEN); post-hoc gate changes reported as a keep (a post-hoc
  diagnostic may be printed, labelled as such).
- **Not measured by design:** same-version DWG/3D transfer; genuine untitled PDF/DWG fragments (crops are synthetic);
  physical wall segment / bay; finish-callout transfer; Sokolniki STOP 04.
- **Replay:** `uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-meshvis/run.py <fresh-dir>
  [--evidence-root <dir>] [--blender <exe>]`; needs `git fetch origin research/autoresearch-standing-181` (pinned blob)
  and Blender 4.4. Replay limited to readers of the mounted Drive evidence folders above.

## Result (OBSERVE; no retained implementation)

| State | PV: correct / wrong / abstain | MV: correct / wrong / abstain |
|---|---:|---:|
| Full | 1 / 0 / 9 | **6 / 0 / 4** |
| Synthetic horizontal crops | 26 / 0 / 64 | **49 / 0 / 41** |
| Injected x reflections | 0 / 0 / 10 | 0 / 0 / 10 |
| Injected z flips | 0 / 0 / 10 | 0 / 0 / 10 |

- **Hypothesis H183: refuted** on the frozen gate: 55/100 < 56 and crops 49 < 50 (full 6 >= 6, 0 wrong, 20/20
  perturbations refused, witness kept). Near miss by one crop; no tuning, no second candidate (contract). Series
  `complete`, `stable`: 3 fresh pairs, every pair reproduced the historical PV payload `db475443…` and the identical MV
  payload `ff01f9f3903e131d52225728ba35bc282f917b7a01b5a27d734db1013868315e`, visibility digest `d0cfce84…b9d7` and trace.
  Pair wall median 28.376 s (spread 1.196); PV/MV arm median 12.024/15.345 s; Blender sidecar 3.433 s (spread 0.055).
  Rays per face 66 965 / 152 544 / 66 965 / 152 544 (50 mm grid).
- **What changed:** 28 abstain -> correct (5 full, 23 crops), 0 other verdict changes. All eight long-side full views
  (`1-4`, `4-1`, `В-А` on L01 and L02) now answer with share 0.66-0.76 and margin 0.54-0.62; the PV-correct L02 `4-1`
  witness stays correct (true-side share 0.617 -> 0.759) and is an active collateral control (true face: 51 restored,
  72 dropped vs PV). The two `А-В` full clusters (short side split in two drawings) still abstain: share 0.235/0.488,
  4/20 points.
- **Crops by view and width (correct/total):** `1-4` 25 % 2/6, 40 % 6/6, 60 % 6/6; `4-1` 2/6, 6/6, 6/6; `В-А` 2/6,
  4/6, 6/6; `А-В` 1/12, 4/12, 4/12. The miss is concentrated in 25 % crops and the split short side.
- **Native exercise (both directions):** vs PV, 184 object-face points restored (curtain 12/30/21/…, openings 3/8/6/…)
  and 241 dropped (PV kept them because no single bbox covered their centre, but no ray reaches them — mostly
  `stairs_rails_equip`, `walls_ext` back layers, `floors`). So PV's error was both directions; the gain is not only
  "more points". Perturbations changed 168/134/73/17/41/182/141/19/39/78 drawn points per view in both states; none
  changed the refusal.
- **Not measured:** same-version DWG/3D transfer (0 common ElementIds, #181); genuine untitled fragments (crops are
  synthetic x-windows of full views); physical wall segment/bay; rejected native assignments (negatives here are
  injected); finish-callout transfer; Sokolniki (#2001 OPEN, not opened). 0/20 injected errors is not a field error rate.

## Recommendation for the `view<->face map sheet` step (measured, not built)

Use mesh visibility (ray grid on the delivered/source FBX) as the visibility model for the point vote, never bbox
occlusion: on KPP1 it doubles exact answers (27 -> 55/100) at the unchanged 0.6/0.2/4 gate with 0 wrong and every
injected mirror/flip refused. Answer automatically only for views covering >= 40 % of a facade width (long sides 34/36
here; this 40 % cut is a post-hoc split of the same 100 cases, not a validated threshold); ask for narrow (25 %) fragments and for short sides drawn in pieces. Before adoption measure it on a second
project with a same-version DWG/3D pair and on genuine untitled fragments (Sokolniki after #2001).

## Evidence and gates

- Receipt `docs/research/autoresearch-view-face-meshvis/receipt.json` (runner-written; SHA-256 in the backlog entry).
  Mounted evidence `G:/Мой диск/AGR-evidence/183-view-face-meshvis/` (FBX copies, 3 pair dumps, receipt, probe, selftest)
  + `SHA256SUMS.txt` (16 files, SHA-256 `9e7dfcb558cec2e682e97976ca2383e822382623dd8a37989a73a5ba9400742a`), read back
  with `sha256sum -c` (0 failures). Measured runner at `1ecdcd6b`.
- Affected tests: `uv run --offline --locked --extra cad python -m pytest -q -p no:cacheprovider
  docs/research/autoresearch-view-face-meshvis/test_run.py` — 4 passed (incl. Blender synthetic witnesses).
  Full suite: deferred to merge batch (rule 68).
