# R247 — Mashi UCX intersections: 3ds Max-native readback vs Blender (OBSERVE)

## Результат

_(filled after the measurement; the contract below was frozen and committed before any run)_

## Frozen contract (committed before measuring)

- Topic: night topic 0-TEMP (#2187/#2188 UCX benchmark). R242 confirmed cause C2 (Mashi `UCX intersections` fail,
  8 pairs, 2.274–260.111 mm SAT) on **Blender 5.1.2 readback only** and listed "live Max readback" as not measured.
- H247: the 8 Mashi overlaps are an artefact of the Blender FBX importer (axis/unit/pivot handling) and disappear on
  the Autodesk FBX importer in 3ds Max. Expected: **refuted** (same 8 pairs). Confirmed only if Max shows 0 overlaps on
  Mashi while the controls behave as below.
- Arms, per run, on the same hash-pinned copies: (B) fresh `twinqa.scene.readback` (Blender 5.1.2) → UCX meshes;
  (M) fresh 3ds Max 2024 batch (`dcc_batch.py max --version 2024`), `resetMaxFile #noPrompt` + `importFile #noPrompt
  using:FBXIMP` per file, every node whose name starts with `UCX_` dumped as world-space `snapshotAsMesh` verts/tris,
  converted to metres from `units.SystemType`/`units.SystemScale`. Both arms are scored by the **unchanged production
  seam** `twinqa.scene._ucx_pair_findings` (R09, epsilon `scene.OVERLAP_EPS_M` = 0.01 mm) plus the R242 trace
  (pair names, signed SAT depth).
- Fixture: the R241 native copies (`C:/x/ev_t_5a655922/r241/in`), SHA-256 preflight of every input before and after
  each run, work on own copies only. Mashi `52d16fb8…aabfd` = known-bad positive (8 pairs on Blender).
  Skolkovo `aec28a9b…8014` (1,925 SAT pairs, 0 overlaps on Blender) and KPP1 v005 `20f64ed4…8398` (50 pairs,
  0 overlaps) = known-good negatives. AC08/TOW02 not exercised here (one piece / no UCX: no pairs).
- Metric of the round: per run, per arm, the set of overlapping pair names on Mashi and the overlap count on the two
  controls; series of 3 fresh runs, median reported. Benchmark ONE number (not-`pass` among the 5 pinned cases) is
  not re-measured: no production code changes in this round and `src/twinqa/scene.py` + `tools/methods/` are identical
  between the R246 measured head `c8cab486` and this round's base `a2e0a132`, so it stays R246's `[5,5,5]` (cited,
  not re-measured).
- Parity gate (else the Max arm is `inconclusive`, never "0 overlaps"): per case, Max UCX piece count = Blender piece
  count, every name matched (Max node name vs Blender object name, `.NNN` suffix stripped), and per piece the sorted
  bounding-box extents agree within 1 mm (axis permutation allowed: Blender converts Y-up). Unit scale is derived,
  never guessed.
- Decision: refuted if Max yields the same 8 Mashi pair names 3/3 and SAT depths within 0.1 mm of Blender, controls
  0 overlaps 3/3. Confirmed if Mashi 0 overlaps 3/3 with parity passing and controls 0. Anything else = inconclusive
  with the per-run table.
- Injected control: R242 cube controls (+4 mm gap / touch / −2.3 mm overlap) rerun on the seam: pass/pass/fail.
- Budget: 3 Max batch calls (~5 min each) + 9 Blender readbacks, 45 min wall from launch; no new candidate. A budget
  stop publishes `inconclusive` and the exact next command.
- Forbidden: edits to production code/checks/tolerances, model edits/re-exports, writing accepted outputs, saving any
  Max scene, interactive Max (batch only, Max 2024 path), substituting sibling receipts for fresh runs.
- Replay: `uv run --offline python docs/research/autoresearch-ucx-benchmark-r247/run.py NEW_EMPTY_DIR` on a host with
  the hash-identical FBX copies, Blender 5.1.2 and 3ds Max 2024 (replay limited: private inputs).
