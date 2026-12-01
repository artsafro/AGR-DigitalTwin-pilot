# R237 — Moskovsky site NPM v001: shared MAF cleanup on GroundEl vs V004 (OBSERVE)

## Итог (для Артёма)

**H237 опровергнута; число не сдвинулось: 4 → 4 (медиана 3 из 3 во всех четырёх плечах, разброс 0).**
Общая очистка МАФ из `tools/blender/maf_site_set_build.py`, применённая к копии GroundEl пакета Московский v001,
сделала меньше, чем ожидалось:
- `MAF smoothing`: 721 → 5 мягких рёбер > 40° (максимум 46,48° → 40,57°), но проверка остаётся `fail`;
- `MAF flipped normals`: 220 → 220, без изменений. Шаг разворачивает 0 граней: его ориентация граней не совпадает
  с тем, как валидатор считает соседство граней после чтения FBX (на прочитанной копии та же функция предлагает
  896 разворотов при склейке по сетке 1e-5 и 24 без неё);
- `topology defects`: 2010 → 1977; `duplicate vertices` не меняется (правило SINTEZ 0,002 м, а шаг сваривает 1e-5 м);
- остальное в V004 не тронуто: зазор 970 пар < 5 мм, развёртка Ground 4446 (review), размеры МАФ `not_run`.

Контроли честные: нулевой круг через Blender (P) совпадает с оригиналом по каждой находке (отличается только размер
архива на 121 байт); испорченная копия K (48 развёрнутых граней) даёт `flipped 268, inconsistent 125` — проверка
ловит. Смещение вершин ≤ 5,2e-8 м; вид (рендер workbench, 4 камеры) отличается на 0,0002 % пикселей — это
приближение, подписанный лист приёмки не измерен. Пакет `passed=false` во всех 12 прогонах.

Вывод: брать этот шаг как общий шаг пакета **нельзя** — по флагу и сглаживанию он не доводит GroundEl до `pass`.
Следующий шаг (новая карточка): ориентировать грани на той же склейке, что и валидатор (`_weld_ids` 1e-5 по сетке),
и проверить 5 оставшихся рёбер. Даже тогда V004 не пройдёт без расписания МАФ по экземплярам (`maf_sizes`) —
вопросы R235 к Артёму по V001/V003/V006 всё ещё открыты.

## Contract (frozen before any measurement)

- Target (card #237 focus 2026-12-01): Moskovsky site NPM package v001 (#1979) to `passed`.
  R235/R236: 4 non-pass stages (V001 fail, V003 fail, V004 fail, V006 not_run). V001, V003 and V006 wait for
  Artem's answers (R235 questions 1-3; no new D-entry or conflicts.md change on `d12a952b`). V004 is the only
  stage whose failing findings have no open user question; this round measures the next V004 lever.
- Primary number (unchanged from R235): count of stages V001–V010 in the official report whose status is not
  `pass` (`fail` + `not_run` + `review` + error); stages absent from the NPM report are `absent`, not counted.
  A stage or finding turning `not_run` is a loss. Command per arm:
  `uv run --offline --locked agr validate ZIP --scene --profile npm --json`. Median of 3 rounds per arm, arms
  interleaved inside each round.
- Secondary (ledger, not a keep signal by itself): status of each V004 finding and its count.
- Hypothesis H237: the EXISTING shared MAF cleanup of `tools/blender/maf_site_set_build.py` (`cleanup`: weld
  1e-5 m, dissolve degenerate, drop zero-area faces, triangulate, `orient_outward`; then
  `flatten_soft_violations(obj, 40)`), applied only to `SM_MoskovskySosh1200_GroundEl` and exported with the
  archived assembly's exact FBX arguments, turns `MAF flipped normals` and `MAF smoothing` from fail to pass,
  lowers the GroundEl duplicate-vertex and topology counts, and changes no other finding status. Expected
  primary: 4 → 4 (V004 keeps `MAF dimensions vs specification` not_run, Ground UV review, clearance, Ground/Flora
  duplicates). H237 is confirmed only if both flips hold on 3/3 rounds with null parity; refuted otherwise.
- Arms (all on copies under NEW_OUT; the delivered ZIP and `assembled.blend` are read-only inputs):
  - `O` original ZIP `ca5b2128…f14d`.
  - `P` null round trip: `assembled.blend` `e8b92195…c816` opened, the four `SM_*` meshes exported with the
    archived arguments, no edit. Parity proof: `P` must reproduce `O` finding-by-finding (status and observed
    counts); if not, the round trip is a confound and the round is `inconclusive`.
  - `C` candidate: `P` + the cleanup above on GroundEl only.
  - `K` known-bad control: `C` + 25 deterministic GroundEl faces reversed (every 997th face). `MAF flipped
    normals` must fail on `K` (the check still bites after the step).
- Look: Blender workbench renders, 4 fixed oblique cameras, 960×540, `P` vs `C`: share of pixels whose max
  channel difference > 8/255; bound <= 0.5 %. This is a workbench proxy, not the signed acceptance sheet
  (which stays **not measured**). Max vertex move of `C` vs `P` (nearest surviving vertex per input vertex)
  reported; bound 1e-5 m (weld distance).
- Keep threshold: no code is kept in this OBSERVE round; a recommendation is published only when H237 is
  confirmed, parity holds and the look bound holds.
- Stop rule: 3 rounds × 4 arms, or 3 h wall time from the first arm build (then `inconclusive` + exact next
  command). Budget: one confirm series only; no new candidate inside this card.
- Forbidden: validator or tolerance edits, deselecting findings, editing delivered outputs or the job folder,
  touching #2001/Sokolniki, #2170–#2181 files, or other cards' research files.
- Invariance: per-object vertex/triangle counts in every arm; Ground, Flora and GroundElGlass are
  `not_exercised` by the candidate and must be byte-identical in mesh data (counts + coordinate hash) to `P`.
- Validator revision: `d12a952b89b5fc9dbdc6af705a0b2492f0ea8e50` (same as R236). Blender 5.1.2.
- Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r237/run.py NEW_OUT`
  (needs Drive inputs + Blender; replay limited otherwise). Diagnosis replay (read-only):
  `blender -b --factory-startup <SRC>/assembled.blend --python docs/research/autoresearch-delivery-package-r237/diag_flip.py -- <unzipped arm FBX> <repo> OUT.json`.

## Round log

Measured on `research/autoresearch-standing-237@69b0fbfaf4f7a691bf8de2659a159ea262447690` (validator code = `d12a952b`,
asserted by the driver: no `src/`, `tools/`, `standards/` diff). Blender 5.1.2. One series, 12 official runs,
72–90 s each (`exit 1` = report `passed=false`).

| Arm | ZIP SHA-256 | non-pass per round | median | V004 findings changed vs O (identical 3/3) |
|---|---|---|---|---|
| O | `ca5b2128…f14d` | 4, 4, 4 | 4 | — |
| P | `cb38cdba…921f` | 4, 4, 4 | 4 | none (archive size 48 853 733 → 48 853 612 B only) |
| C | `f38e3618…6549` | 4, 4, 4 | 4 | topology 2010 → 1977; smoothing 721 → 5 (max 40.57°), still fail |
| K | `b5779a4c…33de` | 4, 4, 4 | 4 | as C, plus flipped 220 → 268, inconsistent 0 → 125 (check bites) |

Stages every run: V001 fail, V002 pass, V003 fail, V004 fail, V005 pass, V006 not_run (V007–V010 absent from NPM).
Invariance: Ground, Flora, GroundElGlass vertex coordinate hashes identical in P/C/K (`not_exercised` by the step);
GroundEl 37 795 → 37 773 vertices, 47 344 faces kept. Cleanup facts: 0 faces reversed, 1 392 faces flat-shaded,
max vertex move 5.2e-8 m. Look proxy P vs C: 0.0002 / 0 / 0 / 0 % of pixels. Deviation from contract: K reverses
every 997th face = 48 faces, not 25 (the contract miscounted; the rule "every 997th" was applied as written).

Diagnosis (`diag_flip.py`, read-only): on the O readback `surface_facts` counts 220 flipped; `orient_outward` on raw
vertex ids proposes 2 flips, on the readback's grid weld (`_weld_ids`, 1e-5 m) 1 202. On the C readback: 220 flipped,
orient_outward 24 raw / 896 grid-welded. So the shared step's orientation pass and the validator do not see the same
face adjacency on this merged GroundEl; the docstring claim «mirrors the readback rule» does not hold here.

Evidence: `G:/Мой диск/AGR-evidence/237-moskovsky-v004-maf-cleanup/` — `SHA256SUMS.txt` SHA-256
`7ea99245be1897f54ed2b4c6ebce23ea05864625b5b641055822368b1c7c250c` (30 files), `receipt.json`
`34d012e0e92437d361bc24e4af041d204ea96d6403e680cf058378f654b73e19`. Arm ZIPs are not stored (rebuilt by the replay).

Next targets: (1) orientation on the validator's own grid weld, then the 5 residual > 40° edges, with O/P/K as here;
(2) V004 `maf_sizes`: per-instance split of GroundEl at `maf_points.json` placements vs `maf_plan.json` `dims_m`
(18 rows have full L/W/H) — measure how many instances are separable before proposing a package path;
(3) R235 questions 1–3 stay with Artem (V001/V003/V006).
