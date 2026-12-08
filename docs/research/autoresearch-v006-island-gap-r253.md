# R253 — Moskovsky NPM V006: layout-free per-image island gap (OBSERVE)

## Результат (русский)

**Гипотеза H253: частично подтверждена / частично опровергнута.** Официальный счётчик не изменился: на последней
копии Московского (ZIP `6f1b41da…cf77`) три свежих запуска `agr validate` дали **4, 4, 4** непройденных стадий
(медиана 4, разброс 0; V001/V004 fail, V003/V006 not_run, V002/V005 pass) — как в R252. Валидатор и пакет не менялись.

Что измерено (только чтение FBX, без правок):
- **Flora** (2048 px): 150 островов → 12 кластеров, минимальный зазор **62,9 px** без всякой раскладки; между
  разными прямоугольниками — 91,7 px. Проверка «8 px» проходит и без исторической раскладки.
- **GroundEl** (512 px): 1148 островов → 31 кластер. Чисто геометрическая проверка находит **6 пар ближе 8 px**
  (минимум 0,74 px), но все 6 — внутри одного и того же прямоугольника, то есть это одна и та же текстура, а не
  «соседние острова с разными изображениями» (рег. с. 9 §5.4). Между разными прямоугольниками минимум **10,24 px**
  (R252 по прямоугольникам: 8 px). Вывод: **проверка без раскладки даёт 6 ложных срабатываний**; нужен
  источник «какой остров какую область текстуры берёт» — пораскладочный (per-image) layout, как рекомендовал R252.
- **Контроль-брак:** ближайшая пара разных прямоугольников сдвинута в памяти с 10,24 до 7,0 px → флаг появился
  (cross-rect < 8 px: 0 → 1). Порог 8 px работает.
- **Слот 10 (`Ground_10`, разметка):** своя картинка 2048 px (16,9 КБ), 30 граней, 2 острова: внутри тайла зазор
  1278,8 px, но острова касаются краёв u = 0 и u = 1 и через шов тайла смыкаются (зазор **0 px**) — это одна полоса,
  разрезанная швом, т.е. карта используется как **тайловая**. В r1 тот же слот (8796 граней, 70 островов) имел 7 пар
  < 8 px и 0,19 px через шов. По [D450] тайловыми считаются только слоты из явного списка (здесь 1–9); слот 10 в
  списке нет → вердикт V006 для него сам по себе не выводится, **нужно решение Артёма**.

Рекомендация (общий шаг пакета, отдельной карточкой): V006 `UV atlas padding` для сайтовых NPM — пораскладочная
проверка по каждому встроенному изображению: (1) острова по совпадающим UV в пикселях изображения, (2) владение
областью из привязанного к FBX layout (GroundEl 512, Flora 2048), (3) зазор только между разными областями,
(4) явный список D450, (5) отсутствие layout у нетайлового изображения → not_run/fail, не pass. С таким шагом
V006 станет `pass`, только если слот 10 будет решён (в список D450 или отдельный layout) → счётчик 4 → 3.

**Решение после замера (Артём, 2026-12-04, «Да»):** слот 10 — тайловая разметка. Материал
`M_MoskovskySosh1200_Ground_10` внесён в [явный список D450](../domain/areas/uv-atlas.md#explicit-tiled-ground-materials-d450).
Это не `pass` по V006: результат замера остаётся `[4, 4, 4]`. Изменения валидатора и запись раскладки с SHA-256 FBX
вынесены в отдельную работу; переход с 4 до 3 пока не измерен.

## Result details (English)

- Hypothesis parts: (a) layout-free >= 8 px — **confirmed for Flora, refuted for GroundEl** (6 same-rectangle pairs
  < 8 px, min 0.7422 px; cross-rectangle min 10.2395 px, all 31 clusters inside exactly one R252 rectangle);
  (b) injected 10.2395 -> 7.0 px on the closest cross-rectangle pair: `under_8px_cross_rect` 0 -> 1 — **confirmed**;
  (c) slot 10 in-tile 1278.8259 px, seam-wrapped 0.0 px, min border 0 px — **confirmed**; the frozen receipt
  says `needs decision` as of measurement. The later approval records the classification, not a validator result.
- Flora/GroundEl numbers are identical on r1 (`bbfb7ff6…`) and latest (member SHA-256 in the receipt).
- Official: `[4,4,4]`, median 4, spread 0, wall 152.3 / 111.9 / 98.8 s, exit 1; the three JSON reports are
  byte-identical (`85872733…ad81`); V006 = 14 pass findings + `UV atlas padding` not_run.
- Not measured: acceptance-sheet pixel diff and vertex moves (no candidate; 0 by construction, same bytes);
  D450 slots 1–9 (`not_exercised`); `M_Glass_01` (untextured); Flora opacity map content.
- Deviations from the contract, recorded: clusters are reported under rule A (area overlap) and rule B (touching
  merges, components of the union); both give identical gaps here. The injected pair is the closest
  *cross-rectangle* pair (the closest overall pair is same-rectangle and already < 8 px), so the classification by
  the R252 rectangles is used for the control and the verdict basis — the layout-free part alone is the refuted (a).
- Receipt (contains workstation paths, so kept only in the evidence folder, not in git):
  `G:/Мой диск/AGR-evidence/253-moskovsky-v006-island-gap/receipt.json` SHA-256
  `bf2fcacac5bf800451d8990fc08966616229b61c09b561bc1b3c76d842d61f7d`, code `14341a8a9f95e5eaa3cc86c4c570051685457b5c`.
  Folder `SHA256SUMS.txt` SHA-256 `6debeddee8849af862e4b9c627b047f257dc3b3791b22a80d33660b22065ae8a` (receipt,
  3 official JSONs, run.py `49bccfc7…7ac5` = this branch's harness at `14341a8a`).
  Diagnostic wall: ~17 s per ZIP.

Status: contract frozen before measurement (2026-12-04, commit `3ed0fff4`); result measured at `14341a8a`.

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
