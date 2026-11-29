# #183 — True mesh visibility for view-to-face point registration (OBSERVE)

## Кратко для Артёма

(заполняется после измерения)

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

## Result

(after measurement)
