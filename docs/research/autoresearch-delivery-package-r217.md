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

## Результат (RU)

**H217 подтверждена.** Чисто-Python шаг, который переписывает только массивы полигонов затронутой
геометрии FBX (без 3ds Max/Blender-переэкспорта), снимает V003 `triangulated` на AC08 v010 VPM:
провалов V001–V007 2 → 1 (медиана из 3, парные разности −1/−1/−1), V004 и V010 без изменений,
вершины не двигались (0 м), рендер-меш и PNG байт-в-байт. На контроле с квадами из принятой
поставки (рендер-меш 187 квадов) результат совпадает с принятой треугольной версией: 0 изменённых
пикселей на 4 фасадах, 0,0002 % (на 1 уровень яркости) на изометрии — та же разница, что между
исходным файлом с квадами и принятой версией, т.е. не от шага. Разбор→сборка без правок байт-в-байт
на 105/105 уникальных FBX из Drive. Пост-хок (вне замороженного контракта): AC04, AC05, AC07 —
3 → 2 каждый, 3/3. Предел: на неплоских квадах (Труба 2,6 мм, Ground Ватутино 6,1 мм) шаг
отказывается — правило для них решает пользователь. Рекомендация: общий шаг пакета
`agr package triangulate` (core = `fbx_tri.py`), сначала report-only, на примерах выше.

## Results (measured 2026-11-30, contract commit `d25f2f4a`)

| Item | Frozen expectation | Measured | Verdict |
|---|---|---|---|
| 1 Parity | parse→serialise identical on all census FBX | 105/105 unique FBX identical (188 ZIPs, 151 with FBX, 75 duplicates); one harness bug fixed first (footer pad: writers add +16 differently — keep the source writer's extra) | pass |
| 2 Trigger T | 2 → 1 in 3/3, only V003 `triangulated` | failed [2,2,2] → [1,1,1], paired −1 ×3, stable; remaining `V001 GeoJSON` (pilot by design); NPM control [1,1,1]; `archive_diff` pass (only `UCX_SM_Nku_1_Main_001:geometry`); `Vertices` identical (0 m); render mesh 0 children changed; PNG identical; UCX area/volume 73.5727 m² / 38.2723 m³ before = after | confirmed |
| 3 Reference R (#1016 Max) | report triangle agreement | 10/12 triangles shared (one quad split on the other diagonal); same vertex set, equal area and volume → same collision surface | reported |
| 4 Active control A | all-tri, area ≤1e-6 rel, ≤0.5 % px | 187 quads + 12 tris → 386 tris (= delivered count), area rel diff 1.5e-16, max vertex move 0 m both ways; Qt vs delivered: 0 px on S/E/N/W, iso 0.0002 % (max 1/255, 0 px >8) — identical to Q vs delivered, Q vs Qt = 0 px | pass |
| 4a Sensitivity witness K (added in render run 2, after run 1 had shown 0 px for Qt) | renderer must see a known-bad | 0.30 m lift of the top vertex: 2 207–2 232 px (0.05 %) on N/S, 0.07 % iso, 0 on E/W | renderer sensitive, **but the 0.5 % sheet bound alone does not flag a local 0.3 m defect** — keep max vertex move as the binding guard |
| 5 Collateral census | all-tri → byte no-op | 69 all-triangle FBX: no-op (`not_exercised`); 36 FBX with n-gons: 113 UCX + 155 render geometries triangulated in memory, 16 render geometries refused (non-planar quads beyond 0.1 mm: Truba packages 2.64 mm, Vatutino Ground v015 6.12 mm, UCX_Cases Domashniy 1.77 mm) | reported |

Post-hoc transfer (**not in the frozen contract**, census-found VPM packages, 3 fresh pairs each):
AC04 `SM_Los_1` 3→2, AC05 `SM_Bmpp_1` 3→2, AC07 `SM_Prg_2` (build-v006) 3→2; paired −1 ×3 each,
stable, V004/V010 identical, vertices and render bytes identical, volume delta 0. Remaining failures
there: `V001 GeoJSON`, `V004 topology defects` (inter-piece, conflict #44 territory).

Attempts: render run 1 had no sensitivity witness (results identical for Q/Qt/D); run 2 added K.
Official runs ≈ 2–3 s each (small FBX); total driver time 20.4 s (series) + 75.6 s (post-hoc) +
33.5 s (render) + 192.6 s (census), all inside the frozen caps.

**Not measured:** Sokolniki transfer (held out, #2001 OPEN); SINTEZ, xView, 3ds Max / FBX SDK import
of the rewritten file; textured acceptance sheet (workbench solid only); a rule for non-planar quads.

**Recommendation (shared package-fix step, OBSERVE until PR + review):** `agr package triangulate
<zip> --out <new zip>` with core `fbx_tri.py` semantics: refuse on parity mismatch, refuse non-planar
(>0.1 mm) or non-convex polygons with face IDs, rewrite only affected geometry arrays, copy all other
members byte for byte, then run the unchanged `agr validate --scene` before/after and
`tools/qa/archive_diff.py --expect-changed <geom>:geometry`. Before default use: (1) FBX SDK / 3ds Max
and SINTEZ read the rewritten file; (2) Artem decides the non-planar quad rule (Truba, Ground);
(3) Sokolniki transfer after #2001 closes.

Evidence: `G:/Мой диск/AGR-evidence/217-fbx-ngon-triangulation/` (113 files, `SHA256SUMS.txt`
SHA-256 `ea5f28c2…0b3e`); machine receipt `docs/research/autoresearch-delivery-package-r217/receipt.json`.
Replay commands in the receipt (`run.py`, `render_ab.py`, `census.py`, `posthoc.py`).
