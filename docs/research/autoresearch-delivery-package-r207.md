# Autoresearch #207 — shared GroundEl normals step (V004 MAF smoothing / flipped normals), OBSERVE

## Frozen contract (written before any measurement)

Card t_f1e0b6d9, readiness blocker 3 (package passes official checks without Artem). Sokolniki is held out
(#2001 open) and is not opened. No edit to any delivered/accepted package: every state is built in `C:/x/ar207`
from hash-pinned copies; originals are re-hashed after the series.

**H207.** The KPP1 #1416 job-local GroundEl repair, moved unchanged into one step on a copy of the packaged Ground
FBX, clears V004 «MAF smoothing» and «MAF flipped normals» on delivered NPM packages that fail them, without new
failing findings, with 0 m vertex move, and is a no-op on the accepted KPP1 v004 package that already passes.

Step under test (variant `R`, only meshes whose name ends with `_GroundEl`, everything else untouched):
1. reverse the faces returned by `jobs/KPP1/ground-budget-1416/ground_copy_plan.readback_flips` (same adjacency as
   the readback rule `twinqa.geometry.maf_surface`, weld 1e-5 m);
2. mark sharp every edge with two faces whose dihedral is > 40 deg (KPP1 `derive_ground_v003.repair` rule);
3. drop custom split normals so Blender recomputes corner normals from the new winding and sharp edges.
Export settings = KPP1 `derive_ground_v003.py` (`mesh_smooth_type="EDGE"`, `embed_textures=True`, units/axes as there).

States per fixture: `O` original ZIP; `N` null arm = Blender import + export, no repair (isolates re-export
collateral); `R` = `N` + step. Injected known-bad control on A2: `K` = `N` + reverse every GroundEl face;
`KR` = `K` + step. Only the Ground FBX member is replaced; every other member is copied byte-identical.

Fixtures (SHA-256 pinned, copies from `C:/x/ar205/in`, origin in the #205 receipt):

| Id | Package | Role | SHA-256 |
| --- | --- | --- | --- |
| W | Moskovsky NPM v001 `0000_MoskovskySosh1200.zip` | positive trigger witness (721 soft / 220 flipped) | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` |
| S | Staropetrovskiy NPM v007 `0205_ProezdStaropetrovskyi_ZU_7_A.zip` | positive trigger witness (7050 / 6055) | `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f` |
| A2 | KPP1 NPM v004 `0000_Kpp_1.zip` | accepted control, already repaired (smoothing pass, flipped `not_run`) | `0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe` |
| A1 | AC08 NPM pilot-v010 `0000_Nku_1.zip` | no GroundEl: step must be `not_exercised` | `8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3` |

**Metrics.**
- M1 (card number): failed V001–V007 stages (`status == fail`) from
  `uv run --offline --locked python tools/qa/validate_package.py <zip> --scene --profile npm --json`, median of 3
  fresh processes per state. Predicted: unchanged on W/S because V004 «topology defects» stays failing (#197/#201);
  the step can only move M1 on a package whose other V004 findings pass.
- M2: failing findings in V004 «MAF smoothing» + «MAF flipped normals» (0–2 per package), and the full set of
  failing findings V001–V007 by (stage, name) for new-failure detection.
- Look: Workbench renders, studio light, single colour, backface culling ON (UE single-sided proxy) and OFF; five
  cameras (top + 4 obliques) on the `O` GroundEl bounding box, identical for all states; GroundEl alone and whole
  Ground FBX. Changed share = pixels whose max channel |diff| > 8/255. Determinism control: `O` rendered twice.
  The real acceptance sheet is not bound for these packages; this proxy is labelled as such.
- Vertex move: per mesh, max distance from each state vertex to the nearest `O` vertex (KD-tree), plus counts.

**Keep (recommend the shared step) only if all hold:** W and S: both MAF findings leave `fail` in 3/3 official
runs of `R`; `R` vs `N`: no new failing (stage, name), max vertex move ≤ 1e-6 m; A2: `R` vs `N` identical statuses
and GroundEl-alone culled-render changed share ≤ 0.5 %; K: «MAF flipped normals» `fail` (check flags the known-bad
control) and KR returns to the `N` status; A1 `not_exercised`. W/S render deltas are reported, not gated: a flip that
makes hidden faces visible is a look change that Artem decides.

**Budget / stop.** One candidate, no tuning after the first official run. Derive each state once, plus a second
`R` derive per exercised fixture for determinism (geometry hash). Series cap 120 min wall; on budget stop publish
`inconclusive` with the remaining command. Forbidden: weakening or editing a validator or tolerance, deselecting
tests, editing delivered packages, touching other cards' files (#1507/#2124/#2135 Ground tooling, #2001).

Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r207/run.py C:/x/ar207`
(Blender 5.1 headless, pinned inputs above, hash preflight in the runner).

## Round log — result

(filled after the series)
