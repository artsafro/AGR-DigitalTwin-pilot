# Autoresearch #213 — Moskovsky NPM v001: are the V003 skirt and SM_Ground V004 failures the embedded markings body? (OBSERVE)

Card t_d5b0357c (standing #213), focus override 2026-11-29: failing official package checks V001–V007 on delivered
NPM/VPM packages. Sokolniki (#2001 open) is held out and not opened. No edit to any delivered/accepted package, no
validator or tolerance change; everything below reads a copy of the ZIP and computes in memory.

## Why this target (frozen before measuring)

#196–#212 mapped the remaining failures on KPP1, AC08, ELV and Staropetrovskiy: V001 by design (OKS-only pilots,
incomplete packages), V004 topology dominated by crossings between separately modelled pieces of customer Ground
(D313, conflict #44 question), V003 skirt refusal on customer Ground. Moskovsky is different: its Ground is **our own
build** from the SPOZU DWG (`jobs/moskovsky-sosh1200/STATE.md`), it is the readiness blocker-1 site, and its V003/V004
failures were never decomposed (#207 only touched GroundEl normals). STATE.md attributes the V003 skirt 0.018 m to
«markings in SM_Ground»: the user-decided markings body (closed mesh, top +8 mm, bottom −10 mm = 18 mm) assembled
into `SM_MoskovskySosh1200_Ground` with material `Marking_White`.

## Hypothesis H213

On W = Moskovsky NPM v001 `0000_MoskovskySosh1200.zip`
(SHA-256 `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, copy of
`G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip`):

- H213a (V003): the official skirt probe on `SM_*_Ground` **without** the marking polygons measures `ok` with drop
  ≥ 1.0 m (the terrain carries its skirt), while the marking polygons alone measure 0.018 m. Then the only failing V003
  finding on W is caused by the markings body, and a markings form without its own outer rim would move W's card
  number 3 → 2 (predicted, not measured on a rebuilt package).
- H213b (V004): ≥ 90 % of the SM_Ground count (official 6 289) involves marking polygons (marking–terrain crossings +
  marking-internal), and the terrain-only count is ≤ 100.

Refuted if the terrain-only skirt is < 1 m / refused, or the terrain-only V004 count > 100.

## Metric and method

- Card number M1: failed V001–V007 stages on W. Bound from #207 (same ZIP SHA-256, official `agr validate --scene`,
  3/3 = 3: V001 FBX count, V003 ground skirt depth, V004). Not re-run here; the counterfactual is in memory only, so a
  changed M1 is **predicted, not measured**.
- M2 (this round): per run, one fresh official readback (`twinqa.scene.readback`, unchanged
  `tools/blender/fbx_readback.py`) of the extracted Ground member; on `SM_*_Ground`:
  - parity: unchanged `_ground_skirt_finding` and `_topology_finding` on the readback reproduce the official W values
    (skirt fail 0.018 m; SM_Ground duplicates_and_self_intersections 6 289);
  - states by polygon material (class `marking` = material name contains `Marking`, case-insensitive):
    `full`, `terrain` (marking polygons dropped, vertices kept), `marking` (only marking polygons);
    skirt via unchanged `_skirt_perimeter_drop`, V004 via unchanged `twinqa.geometry.topology.count_defects`
    (tol 0.002 m) — host `count_defects(full)` must equal the readback count (parity), else the attribution is
    not_measured;
  - cross pairs = SI(full) − SI(terrain) − SI(marking).
- Median of 3 fresh readbacks; all three must agree exactly (deterministic), else inconclusive.

## Controls (frozen)

- Positive trigger witness: W `full` — must fail both (skirt 0.018 m; 6 289 > 100).
- Known-bad on the counterfactual (proves the checks still bite on the terrain state): `terrain` minus every
  polygon with material ending `_Skirt` or with |nz| < 0.05·|n| (the skirt walls) must give skirt `fail`/drop < 1 m.
- Accepted control on which the class rule fires: Vatutino Ground v015 NPM
  (`G:/Мой диск/AGR-assets/ground/v015/npm/SM_Vatutino_Ground.fbx`) — if its `*_Ground` mesh has `Marking`
  polygons, the same three states are reported; if not, the control is `not_exercised` (reported as not measured).
- Expected direction/bounds: W terrain skirt ≥ 1.0 m, W marking skirt ≤ 0.02 m, W terrain V004 ≤ 100.

## Budget / stop

One hypothesis, no tuning. 3 readbacks of W + 1 of the Vatutino control; cap 45 min wall. On a budget stop publish
`inconclusive` with the replay command. Confirm-vs-new-candidate budget: all of it to confirmation (no candidate fix
is built in this round).

## Forbidden

Editing delivered/accepted packages or the evidence snapshot; changing validators, the 1 m skirt threshold, the
0.002 m tolerance or the 100 limit; excluding markings in the validator (that would weaken it — the recommendation, if
any, is a change of the markings **form** in the build, which is Artem's decision, 2026-11-26 «closed mesh»); opening
Sokolniki inputs; touching other cards' files.

## Replay

`uv run --offline --locked python docs/research/autoresearch-delivery-package-r213/run.py NEW_OUT_DIR`
(input pinned by SHA-256 preflight; refuses on mismatch).

## Результат (русское резюме для Артёма)

**H213 подтверждена (3/3 свежих чтения, побайтно одинаково).** На Московском NPM v001 оба провала SM_Ground
вызваны только телом разметки (закрытая коробка +8 / −10 мм внутри `SM_MoskovskySosh1200_Ground`):

- V003 «ground skirt depth»: рельеф без разметки — юбка **1.000 м** (порог 1 м проходит); разметка отдельно — 0.018 м
  (это и есть официальное значение). Контроль «рельеф без стенок юбки» — 0.000 м, провал (проверка кусается).
- V004 SM_Ground: из 6 289 — **6 253 пересечения разметка×рельеф** (12 598 BVH-пар, все между классами),
  36 = дубли внутри самой разметки (12 вершин + 24 ребра, ниже лимита 100). Рельеф без разметки: **0**.
- Число карточки: 3 (V001 нет ОКС, V003, V004) по #207 на том же ZIP. Если разметка не будет отдельным телом,
  пересекающим рельеф, V003 проходит → **прогноз 3 → 2** (V001 — по дизайну неполного пакета; V004 остаётся из-за
  Flora 255 461 / GroundEl 42 326). Это прогноз, пересобранный пакет и пиксели листа не измерялись.
- Отдельного меша для разметки регламент не даёт (Ground FBX: Ground / GroundGlass / GroundEl / GroundElGlass /
  Flora), а валидатор ослаблять нельзя. Значит решение — **форма разметки**: врезать контуры разметки в поверхность
  рельефа (грани рельефа с материалом разметки, без нижней грани и боковин) или запечь в текстуру. Это меняет
  решение Артёма от 2026-11-26 («отдельный закрытый меш, верх +8 мм, низ −10 мм») — **нужен его ответ**.
- Перенос на Старопетровский NPM (post-hoc, не заморожен): ни один слот SM_Ground не доминирует (вклад слота 0–32 %,
  пары слот×остальное 22–134 из ~5 770) — там другая причина (#197/#201), паттерн «тело разметки» не переносится.
- Контроль Ватутино Ground v015 NPM: материала разметки нет → **not_exercised** (не измерено).

## Measurement log

Attempt 1 (`C:/x/ar213/m1`, evidence `attempt1/`): class rule «material name contains Marking» matched nothing — the
packager renames slots to `M_<addr>_Ground_<n>`; host-side `count_defects` (internal broad phase) gave 6 258 SI vs the
readback's 6 253 (parity failed). Attempt 2 (contract amendment before any split result was read): class = packaged slot
n = position of `Marking_White` in the pinned `assemble-config.json` `ground_slots` (n = 10), bound to the markings OBJ
face count (8 796 = slot polygons; the GPZU OBJ's 2 940 = slots 1–9); topology computed in Blender on the readback's BVH
pairs restricted per state (`blender_r213.py`), parity 3/3 exact with the readback (6 289).

| Run | readback s | parity | marking polys | SM_Ground full / terrain / marking V004 | SI cross | skirt full / terrain / marking / no-skirt |
|---|---|---|---|---|---|---|
| 1 | 31.941 | ✓ | 8 796 ✓ | 6 289 / 0 / 36 | 6 253 | 0.018 / 1.000 / 0.018 / 0.000 |
| 2 | 31.645 | ✓ | 8 796 ✓ | 6 289 / 0 / 36 | 6 253 | same |
| 3 | 31.793 | ✓ | 8 796 ✓ | 6 289 / 0 / 36 | 6 253 | same |

Series wall 119.411 s (incl. control), deterministic = true. Code `153d9467`. Inputs: W ZIP `ca5b2128…f14d`, assembly
config `aa0cf006…bddb4`, markings OBJ `99d8de91…46e7`, control `a2d1b20b…75e0`. Receipt
`docs/research/autoresearch-delivery-package-r213/receipt.json`; evidence
`G:/Мой диск/AGR-evidence/213-moskovsky-markings-split/` + `SHA256SUMS.txt`
`18a676da37eb0eb022a007c380457810d80a26f45057f48fbd9f5dc6657fbb30` (34 files).

Not measured: rebuilt package / fresh official M1 after a markings-form change; acceptance-sheet pixels and vertex
move (no candidate built); an accepted control where the rule fires (Vatutino has no markings); VPM.

## Recommendation (OBSERVE; hypothesis confirmed, adoption inconclusive)

1. Ask Artem: replace the closed markings body by markings imprinted into the Ground surface (or texture), because
   the closed −10 mm body alone produces the V003 skirt failure and 6 253 of 6 289 SM_Ground V004 defects.
2. If yes: a shared Ground step `agr ground imprint-markings` (core: cut marking outlines into the terrain faces like
   cover zones in `dt_ai.geometry.ground_cake`, assign the marking slot) + pre-package check «no closed body in
   SM_Ground crossing the terrain»; measure fresh official M1 (predicted 3 → 2) and same-camera sheet pixels.
3. V004 on Moskovsky then reduces to Flora/GroundEl — same conflict #44 class as KPP1/Star.
