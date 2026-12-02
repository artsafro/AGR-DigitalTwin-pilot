# R247 — Mashi UCX intersections: 3ds Max-native readback vs Blender (OBSERVE)

## Результат

**H247 опровергнута (refuted), 3 из 3.** Восемь пересечений UCX у Mashi — не артефакт импорта Blender. Родной импорт
FBX в 3ds Max 2024 (Autodesk FBXIMP) даёт те же 139 частей, те же 8 пар и ту же глубину SAT (2,274–260,111 мм). Разница с
Blender по глубине во всех трёх сериях равна 0,000 мм. Причина C2 (`fail` у Mashi) от импортёра не зависит: она лежит в
самом доставленном FBX. Чинить её нужно в геометрии (swap-cut, R243 next 1) или решением Артёма по R09, а не в чтении файла.

Число бенчмарка не изменилось: **5 из 5 не `pass`**, `[5,5,5]`. Его взяли из R246 и заново не мерили, потому что код
оценки (`src/twinqa/scene.py`, `tools/methods/`) между `c8cab486` и `a2e0a132` не менялся, а этот раунд кода не меняет.
Классы причин по случаям: KPP1 v005, Skolkovo и AC08 v010 — `open` (C1, заглушка V010, PR #2199); Mashi — `fail`
(C2, пересечения, теперь подтверждено двумя импортёрами); TOW02 v005 — `fail` (во входе нет UCX, R244/R246).

| Run | Case | Blender R09 / overlaps | Max R09 / overlaps | SAT pairs B = M | Parity (pieces, max extent diff) |
|---|---|---|---|---|---|
| 1–3 | Mashi | fail / 8 | fail / 8 (same names, Δdepth 0.000 mm) | 617 | 139 = 139, 0.0034 mm |
| 1–3 | Skolkovo | pass / 0 | pass / 0 | 1,925 | 215 = 215, 0.0020 mm |
| 1–3 | KPP1 v005 | pass / 0 | pass / 0 | 50 | 33 = 33, 0.0001 mm |

- Injected seam controls: +4 mm / touch / −2.3 mm → `pass` / `pass` / `fail`, as expected.
- Inputs unchanged: the SHA-256 of all three sources and of every run copy matched after the round. Max units were
  `meters` with scale 1 (taken from the dump). No scene was saved.
- Wall time 230.16 s, exit 0. Max batch took 37.8–40.3 s per call (3 files); Blender readback took 3.2–22.7 s per file.
- Measured head `eff00f11571595f4ed88f013325ad87ef9d3c159`. Receipt `autoresearch-ucx-benchmark-r247/receipt.json`
  (original `C:/x/ev_t_2833ecfd/r247/receipt.json`, SHA-256 `b2d35f6e5a2e6760f0d8ad342d1aad7cbc6ef5993725e598447253a23a9fb154`).
- Evidence (Max dumps per run, dcc logs, receipt): `G:/Мой диск/AGR-evidence/247-ucx-max-readback/`, `SHA256SUMS.txt`
  SHA-256 `9997eb8614b2abb0d7f446618f6b0e4e81c6b85c443a4700249d31bceadd3d15`.
- Not measured: AC08 and TOW02 (no pairs: one piece / no UCX); Unreal's own collision import; authoring cause in the
  source `.max`.
- Next: (1) the swap-cut card for `ucx10_core.resolve` (R243 next 1); its regression test can use Mashi 002–016, which
  is now importer-independent; (2) Artem: is Mashi accepted with its R09 overlaps (an exception or a defect)?
  (3) after the D134 answers, run the below-grade round (R245 next 1).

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
