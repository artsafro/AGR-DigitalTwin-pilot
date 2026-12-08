# Autoresearch #251 — V004 GroundEl on the Moskovsky pilot copy (OBSERVE)

## Кратко (по-русски)

Передача от владельца #2233 (оркестратор, 2026-12-04 02:00): найти причину провала V004 на `SM_MoskovskySosh1200_GroundEl`
в пилотном ZIP `f22d6ba1…7191` и проверить общий шаг очистки `agr package` на копии. Режим OBSERVE: поставка, валидатор и
допуски не менялись; все замеры — официальный `agr validate --scene --profile npm` на копиях, 3 прогона, разброс 0.

**Итог гипотезы «общий шаг сварки делает V004 GroundEl зелёным» — опровергнута.** V004 остаётся `fail` во всех вариантах;
число непройденных V001–V010 = 4 (V001, V003, V004, V006) везде. Причины найдены и разделены на классы:

| Класс | Куски | Дубли вершин | Вклад в гейт 2013 | Что лечит |
|---|---|---|---|---|
| Ограждения: одиночные вертикальные панели, каждая со своими вершинами, стыки ≤ 1,8 мм | 19 | 703 | 1070 (+35 внутренних пересечений) | безопасная сварка убирает 680 из 703; но панели односторонние и часть смотрит внутрь → «перевёрнутые нормали» растут 200 → 576 |
| Тонкие плиты (z < 0,2 м): отдельные замкнутые доски, касающиеся рёбрами | 91 | 628 | 940 | сварка невозможна без неманифолдных/несогласованных рёбер (полная сварка: 288 несогласованных, 1728 перевёрнутых) |
| Мягкие рёбра 40–46° (низкополигональные круглые профили, 8–9 сегментов) | 109 + 91 | — | — | добавить сегментов на этапе МАФ; порог 40° не менять |
| Сонаправленные грани < 5 мм (953 пары, много 0 мм) | — | — | — | не сварка; совпадающие грани |

Варианты (медиана из 3, все прогоны одинаковы):

| Вариант | ZIP SHA-256 | Гейт топологии | Дубли вершин | Перевёрнуто / несогл. / неопр. | Мягкие > 40° | Сонапр. < 5 мм | Плохих находок V004 | Макс. сдвиг вершины |
|---|---|---|---|---|---|---|---|---|
| База (копия пилота) | `f22d6ba1…7191` | 2013 fail | 1335 fail | 200 / 0 / 41 | 721 | 953 | 6 | 0 |
| B: полная сварка 2 мм | `c293b366…0f60` | **0 pass** | 7 (не pass) | 1728 / **288** / 14 | 721 | 1175 | 5 | 1,79 мм |
| C: безопасная сварка 2 мм | `f28b1b0b…e9e3` | 1009 fail | 655 fail | 576 / 0 / 14 | 721 | 923 | 6 | 1,01 мм |

Не добавлять общий шаг сварки в упаковку. Безопасная сварка сама по себе V004 не закрывает и увеличивает число
перевёрнутых граней; полная сварка (B) обнуляет гейт топологии ценой неманифолдных/несогласованных рёбер.
Артём принял три правки исходной модели на этапе МАФ [D464]; план проверки ниже, правки не выполнялись.

## Contract (frozen for this round)

- Fixture: copy of `G:/Мой диск/AGR-evidence/moskovsky-v001-e2e/pilot-one-plot/trial-combined/0000_MoskovskySosh1200.zip`,
  SHA-256 `f22d6ba11d87048fe1911f17a9dee0968049c46b7e8d9681d735a70254c97191` (re-hashed after copy to `C:/x/ev_r251/pilot.zip`).
- Metric (card ONE number): count of applicable V001–V010 stages not `pass` (fail + not_run + error); secondary = count of
  non-pass V004 findings and the raw GroundEl counts (topology gate, duplicate vertices, flipped/inconsistent/undetermined,
  soft > 40°, co-directional < 5 mm).
- Command: `uv run agr validate <ZIP> --scene --profile npm --json` at code `45e41df1` (pilot main), 3 runs per variant,
  median. The extra pilot arguments (`--ground-area-m2`, `--footprint-holes`, `--ground-materials`, `--master`) only feed
  V001/V003/Ground area; the baseline reproduces the stored `validate-final-head.json` V004 numbers exactly.
- Keep threshold: a variant is a candidate only if V004 non-pass findings drop and no V004 finding gets worse.
- Forbidden: editing the delivered or pilot ZIP, changing validator code/thresholds/tolerances, dropping faces.
- Stop rule: one round (cause + one candidate family); a decision the user owns ends the round (0-PARK).
- Look: acceptance-sheet pixel diff **not measured** (no render this round). Bound: corner normals, UVs and all other bytes
  are untouched by construction; max vertex move 1.79 mm (B) / 1.01 mm (C).

## Round log

1. Baseline x3 → 4 non-pass stages; V004 6 non-pass findings (topology 2013, duplicate vertices 1335, flipped 200,
   soft 721, co-directional 953, MAF dimensions not_run — no `maf_sizes` given). Identical to the stored pilot result.
2. Cause probe (`dump_groundel.py` in Blender 4.4 with the readback's import settings + `analyze.py` with the
   validator's own `count_defects` / `surface_facts`, per [D443] piece): one material, 3244 pieces; 1981 of the 2013 gate
   are duplicate vertices/edges, 35 intra-piece intersections. Largest piece = site fence 298 × 238 m, 558 vertical
   triangles, every vertex doubled (spread ≤ 1.1 mm). `classes.py` splits the gate into fences (1070) and thin slabs (940).
3. Candidate B (`weld_package.py`, full weld at 0.002 m using the validator's `_cluster_ids`, raw FBX rewrite reusing
   `dt_ai.geometry.package_triangulate` reader/writer): gate 0, but 288 inconsistent edges and 1728 flipped faces appear —
   welded touching boards/panels with opposite winding. Refuted as a fix.
   (A first B attempt `weld_a.zip` had a label/index bug, max move 301 m; discarded, not measured, not published.)
4. Candidate C (`--safe`: undo any cluster that would make an edge non-manifold or same-direction): fences weld (703 → 23
   duplicates), slabs untouched (628 remain, 654 clusters blocked); flipped grows 200 → 576 because joined fence rings
   become volume-determined (undetermined 41 → 14) and their single-sided panels face inward. Refuted as a stand-alone fix.
5. Controls: baseline (known-bad) flags all classes; idempotence — B on B and C on C merge 0 vertices, max move 0.

## Approved MAF-stage follow-up [D464] (plan only)

Artem, 2026-12-04: «Все принимаю» (card `t_a8980ca6`, 08:11 decision note). Apply only to the affected Moskovsky NPM
GroundEl parts, in [site trail step 7, MAF selection and build](../../routes/site.md#stages-owner-boundary-and-evidence), before NPM-light/atlas,
placement and packaging. Use the [MAF modelling procedure](../../.agents/skills/model-maf/SKILL.md#step-3--model-from-the-reference)
for authoring and smoothing readback; do not add a ZIP cleanup hook.

| Scope | Authoring action for a separately authorized copy | Read-only inputs for binding the affected parts |
|---|---|---|
| Fence panels | Build the second side and join the perimeter into a closed solid with outward normals, not two coincident reversed faces. Verify the actual source construction/material first; no blanket change to NPM opacity-plane rules. | [Fence kit](../../jobs/moskovsky-sosh1200/maf/fence_kit.md) and [fence placements](../../jobs/moskovsky-sosh1200/maf/fence_lines.json); use source dimensions, never the kit's unresolved proposals or invented dimensions for 35/39 [D449]. |
| 91 thin slabs | Make one connected body per slab from its touching boards, removing internal contact faces while retaining the exterior envelope and visible joint appearance. Do not merge neighbouring slabs together or move boards apart. | [MAF plan](../../jobs/moskovsky-sosh1200/maf/maf_plan.json) and [library match](../../jobs/moskovsky-sosh1200/maf/library_match.md); bind probe pieces to authoring objects before any edit. |
| Affected round profiles | Add segments to the 8–9-segment profiles only; keep the 40° V004 threshold and verify the actual soft-edge angles after export. | Same MAF plan and library-match files; identify profiles from the hash-bound R251 class readback, not from similar-looking names. |

**Bounds and evidence for the next lane.** Locate the MAF v002 authoring inputs via the [job state](../../jobs/moskovsky-sosh1200/STATE.md)
and its `site-npm-v001/assemble-config.json` snapshot; use the [#2233 pilot receipt](../../jobs/moskovsky-sosh1200/2233/README.md)
and the R251 manifest below to bind them to the measured `f22d6ba1…7191` baseline. That snapshot is a locator, not a replay
command. Freeze source paths, hashes and the source-object mapping before authoring. If a part cannot be bound or its
construction conflicts with the NPM opacity rule, stop that part and report the source gap; do not infer geometry from the
merged delivery FBX. Start with one source-bound witness per class and an untouched passing control; expand only to the
three affected classes. Preserve placement, scale, materials, atlas appearance and the shared NPM triangle budget.

In that follow-up only, compare the frozen baseline to one combined candidate in a new diagnostic output location.
Use the same `agr validate` command and options for each side (median of 3, record spread and JSON), with exact exported
FBX readback. Report the GroundEl topology gate count (baseline **2013**), flipped faces (**200**), and non-pass V001–V010
count (**4**: V001 `fail`, V003 `not_run`, V004 `fail`, V006 `not_run`). Report the remaining IDs and reasons; missing
OKS/manifest, `--master` and `npm_atlas.json` inputs are separate from this MAF fix. `not_run` and `error` count as
unresolved, not an improvement. Check the other V004 findings for regression (including soft edges and co-directional
faces), the total triangle budget and acceptance-sheet pixel diff (≤ 0.5%); report maximum vertex move and its measurement
method. Stop after this candidate. Success for this plan means V004 actually passes without a regression, not just a lower
topology count; no candidate or appearance delta was measured in this documentation update.

## Replay

Probe scripts (hash-bound in `SHA256SUMS.txt`, kept out of git to avoid a research harness in the tree):
`G:/Мой диск/AGR-evidence/2233-v004-groundel-r251/{weld_package,dump_groundel,analyze,classes,summ,piece_probe}.py`;
run them with `PYTHONPATH=src` from a pilot worktree at `45e41df1`.

```
uv run python $EV/weld_package.py PILOT.zip OUT.zip [--safe] --report R.json
uv run agr validate OUT.zip --scene --profile npm --json > V.json
python $EV/summ.py V.json
blender -b --factory-startup -P $EV/dump_groundel.py -- GROUND.fbx DUMP.json
uv run python $EV/analyze.py DUMP.json A.json && python $EV/classes.py A.json
```

Evidence (ZIPs, 9 validate JSONs, weld reports, analyses, probe scripts): `G:/Мой диск/AGR-evidence/2233-v004-groundel-r251/`,
`SHA256SUMS.txt` (22 entries) SHA-256 `920acc6e02ea3b5065fea503d8691e89a1323de3f3571c993543ae3ef1572833`.
The probes are research scripts, not a shipped step; a real `agr package weld` needs its own issue, tests and review.
