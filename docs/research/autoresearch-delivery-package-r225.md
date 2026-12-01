# Autoresearch #225 — does Autodesk's FBX importer read the #217 UCX triangulation exactly? (OBSERVE)

Card t_4473d1bc (standing #225), focus: delivery package passes V001–V007 without Artem (readiness
`2026-12-01_0052` blocker 3). Continues `research/autoresearch-standing-217@9c7309d84cbbed68997ae906453c787cca187f21`
(byte-surgical FBX n-gon triangulation clears V003 `triangulated`, AC08 v010 VPM 2→1) and #218 (exact-ownership
spec). #217 next (2) left the adoption blocker open: the rewritten FBX was only read by Blender (our validator);
3ds Max (where SINTEZ runs, FBX SDK importer) was never asked.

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

## Result

(filled after the measurement)
