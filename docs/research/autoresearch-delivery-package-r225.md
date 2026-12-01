# Autoresearch #225 — does Autodesk's FBX importer read the #217 UCX triangulation exactly? (OBSERVE)

Card t_4473d1bc (standing #225), focus: delivery package passes V001–V007 without Artem (readiness
`2026-12-01_0052` blocker 3). Continues `research/autoresearch-standing-217@9c7309d84cbbed68997ae906453c787cca187f21`
(byte-surgical FBX n-gon triangulation clears V003 `triangulated`, AC08 v010 VPM 2→1) and #218 (exact-ownership
spec). #217 next (2) left the adoption blocker open: the rewritten FBX was only read by Blender (our validator);
3ds Max (Autodesk FBX importer) was never asked.

## Contract (frozen before any measurement)

- **Hypothesis H225.** For each fixture F in {AC08 `SM_Nku_1` v010, AC04 `SM_Los_1`, AC05 `SM_Bmpp_1`, AC07 `SM_Prg_2`}
  (the #217 frozen + post-hoc VPM ZIPs), 3ds Max 2024 headless FBX import (`FBXImporter`, ConvertUnit m) of the fresh
  #217 rewrite X versus the original O gives, in 3/3 rounds:
  1. **trigger** — on every UCX node the step changed, Max poly view has ≥1 non-triangle face in O and **0** in X;
  2. **vertices** — same node set, same vertex count and per-index world position, max |Δ| = 0 m (≤1e-6 m float noise);
  3. **exact read** — Max(X) triangles as cyclic vertex-index triples (winding kept) equal the written X polygons as a
     multiset, 0 extra / 0 missing, on every changed node;
  4. **attributes** — per changed node, face matID multiset of Max(X) equals the matID of the O polygon each X triangle
     came from (area per matID equal within 1e-9 relative); channel-1 (vertex, UV) pairs equal O vs X;
  5. **unchanged nodes** — every node the step did not change dumps byte-identically O vs X;
  6. **known-bad witnesses** on AC08 X: K1 = one rewritten triangle's winding reversed, K2 = one rewritten triangle's
     corner re-pointed to another vertex of the same hull; criterion 3 must flag exactly 1 triangle in each, and the
     clean X 0.
  Fresh official `agr validate <zip> --scene --profile vpm --json` V001–V007 failed-stage count, 3 rounds: O vs X
  expected paired −1 on all four (from #217); recorded, not the hypothesis.
- **Confirmed** = 1–6 hold for all 4 fixtures in all 3 rounds and X ZIP bytes equal the #217 Drive copies (parity).
  **Refuted** = any of 2–5 fails on a clean X, or 1 fails (Max re-merges triangles). **Inconclusive** = Max refuses /
  budget stop / K1–K2 not flagged (the comparator is blind).
- **Not measured (stated up front).** SINTEZ itself (out of card scope), Unreal import, explicit normals in Max
  (Blender render identity from #217 stands), signed acceptance sheet pixels (no new geometry beyond #217: 0 m by
  criterion 2), Truba / non-planar refusals (#218, Artem question), Sokolniki (held out, #2001 OPEN), NPM (no n-gon UCX).
- **Budget.** Max 2024 batch, one call per round (all arms), cap 1 800 s per call; official series cap 900 s. Card time
  ≤ 3 h. No confirm-vs-new-candidate split: one candidate (#217 fan, unchanged).
- **Forbidden.** Editing delivered packages (copies only under `C:/x/ar225/`), changing validators / tolerances /
  fbx_tri, Max 2026 (CSharp runtime issue), touching #2162/#2165/#2169/#2170 files, Sokolniki.
- **Replay.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r225/run.py prepare OUT`
  → `run.py max OUT N` (N = 1..3, via `dcc_batch.py max --version 2024`) → `run.py official OUT` → `run.py analyse OUT`.
  Inputs SHA-256-pinned in `run.py`; `fbx_tri.py` is the #217 blob (SHA-256 checked at start).

## Result — H225 confirmed (OBSERVE, no production change)

**Кратко (RU).** 3ds Max 2024 (импортёр FBX от Autodesk; сам SINTEZ не запускался) читает FBX после
побайтовой триангуляции UCX из #217 ровно так, как она записана: на всех 41 изменённых оболочках четырёх пакетов
TEC26 (AC08/AC04/AC05/AC07 VPM) 0 нетреугольных граней (в оригинале — n-угольники на каждой), те же вершины
(сдвиг 0 м), 756/756 треугольников совпадают с записанными (0 лишних, 0 пропавших), площадь и matID те же,
нетронутые объекты читаются байт-в-байт одинаково. Два заведомо испорченных варианта (перевёрнут один
треугольник / переставлен угол) сравнение ловит ровно по 1 треугольнику. Официальная проверка V001–V007 ×3:
2→1 (AC08), 3→2 (AC04/AC05/AC07). SINTEZ, Unreal и подписанные листы не измерялись.

- **Runs.** Max 2024.2.5 headless (`dcc_batch.py max --version 2024`), 3 valid rounds `max-0`, `max-2`, `max-3`
  (≈50 s each, 10 imports per round); all 10 dump files byte-identical across the 3 rounds. `max-1` failed before any
  output (repair 1: the script named a local `log`, which shadows the MAXScript built-in; renamed `dlog` + try/catch
  to `error.txt`; same script for all three valid rounds). Official series 24 runs, 79.7 s, stable 3/3.
- **Parity.** Fresh `fbx_tri` rewrite → X ZIP SHA-256 equals the #217 Drive fixed ZIP on 4/4 fixtures.

| Fixture | changed UCX | O non-tri (Max poly) | X non-tri | verts / max Δ | tris written = read | extra / missing | unchanged nodes identical | V001–V007 failed O→X (×3) |
|---|---:|---|---:|---|---:|---|---|---|
| AC08 `SM_Nku_1` v010 | 1 | >0 on 1/1 | 0 | equal / 0 m | 12 = 12 | 0 / 0 | 1/1 | [2,2,2]→[1,1,1] |
| AC04 `SM_Los_1` | 17 | >0 on 17/17 | 0 | equal / 0 m | 204 = 204 | 0 / 0 | 2/2 | [3,3,3]→[2,2,2] |
| AC05 `SM_Bmpp_1` | 2 | >0 on 2/2 | 0 | equal / 0 m | 24 = 24 | 0 / 0 | 1/1 | [3,3,3]→[2,2,2] |
| AC07 `SM_Prg_2` | 21 | >0 on 21/21 | 0 | equal / 0 m | 516 = 516 | 0 / 0 | 2/2 | [3,3,3]→[2,2,2] |

- Remaining failures after X: V001 `GeoJSON` (D224, deferred) on all four; V004 `topology defects` on AC04/05/07
  (inter-piece, conflict #44, #219). Max node class changes Poly → Mesh on every rewritten hull (the importer builds
  Editable_Mesh when all faces are triangles) — expected, recorded.
- **Witnesses.** K1 (winding reversed) and K2 (corner re-pointed) on AC08: Max reads each as written, and the
  comparator flags exactly [1 extra, 1 missing] in 3/3 rounds; clean X [0, 0].
- **Clean / injected / not measured.** Clean: 4 fixtures × 3 rounds. Injected: K1, K2 (AC08 only). **Not measured:**
  channel-1 UV (no UCX hull has a map channel → `not_exercised`), explicit normals in Max, SINTEZ itself, Unreal
  import, signed acceptance-sheet pixels (no vertex moved, Blender render identity from #217), non-planar refusals
  (Truba, #218), NPM, Sokolniki (#2001 OPEN). matID: area per ID equal (single-ID hulls; multi-ID `not_exercised`).
- **Recommendation.** The #217 core is safe to wire as a report-only `agr package triangulate` step for UCX hulls
  (core = `fbx_tri.py` + #218 exact Model ownership + refusal on non-planar/non-convex), regression = AC08 2→1 and
  AC04/05/07 3→2 with the Max read parity above as an acceptance test (Max optional, night slot). The DCC-readability
  gap from #217 next (2) is closed for the Autodesk importer; SINTEZ acceptance stays the first real delivery.
- **Replay.** `research/autoresearch-standing-225` + `docs/research/autoresearch-delivery-package-r225/run.py`
  (`prepare` → `max N` ×3 → `official` → `analyse`); Drive + Max 2024 required (replay limited). Evidence
  `G:/Мой диск/AGR-evidence/225-max-fbx-triangulation-read/` SHA256SUMS `1aa8a7c3fe9fc35f7d9855887ed0c6f60b233588c2d5e58e0171778e4f9872bf`
  (68 files); `result.json` `4770552e5ae46db2bb2e68a355e0116bb4452e912cb05aaf8b6a44e4b2e5f9c6`,
  `official.json` `6417bd7e…51ec`, `prepare.json` `8707d7b7…efc6` (Drive bytes are authoritative; the copies
  committed beside `run.py` are Git LF-normalised, so their working-tree hash differs).
