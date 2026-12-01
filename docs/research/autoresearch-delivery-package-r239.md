# R239 — Moskovsky v001 / V004 regulatory weld of duplicate vertices (OBSERVE)

Card t_e43d9fad (standing #239). Focus: Moskovsky quarter site NPM v001 (#1979) to `passed`.

## Contract (frozen before any measurement)

- Why this check: R235–R238 left 4 non-pass stages: V001 **blocked: no source** (same-edition school OKS +
  surveyed placement / zero mark missing), V003 and V006 wait for Artem (R235 questions 1–3, no new D-entry by
  readiness `2026-12-01_1255`). V004 is the only stage without an open question. Its non-pass findings on R238 C
  (`r3_C.json`): topology gate GroundEl 1977, MAF flipped normals 220, co-directional clearance, duplicate
  vertices (GroundEl 1313 fail, Ground 12, Flora 2), unwrapped UV review, MAF dimensions `not_run`. This round
  takes **duplicate vertices** and its share of the topology gate (duplicate_vertices + duplicate_edges +
  duplicate_polygons), the one sub-check a geometry-only step can clear with no user decision.
- H239: a regulatory weld on the validator's own clusters (`twinqa.geometry.topology._cluster_ids`, 0.002 m
  single link, world frame, loaded unedited from `src/`) — `bmesh.ops.weld_verts` to the lowest index of each
  cluster, then removal of polygons that become exact duplicates (same vertex set, first kept), with every
  pre-weld boundary edge marked sharp so shading splits survive — applied to every mesh of a copy of the
  Ground FBX turns the V004 `duplicate vertices` finding to `pass` and lowers the GroundEl topology gate by at
  least its duplicate share, with no new non-pass status anywhere in V001–V010.
- ONE number: non-pass official stages V001–V010 (fail + not_run + review + error; absent NPM-inapplicable IDs
  listed separately). A new `not_run` anywhere is a loss. Expected 4 → 4 (V004 keeps flipped normals,
  clearance, intra-piece crossings, MAF dimensions); the sub-finding result is reported beside it, never as a
  stage gain.
- Command: `uv run --offline --locked agr validate ZIP --scene --profile npm --json`, interleaved 3 rounds of
  arms P/C/K/KC, median per arm.
- Arms (all from the archived `assembled.blend`, opened read-only, archived export arguments, R237 `arm.py`
  blob `a8e1f790…` for render / facts / export): **P** null round trip (O == P was shown finding-by-finding in
  R237/R238, not repeated); **C** candidate weld on all four meshes; **K** known-bad control: P + 150 evenly
  spaced interior edges of `SM_*_GroundElGlass` split (`bmesh.ops.split_edges`, coincident duplicates, Glass
  passes now); **KC** = K then the candidate weld.
- Expected direction / bounds: P duplicate vertices `fail`; K adds a Glass entry > 100 (`fail`); C and KC
  `pass` (0 on every mesh); C topology gate ≤ P gate − P duplicate_vertices; C max vertex move ≤ 0.002 m;
  workbench culled look (4 oblique ortho views, R237 render) P→C changed pixels (max channel delta > 8/255)
  ≤ 0.5 % each; no V004 sub-finding worse than in P (pass→non-pass or → `not_run`); stage count C ≤ P.
- Keep rule: all bounds in all three rounds → measured recommendation for a shared package step
  (`agr package weld` style, core + command), never applied to the delivery. Any bound broken → refuted for
  that bound, reported.
- Budget: one predefined candidate, one confirmation series; no tuning after reading results. Stop at series
  end or 45 minutes from the first build, whichever first (then `inconclusive` + exact replay command).
- Fixture pins: ZIP `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, BLEND
  `e8b9219579565a0dd1fb9157d0bb743bbc5899bb1deb89afbd54147d6064c816` in
  `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/`; validator tree = measured head
  (`src/`, `tools/`, `standards/` must equal it; the driver asserts).
- Forbidden: validator / tolerance edits, editing the delivered ZIP or blend, Sokolniki (#2001 held out),
  files of #2170–#2181, deselecting tests.
- Not measured unless stated: signed acceptance sheet, MAF dimensions (no `maf_sizes`), independent accepted
  control from another package.

## Results

**Кратко (RU).** H239 **опровергнута** по трём границам из шести. Сварка по кластерам самого валидатора (2 мм)
снимает весь гейт топологии GroundEl (2010 → pass: все 2010 были дубликатами, пересечений внутри кусков 0) и
чистит внесённый брак (KC == C), вид не меняется (≤ 0,0004 % пикселей, сдвиг ≤ 1,79 мм). Но: «дубликаты
вершин» fail → review (после экспорта/чтения FBX остаётся 7 на GroundEl), «перевёрнутые нормали MAF» 220 → 1728
(+288 inconsistent) — сварка соединяет соседей с разным обходом, и зазор < 5 мм 970 → 1191. Число стадий 4 → 4
(V001 нет источника, V003/V006 ждут Артёма, V004 держится на нормалях/сглаживании/зазоре/размерах MAF).
Не шаг пакета сам по себе; следующий раунд — сварка + согласование обхода на сваренной сетке.

Measured head `6cf473b8161431d71a0c5e3c0de532611650005f` (validator `src/`/`tools/`/`standards/` = `77a05536`
main + research files only). Blender headless, wall 14:43:30–14:56:57 (builds 1.7–10.4 s, validations 62.9–66.7 s).
Series complete inside budget: 12/12 reports, status `complete`.

| Arm | Non-pass r1/r2/r3 (median) | topology gate GroundEl | duplicate vertices | MAF flipped / inconsistent | clearance < 5 mm |
|---|---|---|---|---|---|
| P | 4/4/4 (4) | fail 2010 | fail: Flora 2, Ground 12, GroundEl 1335 | 220 / 0 | 970 |
| C | 4/4/4 (4) | **pass** | review: GroundEl 7 | **1728 / 288** | **1191** |
| K | 4/4/4 (4) | fail 2010 + Glass 46 | fail: + Glass 28 | 220 / 0 | 970 |
| KC | 4/4/4 (4) | pass | review: GroundEl 7 | 1728 / 288 | 1191 |

Paired C−P spread [0, 0]; every run `passed=false`; stage statuses identical across all 12 reports (V001 fail,
V002 pass, V003 fail, V004 fail, V005 pass, V006 `not_run`; V007–V010 absent in NPM). No new `not_run`.
Bounds: duplicate vertices `pass` — **broken** (review 7); topology ≤ P − duplicates — held (2010 → 0);
max move ≤ 0.002 m — held (GroundEl 1.788 mm, Ground 1.573, Flora 0.845, Glass 0); look ≤ 0.5 % — held
(0.00039/0.00019/0/0 %); no V004 sub-finding worse — **broken** (flipped normals, clearance counts);
K flags the injection (Glass 28 duplicates, gate 46) and KC clears it — held.

Mesh facts (C, blend side): welded vertices Flora 2, Ground 12, GroundEl 1336, Glass 0; Ground lost 24 collapsed
faces (11736 → 11712; unwrapped UV review 4446 → 4434); no duplicate faces; blend-side duplicates after weld 0 on
every mesh — the 7 readback duplicates appear only after FBX export/import (cause not measured; likely
cross-cluster pairs just above 2 mm moved under it by export rounding). MAF smoothing fail 721 in P and C (R237
cleanup intentionally not in this arm). Signed sheet, MAF dimensions, independent accepted control: **not
measured**.

Diagnosis: the validator's flipped-normal test sees adjacency only through its 1e-5 weld (R237); after the 2 mm
weld 1336 GroundEl junctions become real edges, and faces meeting with opposite winding are now counted. So the
duplicate-vertex share of V004 cannot be bought without fixing winding on the welded mesh.

Evidence `G:/Мой диск/AGR-evidence/239-moskovsky-v004-weld/` (44 files; SHA256SUMS
`77a1530c1ae4391b5e9b13d1d3583143e7360d42a02fbbf5f157e26e6655c5ad`, receipt
`ee3ac0e2c5a518a3d8c4f961915b41a6217d9442c7fac147cca63206281b6c6d`). ZIP SHA-256: P `115d312e…60b1`,
C `a6c81ce6…6f71`, K `fd7c657c…eaeb`, KC `937e2705…2656` (export timestamps: regenerated ZIPs can differ).
Replay (R237 Git object + Drive fixture + Blender required, no concurrent suites):

```sh
uv run --offline --locked python docs/research/autoresearch-delivery-package-r239/run.py C:/x/r239-replay
```

Next: (1) same arms + weld then orientation made consistent on the welded mesh (outward per piece, validator
adjacency) — target flipped ≤ 220 with topology pass, look bound kept (R207 culled-look risk applies);
(2) the 7 post-export duplicates: weld at 2 mm + guard band (e.g. re-cluster in float32 export units) — a
measured bound, not a tolerance change; (3) V001/V003/V006 stay with Artem (R235 questions).

Affected tests: 235 passed, 1 skipped, 2 deselected. `PYTEST_ADDOPTS=--basetemp=C:/x/r239-aff uv run --offline --locked pytest -q tests/research tests/test_project_hygiene.py tests/qa/test_topology.py`; `repo_guards.sh` GREEN (582 passed). No product code changed.

Full suite: deferred to merge batch (rule 68)
