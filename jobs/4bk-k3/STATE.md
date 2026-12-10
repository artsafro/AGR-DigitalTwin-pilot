Current run: `vpm-v001` — A and B at about 80%; no delivery sign-off.
Source: `sources.json`; Revit view `K3_stylobate_v001` (see `TASK.md`).
Next gate: Resolve the `inbox/3k.max` source mismatch and recover Gate 1 approval evidence in `job.yaml`; final VPM still awaits address, rotation and the typical canopy model.

# 4bk-k3 — state (2026-11-15)

Status: **two buildings are at about 80 %.**
- Tower floor 1 (A) and the stand-alone stylobate (B): Artem accepted geometry, UV and UCX.
- Artem hand-finished both buildings into the etalon files `63_4BK_vlad/bldA.max` and `bldB.max`.
- What is left waits on Artem: naming (address), the full texture set, GeoJSON, pivot (rotation angle), canopies (his typical model).
- Artem is now working on the big tower (typical floors) by hand.

Requirement, decisions and quotes: `TASK.md`. Inputs: `sources.json`.

## Where the work is (outside git, owner's PC)

Root: `C:\Users\artsafro\Desktop\!3D viz\!А101\63_4BK_vlad\`.

- **Etalons (Artem):** `bldA.max` (sha256 5682f5f6…1d85) and `bldB.max` (sha256 2bd42fa9…993c).
- **Combined scene:** `scene_build_A_build_B_v002.max`, with layers Build_A, Build_B, UCX_A and UCX_B. Counts match the etalons.
  `scene_build_A_build_B.max` is an identical first build; Artem said to keep it.
- **Parts** in `build\gf_parts\`:
  - A: geometry `gf_body_A_v004`, `gf_windows_A\v003`, `gf_roof_A_v003`;
  - A UV: `*_uv_v003` (body) and `*_uv_v002` (windows, roof);
  - B UV: `sty_*_uv_v00x`;
  - UCX: `ucx_A\gf_ucx_A_v001.blend` (24 pieces, 316 tris) and `ucx_B\sty_ucx_B_v001.blend` (10 pieces, 148 tris).
- **Checks:** `build\gf_parts\_check\check_v006…v009.md`.
- **Etalon analyses:** `_review\max\artem_v007_analysis\ANALYSIS.md` and `_review\max\artem_final_analysis\ANALYSIS.md` (Artem confirmed the latter).
- **Tower (typical floors, earlier work):** `build\3k_v004.max`, `build\session_d1636320\4bk_parts\`.

## Acceptance vs Requirement (TASK.md)

| Item | State | Evidence |
|---|---|---|
| VPM of K3 tower | partly: floor 1 A at 80 %; typical floors in Artem's hands | bldA.max; 3k_v004.max |
| Small stylobate VPM (separate delivery, 2026-11-12) | 80 %: geometry, UV, UCX accepted | bldB.max, ucx_B report |
| Floor 1 + stylobate from Revit (2026-11-14) | met: geometry accepted (A v004, B v003) | TASK.md "accepted" sections |
| Joints / UV / IDs / UDIM | met by Artem's hand finish; final UDIM distribution by Artem | artem_final_analysis |
| UCX | met: A and B v001 accepted 2026-11-15 | ucx_*_v001_report.json |
| Canopies | not started; waiting for Artem's typical model | — |
| Naming, GeoJSON, pivot, ERM/normal | not started; waiting for address and rotation | — |
| NPM | not started | — |

## Open

- Known window defects go to a separate kanban card (TASK.md "Known window defects").
- Facade grid rule (report-only check): to write after acceptance (Artem 2026-11-15, «Сначала только отчёт»).
- Backlog Q10: shared visibility checker implemented in #1447; not rerun on the accepted K3 models.

### W-e1d68591 — deferred AR drawing lookup (#2298)

- **`drawing_required`.** Request the K3 AR dimensioned lower window-junction section for the **960 mm**
  opening, showing the frame bottom, flashing, support/sub-sill and their tie-in to the bare reveal, with
  the opening/type identified and the seat and offsets dimensioned. No confirmed file, sheet/view or region.
- **Previously reviewed** (K3 OpenCode check, 2026-12-04, reported in the issue): the eight architect images
  in `ТЗ_Архитекторы`: `1.jpg`, `1 эт_2.jpg`, `2.jpg`, `3.jpg`, `file.ObyMIe.png`, `file.VqRdor.png`,
  `photo_2026-11-11_14-49-53.jpg`, `Screenshot_1.png`. No 960 mm detail was reported there; no separate
  PDF/DWG was found in that search. This is prior evidence, not a fresh image inspection.
- **Not accessed in this run:** the owner's inbox and architect folder (no Desktop access); the 14 registered
  records include 11 images (eight architect images and three texture maps), two FBXs and one work scene.
  No RVT is registered in the checked-in manifest. The **nine RVTs** mentioned in the prior search remain
  **not checked**: names only, no authorized hashed copy or sheet/view content receipt available to this run;
  the configured Revit HTTP endpoint refused the connection (`WinError 10061`). No inference about their sheets.
- The parent sample's **0 mm** vertical gap is to the retained lower component; the gap from the frame
  to the bare reveal is **30 mm**. Keep the geometry unchanged; do not revise or repeat this window based
  on either measurement.
- Independent desk check: read `k3-samples-final/W-4b9b0130-review.png` from the published #2288 review
  evidence. It is a generated **1670 × 1900 mm** sample for eight openings, `awaiting_decision`, not an AR
  detail and not approval to repeat. No scene or accepted asset was opened or changed.

### Typical floor +11.1 m — working ID review (#2302)

- [D479] binds v005 (`5be7671c4b48b1d4da519d5fb86432b598fb952de343c20612e187ae3ca1c60a`): 55 brick faces
  (ID1) and 132 opening reveals (ID3) accepted.
- [D481] binds v006 (`425656cdf41b837de873ab00aa672854cf652434896050aac438ab5f01aaeb9e`): A (460) and C (187)
  are ID1 Bricks1; B (66) marks the location of ID2 ACP RAL 4009, not accepted sloped panels. D (171) remains
  without an ID until the joints are checked and the finish proposal is accepted.
- [D482] replaces the v007 separate inset for the 20 source Family1/2 ACP panels with a single lattice-built
  body. v008 requires zero new open edges outside the original contours; v009 permits splits on the original
  lines without contour movement. Do not add inner walls or close the floor module.
- Artem accepted the **v010 geometry** on 2026-12-08: one mesh, 780 original segments covered by 854 edges
  (361 lower + 361 upper + 132 reveal backs), zero new open edges, duplicate edges, coplanar overlaps or
  hidden backing faces. Panels-to-source ≤ 0.069 mm; body-to-accepted UCX ≤ 571 mm. The native readback
  offset of 0.000526 mm is float storage error; the construction follows the original segments.
- **Geometry freeze:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v010-single-body/`,
  `K3-typical-single-body-v010.blend` SHA-256 `ae36d78c4691a3210f618dce06157ec17adca3be59f4296cc21a89f3d4c1be9c`
  in `SHA256SUMS.txt`; sheet SHA-256 `9f4eba1565a3713706f1fd867964e52118d2923d6f1d1be14708f49e4e9a69b6`.
  No geometry edits without Artem's authorization. v010 has 65 n-gons and is not approved for export.
- [D483] accepts v011 (`2ec8ee3543e4bfa9b5e7ddd773b67e87dd85b1b00cff78f567f837dabbf63dc7`):
  55 wall-side returns become ID1 (not the ID3 reveals) and 50 upper ACP-plane risers become ID2. Leave the
  other 21 faces unset (6 lower and 15 upper). Apply IDs on a derivative only; the v010 freeze remains.
- [D484] accepts v012 (`9d598e08dc4a60937ecbb84722fe031bd6440113b12a41c132f34ca900ad06b4`):
  Bricks1 at 38 courses per 3150 mm (~1029 px/m), ACP RAL 4009 with dark 10 mm joints, and separate
  reveals RAL 020 30 20. The final 21 assignments are 12 vertical returns to ID1 and nine upper
  50 mm strips to ID2. The v013 derivative has ID1/2/3 counts 802/790/132; zero unset faces and zero
  UV layers. Blender 5.1.2 reopened it: 1756 vertices, 3553 edges and 1724 faces, bit-identical
  vertex positions and identical indexed topology, loops and transform against frozen v010.
- [D486] accepts the v013 scheme for a **UV trial only**. The v014 derivative was reopened in Blender 5.1.2:
  1756 vertices, 3553 edges, 1724 faces; indexed topology, vertex bytes, transform and IDs unchanged.
  One UV layer, consecutive 1001/1002/1003 and measured density 1023.09–1033.27 / 799.92–800.07 /
  1023.99–1024.00 px/m, respectively; no mirrored or degenerate UV triangles and no edge outside D160.
- **Trial reviewed under [D487]:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v014-uv-trial/`,
  `2302-k3-uv-trial-v014-ru.png` SHA-256 `e3849bcd75d5fae244056fa8ef3ba195b237d58e2f28b6254b1869617e66a242`;
  `K3-typical-UV-TRIAL-v014.blend` SHA-256 `3c22ccae171befb7a965947b059b2abb6ad5ec1379fff12ec0d5ddb0881331e6`.
  The brick floor-cut pairs pass bond phase (166/166); the guarded 1001 trial temporarily recentres 36 faces,
  producing 74 shared-edge phase misses. A half-width shifted Bricks1 crop in 1004 fits those 36 in the
  calculation only; no extra tile or maps were written. ACP 10 mm joints remain unbaked until their stations
  are tied to the typical floor; no automatic floor joint. ID2/3 swatch overlap is not production packing.
  Artem accepted the trial and the 1004 option, not the temporary shift in fragment G.
- **Station decision [D488]:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v015-acp-joints/`,
  `2302-k3-acp-joints-v015-ru.png` SHA-256 `f073b510d5e0e547260875b1ee1206e987f22af5e837a0bc87fbabecfa41e4a3`;
  `K3-typical-UV-TRIAL-v015.blend` SHA-256 `f65c01546ce69b91238de793e7a9d5a384778c802b759cb59a139923bc99ad79`.
  Blender 5.1.2 confirmed unchanged native geometry, IDs and UVs outside the 36 brick faces moved to 1004.
  The three 4096² Bricks1 copies passed exact decoded pixel comparison after the circular 2048 px U shift.
  1001–1004 contain 766/790/132/36 faces. All 1192 shared brick edges and 166 matched floor-cut pairs pass the
  1 px phase check; all 74 prior misses are resolved (edge 1699: 0.00046 px). D160 density still passes.
  Artem accepted the 78 horizontal and 46 vertical ACP-side segments for 10 mm dark joints as shown,
  with both close stations on each side, ten lower folds held and no automatic joint at floor level.
  `joint-edges.csv` binds the accepted edge indices and owners. Its XYZ columns were shifted; the v016
  receipt uses those native edge indices and rereads the endpoint coordinates. Exact registration to
  architect red marks is not established independently of this decision.
- **Baked appearance accepted [D489] on v016:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v016-acp-bake/`,
  `2302-k3-acp-bake-v016-ru.png` SHA-256 `4ba54dbd442f1fa7064c3417301518889b1ab1e03e0c050a25b3f9cde6232b7e`.
  `K3-typical-ACP-BAKE-v016.blend` SHA-256 `18a6eda5171fe585d4e7207502c81794ba58b498bff726802cc31d5e680a5c6a`;
  `K3_ACP_Diffuse.1002.png` SHA-256 `94d51eded83869064618c2ee0f95372b2d46a9f6425088f3a502d3564584b230`.
  Blender 5.1.2 reopened the derivative: unchanged v010 geometry, unchanged IDs and non-ID2 UVs, same
  tile populations, 799.92–800.07 px/m for ID2. The decoded map passed 26,142,341 in-face texel samples;
  all 124 edge strips checked and all ten held folds and 748 ID2 floor-cut edges checked without an added seam.
  The sheet shows the v015 views and an underside macro where the frontal view hides a pier joint.
  This is preview Diffuse only, not approval of ACP colour, ERM/Normal, export, or the cold OpenCode/DSH run.
- **ID3 Diffuse accepted [D490] on v017:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v017-reveal-diffuse/`,
  `2302-k3-reveal-diffuse-v017-ru.png` SHA-256 `d13874ed15c0d75c3d63abb00451e6448600b0d364e00bf1628a8191f08e74f4`;
  `K3-typical-REVEAL-DIFFUSE-v017.blend` SHA-256 `f356a5d3f1893540ce1c8b0040f5fcc97cb783206380a1327a16f4602bb0dbed`.
  `K3_Reveal_Diffuse.1003.png` is RGB 4096², SHA-256 `9ed4c747d285efb488b51ada59643236350a1f724cc9535b0a7c3c27faac8645`.
  Use the K3 TASK value for RAL 020 30 20 (sRGB 104/64/58), not the earlier ACP colour note or light ID3 swatch.
  No separate brick repeat, pattern or joint grid was approved for ID3. Blender 5.1.2 reopened the copy:
  132 ID3 faces on 1003 (66 jamb, 33 head, 33 sill-side), 1023.99–1024.01 px/m, positive UV triangle areas;
  geometry, IDs, all UV loops and the ID2 Diffuse bytes are unchanged. `faces-id3.csv` binds source and indices;
  three close-ups have a native centre-ray hit on the labelled reveal face. This is a Diffuse-only review of the
  existing reveal geometry, not approval of a full VPM map set. ERM/Normal remain open. No export.
- **Assembly/export readiness accepted [D491] on v018:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v018-export-readiness/`,
  `2302-k3-export-readiness-v018-ru.png` SHA-256 `eaf6361abdc6da3adf2906e570bde1547a7f523e957d77d272dc1d7688fa9ab2`.
  Read-only Blender 5.1.2 audit of v017 (`readiness.json`): one `SM_Body_Main`, identity transform, 1724 faces
  with 65 n-gons (2804 triangles), one UV layer `UV_TRIAL`, sequential 1001–1004, no mirrored or degenerate UV
  triangles, D160 density holds, 32 px minimum tile margin, 0 non-manifold and 854 boundary edges (D482 openings
  and module cuts). Open before export: ERM/Normal for 1002/1003, ACP colour, Bricks1 Normal convention, ID1 map
  binding, #547 cleanup and triangulation on an export copy, address names, rotation, pivot, GeoJSON, windows with
  ID4/ID9/MainGlass, ID10 capsules (no verified source) and 66 deferred strips. Artem accepted the list and
  order 1–5 as shown; step 3 still waits for him, steps 4–5 follow 1–3.
- **Step 2 ERM/Normal accepted [D492] on v019:** `G:/Мой диск/AGR-evidence/2302-k3-post-body/v019-erm-normal/`,
  `2302-k3-erm-normal-v019-ru.png` SHA-256 `d0fd41875dbcefd1d168d2a9f5ccb4f88a3de92ad3cd13afa5b32a549fb75477`;
  `K3-typical-ERM-NORMAL-v019.blend` SHA-256 `410cebeac5800be96ab5ef9b15fcacd68c894d85aab170097e707e209a1bbd2c`.
  New 4096² RGB 8-bit maps without alpha: ACP ERM 1002 (R 0, G 0.40 panel / 0.90 joint, B 0), ACP Normal 1002
  (DirectX, 10 mm joint as a 4 mm groove), reveal ERM 1003 (R 0, G 0.70, B 0) and flat reveal Normal 1003. The
  values were accepted as proposed. Bricks1_Normal is DirectX (G vs upward tilt −0.772); ID1 maps unchanged.
  Blender 5.1.2 readback: geometry, IDs, UVs and transform equal to v017; tiles 766/790/132/36. ACP colour stays a
  probe. Current stop: step 1 (windows, frames, sills) waits for the #2297–#2301 owners and step 3 for Artem's
  address, names, rotation, pivot and GeoJSON. No export.
- The body has 33 accepted open apertures. Five window samples were shown; W-e1d68591 is deferred and series
  placement is not accepted. The separate 36/102 strip assembly is accepted only for continuation; its finish is
  open and the remaining 66 strips are deferred. ID10 render capsules stay deferred until windows are seated;
  no verified capsule source was located. UCX v004 remains separately accepted under [D478].
