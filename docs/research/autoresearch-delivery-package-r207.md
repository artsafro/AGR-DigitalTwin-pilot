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

**Кратко (RU).** Проверили общий шаг «нормали GroundEl» (перенос ремонта KPP1 #1416 без изменений) на трёх
пакетах NPM, 3 свежих прогона официального валидатора на каждое состояние. **H207 опровергнута как полный шаг:**
ориентация работает — «MAF flipped normals» `fail → not_run` на Московском (220 перевёрнутых → 0) и Старопетровском
(6 055 + 4 несогласованных → 0), 3/3; но «MAF smoothing» остаётся `fail`: 721 → 5 и 7 050 → 1 526 мягких рёбер > 40°.
Число карточки (провалено V001–V007) **не сдвинулось: 3 → 3 и 3 → 3** (V004 держит «topology defects», как
предсказано). Новых провалов нет, вершины не сдвинулись (0 м). Принятый KPP1 v004: шаг ничего не меняет (0 перевёрнутых,
0 рёбер, пиксели 0 %). Известно-плохой контроль (все грани GroundEl KPP1 перевёрнуты) проверка ловит (50 476), шаг
возвращает проверку к исходному статусу, **но 2,0 % пикселей остаются испорченными**: плоские компоненты (561 шт.)
проверка не видит и шаг не может развернуть. Вид Московского меняется на 0,73 % (с отсечением задних граней) — это
грани, которые раньше были перевёрнуты; решение «так лучше или нет» — за Артёмом. Причина остатка сглаживания найдена
пост-фактум: шаг мерил угол нормалями Blender (float32), проверка — нормалью Ньюэлла в мировых координатах (float64);
1 521/1 526 и 5/5 остаточных рёбер у Blender ≤ 40°. Рекомендация ниже. Без PR в продуктовый код.

### Harness attempt log

1. Attempt 1 (`d242f888`, killed before any `R` official run; kept at `C:/x/ar207-attempt1-local-frame`): the KPP1
   `readback_flips` call got object-local coordinates and found 0 flips on W GroundEl, while the readback found 220.
   Cause: the 1e-5 m weld is a grid on absolute coordinates, and W carries a translation (-9681, -7016, 0); local vs
   world give 3 989 vs 3 720 components, 331 vs 43 undetermined. KPP1 never hit it because its derive bakes the bridge
   into vertices (identity transform). Fixed to the world frame (`4aaff7a7`), which is the frozen definition («same
   adjacency as the readback rule»), not a tuning of the candidate. The series below is that single run.

### Series (`4aaff7a7`, `C:/x/ar207`, 2 815.8 s wall, all official triplets identical within state)

| Fixture | State | Failed V001–V007, 3 runs (median) | MAF smoothing | MAF flipped normals | New failing findings vs N | Max vertex move vs O |
| --- | --- | --- | --- | --- | --- | --- |
| W Moskovsky v001 | O | 3,3,3 (3) | fail 721 (max 46.48°) | fail 220 / 0 inc / 43 undet | — | — |
| | N | 3,3,3 (3) | fail 721 | fail 220 | — (O = N) | 0 m |
| | R | 3,3,3 (3) | **fail 5** (max 40.57°) | **not_run** (43 undet) | none | 0 m |
| S Star NPM v007 | O | 3,3,3 (3) | fail 7 050 (max 180°) | fail 6 055 / 4 inc / 33 undet | — | — |
| | N | 3,3,3 (3) | fail 7 050 | fail 6 055 / 4 | — (O = N) | 0 m |
| | R | 3,3,3 (3) | **fail 1 526** (max 180°) | **not_run** (33 undet) | none | 0 m |
| A2 KPP1 v004 (accepted) | O / N / R | 2,2,2 (2) each | pass | not_run (561 undet) | none | 0 m |
| | K (all GroundEl faces reversed) | 2,2,2 (2) | pass | **fail 50 476** | MAF flipped normals | 0 m |
| | KR (K + step) | 2,2,2 (2) | pass | not_run (561 undet) | none | 0 m |
| A1 AC08 v010 | O | 1,1,1 (1) | absent | absent | `not_exercised` (no Ground FBX) | — |

Step counters (`derive_R.json`): W 220 faces reversed, 720 edges made sharp; S 6 055 / 7 036; A2 0 / 0; KR 50 476 / 0.
Custom split normals were present on every input GroundEl and cleared by the step. Two `R` derives per fixture:
geometry hashes and step counters equal; FBX bytes differ (export timestamp). Official stage counts above are
fresh-process (median of 3, spread 0). V012 `fail` on every derived ZIP is a harness artefact (state prefix in the
ZIP name), **not measured**; V006/V014/V015/V017 `not_run` throughout.

Look proxy (Workbench, 5 cameras, changed share = max channel |diff| > 8/255, max over cameras; O rendered twice = 0 %
everywhere; N vs O = 0 % everywhere):

| Fixture | R vs N, GroundEl culled | GroundEl two-sided | Whole Ground culled | Whole two-sided |
| --- | ---: | ---: | ---: | ---: |
| W | **0.7346 %** | 0.0033 % | **0.5110 %** | 0.0002 % |
| S | 0.1224 % | 0.0533 % | 0.0214 % | 0.0060 % |
| A2 (accepted) | 0 % | 0 % | 0 % | 0 % |
| A2 KR vs N | **2.0037 %** | 0 % | **2.2169 %** | 0 % |

The real acceptance sheets are not bound for these packages; this is a proxy. W/S deltas are the reversed faces
becoming visible under single-sided culling (two-sided deltas ≈ 0): a look change for Artem to judge, not a gate.

### Post-hoc diagnosis (after the series, not a second candidate)

`posthoc_r207.py` re-implements the readback soft-edge rule on the derived FBX (exact parity: W N/R 721/5, S N/R
7 050/1 526 = official). Every residual is a real Blender edge (no weld-only seams). Of the residual edges, W 5/5 and
S 1 521/1 526 have a Blender face-normal angle ≤ 40° while the readback's world-frame Newell dihedral is > 40° (e.g.
45.8° vs 37.9°, 70.0° vs 38.1°); S keeps 5 sharp-marked edges whose corner normals still agree and 3 edges at 180°
with Blender angle 0°. So the KPP1 rule decides «hard» with a different normal than the check that judges it.

### Verdict and recommendation

- H207: **refuted** as a complete shared step (smoothing stays failing on 2/2 witnesses); orientation half
  **confirmed** (flipped/inconsistent cleared 2/2, 3/3, no collateral on the accepted control). Card number M1:
  **unchanged** (W 3→3, S 3→3, A2 2→2), as predicted — no package passes because of this step alone.
- Shared package-fix step (core + `agr` command), if built: (1) orientation AND sharp-edge decisions must come from
  the readback's own function in the **world frame** (`twinqa.geometry.maf_surface`, Newell, float64) — not bmesh
  normals and not local coordinates; (2) report-only first: named faces/edges per GroundEl; (3) refuse to «fix» flat
  components (undetermined) — the check is blind to them and KR shows a 2 % look loss that passes the check.
- Question for Artem (look): on Moskovsky the fix makes previously back-facing GroundEl faces visible (0.73 % of the
  GroundEl view). Is that the intended look?
- Side finding (no validator change proposed): the readback weld is a 1e-5 m grid on absolute coordinates, so the same
  mesh can change MAF verdicts when translated (W: 0 vs 220 flipped local vs world).

### Replay

`uv run --offline --locked python docs/research/autoresearch-delivery-package-r207/run.py <new_dir>` at `4aaff7a7`
(inputs: the four pinned ZIPs in `C:/x/ar205/in`, hash preflight + post-check in the runner; Blender 5.1). Post-hoc:
`blender -b --factory-startup -noaudio --python docs/research/autoresearch-delivery-package-r207/posthoc_r207.py --
<dir>/<W|S>/<N|R>/<Ground>.fbx <out.json>`. Receipt `docs/research/autoresearch-delivery-package-r207/receipt.json`
SHA-256 `29c195870546235d49cd2c6eb8b2e265ec730996c966c2a0eef655aae4a9a793` (CRLF working file; Git LF blob bytes
`b87da4600b00b1266acd6bd784285031b96da94a9e04940ba4772179f8e3c508`); evidence (renders, official/derive JSON,
logs, post-hoc) `G:/Мой диск/AGR-evidence/207-groundel-normals-step/` + `SHA256SUMS.txt` SHA-256
`d2a84468a6162e7637d2958bd1e1c65087b01e186d93a4654b4b93863991af61` (410 files). Derived ZIP/FBX not copied
(per-state SHA-256 in the receipt). Replay limited to this PC's `C:/x/ar205/in` copies (W/A1/A2 originals on Drive
per the #205 receipt; S from `C:/x/staropetrovskiy-maf-claude`). Sokolniki not opened.

Affected tests: uv run --offline --locked python -m pytest -q tests/qa/test_maf_surface.py tests/jobs/test_kpp1_groundel_orient_1416.py -> 63 passed, 2 deselected; repo_guards GREEN (582 guard tests).
Full suite: deferred to merge batch (rule 68).
