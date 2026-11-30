# Autoresearch #217 — byte-surgical n-gon triangulation as the shared package-fix step (OBSERVE)

Card `t_aca67f35`, readiness `2026-11-30_2051` blocker 3 (delivery package passes the official checks
without Artem). Production base `origin/main` `e2745330`. Sokolniki (#2001 OPEN) held out; #1507/#2124/
#2135 Ground, #2162 V005 Flora, #2165 GEOS crash not touched. No validator, tolerance, standard or
delivered-package edits; inputs are copied, outputs go to `C:/x/ar217*`.

## Why this target

Rounds #196–#216 decomposed every failing V001–V007 stage on the non-Sokolniki deliveries. All remaining
failures except one wait for a user decision (conflict #44 inter-piece crossings, ELV glass offset,
Moskovsky markings imprint, V006 indexed PNG) or are contract-level (Star NPM V001 `FBX count` 1 ∉ 2..21 —
stored SINTEZ 2.1.2 fails it too, a site-only package has no OKS). The decision-free lever is V003
`triangulated` (SINTEZ lp 2.3.11 / hp 2.3.17; also a Sokolniki blocker). #198 confirmed 2→1 on AC08 v010
VPM only through a 3ds Max re-export (#1016) and left adoption open: no same-camera pixels, no active
accepted control where the rule fires, no independent coverage, and a DCC dependency. H217 tests a
pure-Python step that rewrites only the polygon arrays of the affected FBX geometry.

## Frozen contract (before measurement)

**H217.** The step `fbx_tri.triangulate` (fan from corner 0; refuses non-convex or non-planar >0.1 mm
polygons; remaps PolygonVertexIndex, Edges, ByPolygonVertex and ByPolygon layer arrays; every other
FBX property copied byte for byte):

1. **Parity precondition.** Parse→serialise without edits is byte-identical on every FBX of every
   non-Sokolniki ZIP under `G:/Мой диск/AGR-evidence` (excluding `Scripts from Telegram`). Any mismatch =
   the step must refuse that file; reported, never hidden.
2. **Trigger witness T** = AC08 v010 VPM `559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip`
   (`2fe98379…13bb`, six UCX quads). Expected: official failed V001–V007 **2 → 1** in 3/3 fresh pairs
   (only V003 `triangulated` fail→pass); V004 and measured V010 findings identical; only
   `UCX_SM_Nku_1_Main_001` changes; `Vertices` bytes identical (0 m vertex move); render mesh arrays
   byte-identical; PNG members byte-identical.
3. **Reference R** = #1016 Max re-export `1016-ac08-ucx/package-vpm/SM_Nku_1.zip` (`f550a44f…a6ab`):
   report whether our 12 UCX triangles equal Max's as unordered vertex triples, and the swept-volume
   identity (enclosed volume and surface area of the UCX hull before/after, R).
4. **Active accepted control A** (the rule fires on render meshes) = the review quads of the accepted
   AC08 v010 delivery: `SM_Nku_1_quads_review.fbx` (`c09b02ac…e9fa`) and
   `0000_Nku_1_01_quads_review.fbx` (`3f466df5…4733`), 187 quads + 12 tris each. Expected: triangulated
   output reads back all-triangle; surface area equal to the delivered triangulated FBX within 1e-6
   relative; same-camera render (Blender workbench, cameras from `renders/renders.json`, UCX hidden)
   changed pixels ≤ 0.5 % vs the delivered FBX; max vertex move reported (nearest delivered vertex).
5. **Collateral census.** Every all-triangle FBX: the step is a byte-identical no-op → `not_exercised`.
   Every FBX with faces of degree ≥ 4 (other than T/A): report would-triangulate / refuse counts per
   geometry role (UCX vs render) — OBSERVE only, no official run.

**One number** (card): failed V001–V007 stages, `fail` only, median of 3 fresh
`uv run --offline --locked agr validate <copy>.zip --scene --profile vpm --json` processes per arm;
paired deltas reported. NPM companion `0000_Nku_1.zip` (`8f0cb8b7…5ab3`) once per round as the
unchanged control (all-triangle → `not_exercised`, bytes identical).

**Keep threshold** (for a recommendation, not for applying anything): T 2→1 in 3/3 pairs, no new
failing finding anywhere, parity 100 % on the census, A pixels ≤ 0.5 %. Otherwise `refuted` or
`inconclusive` with the failing item.

**Budget / stop.** One confirmation series, zero further candidates, one repair attempt allowed per
harness bug (recorded). Driver hard cap 1 500 s for official runs (#198 measured ≈ 75 s per round);
census and renders separately capped at 900 s each. A budget stop = `inconclusive`, never KEEP.

**Forbidden.** Deselecting checks, editing validators/tolerances/standards, writing into Drive or job
folders, opening Sokolniki, counting `not_run`/`review` as pass, keeping on private scratch alone.

Replay (empty output dir): `uv run --offline --locked python docs/research/autoresearch-delivery-package-r217/run.py C:/x/ar217-replay`.
