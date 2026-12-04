# R253 — Moskovsky NPM V006: layout-free per-image island gap (OBSERVE)

Status: contract frozen before measurement (2026-12-04). Result section is appended below the contract.

## Frozen contract

**Context.** R252 (`research/autoresearch-standing-252@05384f9d`, receipt ZIP SHA-256 `a4bd5384…5f9d`) showed that
V006 on the latest #2233 pilot ZIP stays `not_run` only because `UV atlas padding` has no operand: the site NPM
images are not an OKS `npm_atlas.json` grid. Its diagnostic used the *declared* historical rectangles (GroundEl 512,
Flora 2048), which do not bind independently segmented UV islands, and slot 10 (`M_MoskovskySosh1200_Ground_10`,
not on the D450 tiled list) had no evidence at all.

Scout (read-only, before this contract): slot 10 has its own embedded 2048 px image `T_MoskovskySosh1200_Ground_d_10.png`
(16,915 bytes), 30 faces on `SM_MoskovskySosh1200_Ground`, two UV islands — 26 faces at u 0.6883–1.0 and 4 faces at
u 0.0–0.0639, v overlapping 0.42–0.59: one strip split across the u tile seam.

**H253.** A layout-free per-image check — UV islands (shared UV index) in pixels of the embedded image, islands whose
areas overlap merged into one cluster (repeated content placed by overlap, reg p.31 §2.1.5 by analogy), min distance
between clusters — (a) reproduces R252's ">= 8 px" verdict for GroundEl and Flora on the r1 and latest ZIPs without the
historical rectangles, (b) flags an injected 7 px gap, and (c) on slot 10 shows an in-tile gap >= 8 px but zero
distance through the u seam, i.e. slot 10 is used as a tiled map and its V006 verdict depends on whether Artem puts it
on the D450 list. Then the official counter can move 4 -> 3 only with that decision plus a validator card.

**ONE number (product).** Count of official `agr validate` stages V001–V010 not `pass` on the latest ZIP
(`6f1b41da…cf77`), median of 3 fresh invocations, same arguments as R252
(`--scene --profile npm --ground-area-m2 --footprint-holes --ground-materials Ground_1..10 --master ground=WORK --json`).
Expected 4 (no validator change in OBSERVE). Coverage loss (`pass` -> `not_run`) counts as a loss.

**Diagnostic numbers (per image, per ZIP).** faces, islands, clusters, min inter-cluster gap px, pairs < 8 px,
min island distance to the image border px, UV outside [0,1], seam-wrapped gap (u/v shifted by one tile).

**Controls.**
- Clean witness: r1 ZIP `bbfb7ff6…0548` and latest ZIP GroundEl + Flora — expected min gap >= 8 px, 0 pairs < 8.
- Injected known-bad: on the latest GroundEl, translate the cluster of the closest pair (gap g >= 8) by (g - 7) px
  toward its neighbour along the nearest-points vector, in memory only — expected that pair at 7.0 ± 0.01 px, flagged.
- Agreement with R252: GroundEl/Flora cluster gaps must be >= the R252 rectangle gaps (islands lie inside rectangles).
- D450 exempt slots Ground_1..9: reported `exempt_D450`, not measured as a verdict (`not_exercised`).
- Slot 10: measured, but its verdict is reported as **needs decision**, never as a pass.

**Budget / stop.** One round. Official 3 × ≤ 300 s; diagnostic ≤ 10 min. If any official run is incomplete →
`inconclusive`, never a shortened series. No product candidate; no keep possible (OBSERVE).

**Forbidden.** Editing the ZIPs, FBX, layouts or accepted outputs; changing validator code or the 8 px tolerance;
treating the diagnostic as a V006 pass; inferring a D450 exemption for slot 10.

**Replay.** From `research/autoresearch-standing-253` at the commit named in the result:
`PYTHONUTF8=1 uv run --offline --locked python docs/research/autoresearch-v006-island-gap-r253/run.py NEW_EMPTY_DIR`
(inputs pinned by SHA-256 under `G:/Мой диск/AGR-evidence/`; replay limited to hosts with that Drive).
