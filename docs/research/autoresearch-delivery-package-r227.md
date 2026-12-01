# R227 — Corpus reach of the UCX triangulation step + scene-level failure census (OBSERVE)

## Protocol (frozen before any validator run of this round)

Readiness `2026-12-01_0453`, blocker 3 (delivery package passes V001–V007 without Artem). R217 found the only
confirmed V003 lever (byte-level fan triangulation, `fbx_tri.py@9c7309d8`), R218 added exact `OO`
Geometry→Model ownership (`run.py@901b7db5`), R225 proved 3ds Max reads it. Before an issue for
`agr package triangulate` is opened, nobody has measured **how far it reaches**: how many delivered package
fixtures it touches and how many failed V001–V007 stages it removes at corpus scale, nor what the
remaining failed stages are at `--scene` level (R221 measured archive level only). #2001 is OPEN: Sokolniki is
excluded (R221 corpus already excludes it). #2162/#2165/#2169/#2170, #44, markings and GeoJSON are not touched.
No validator, tolerance, package or production code changes.

**H227**: on the R221 corpus (89 SHA-deduplicated non-Sokolniki package ZIPs, `predictions.json` of
`origin/research/autoresearch-standing-221`, hash `531d194c…`), the frozen static preflight
(`autoresearch-delivery-package-r227/preflight.py`, pure Python, no validator) predicts the step's reach exactly:

| Static class (frozen, `C:/x/ev_t_b532e834/pre1/predictions.json` sha256 `cceabb76…b59b5d0`) | n | Prediction (official `agr validate --scene --profile P --json`) |
|---|---|---|
| `ucx_only_fixable` — every non-triangle polygon sits in a UCX geometry the fan accepts | 8 | V003 `triangulated` fail → absent/pass in the after arm; failed V001–V007 paired delta ∈ {−1, 0} each of 3, never > 0 |
| `mixed` — UCX fixed, render n-gons remain (Truba v003, 25 128) | 1 | `triangulated` still fails; paired delta 0 ×3 |
| `not_fixable` (render n-gons only) / `refused_parse_or_ownership` (Truba package-vpm: non-bijective Geometry→Model) | 3 / 1 | step writes nothing → after = before bytes → **not_exercised** |
| `all_tri` | 76 | step is a byte-identical no-op → **not_exercised** (before arm still measured for the census) |

Variant parity witness (frozen): the step applied to R218 `mixed/before` (`63920a32…`) must reproduce R218's
published `mixed/after` archive byte-for-byte (`b9a55d2f…`; preflight already shows equality — recorded,
re-checked in run.py). Positive trigger witness: AC08 pilot-v010 `SM_Nku_1.zip` (`2fe98379…`, R218 positive).
Accepted controls on which the rule fires: TEC26 delivered VPM AC04 build-v003, AC05 build-v004, AC07
build-v005/v006. Negative: Truba mixed (fires, cannot clear).

**Metrics.** M1 = corpus sum of failed V001–V007 stages (stage `status == "fail"`), per fixture median of 3
fresh scene runs; before = every fixture; after = exercised fixtures re-run, `not_exercised` fixtures carry their
before value **by construction (identical bytes)** and are labelled as such, never as a measured after result.
M2 (census, the next-target ranking) = per (stage, finding) the number of fixtures and distinct objects (archive
stem) where it fails, and the number where it is the *sole* failed stage cause. Strata reported separately:
`delivered_or_checker` vs `stress_copy` (all paths of the SHA contain a mutation keyword).

**Look invariance.** The step keeps `Vertices` byte-equal on every edited geometry (R218 `geometry_parity`
assert) → max stored vertex move 0 m; protected geometries and non-FBX members byte-equal. Signed acceptance
sheet pixels: **not measured** (R217 measured AC08 renders identical; not re-run here).

**Keep / outcome rule.** H227 *confirmed* if all 3 rounds complete and every exercised fixture matches its
frozen row (no paired delta > 0, `ucx_only_fixable` → `triangulated` fail count 0, mixed → delta 0). Any miss with
complete data = *refuted*; budget stop or crash = *inconclusive*. Nothing is applied to delivered packages; a
keep means only "the recommended step's reach is as stated", input to a separate approved issue.

**Budget / stop.** One measured pair (AC07 v006 before/after, 4 s each, before-arm fails V001 GeoJSON, V003
triangulated, V004 topology; after-arm V003 `not_run` — no master) → 89 + 9 runs per round ≈ 8–15 min with
ELV light import; cap 3 600 s wall from replay start; after round 1, stop if remaining < 2 × round-1 time
(`budget_stop`, inconclusive, series not shortened). No retries of the same approach; one validator call per arm per
round; no stored reports reused.

**Budget amendment A1 (no exercised-fixture result read beyond the AC07 v006 budget pair already recorded above; seen only timings and the findings of the one non-exercised `all_tri` timing run below, which carry no H227 prediction).** The first launch (`C:/x/ev_t_b532e834/r227`,
driver `168b5388`) was killed by hand in round 1 after 12 before-arm runs (1.9–74 s, ELV 74 s) when fixture 13
(Vatutino Ground, 188 MB) ran long; a standalone timing of that fixture took **584 s** (`C:/x/ev_t_b532e834/vat.json`).
Three Vatutino Ground copies × 3 rounds ≈ 88 min alone, so the frozen 3 600 s cap could only end in `budget_stop`.
Cap raised to **12 600 s**, per-call timeout 900 → 1 500 s; fixture set, metric, predictions and outcome rule
unchanged; no fixture deselected. The killed partial run is not used as evidence. Run detached via
`suite_slot.py --card t_b532e834`; the card blocks with «measuring, resume when `C:/x/ev_t_b532e834/r227b/receipt.json` exists».

**Forbidden.** Editing deliveries or Drive inputs (hash-checked before and after), weakening validators or
tolerances, deselecting fixtures after seeing results, Sokolniki, reading stored reports instead of fresh runs.

**Replay.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r227/run.py NEW_OUT`
(Windows + Drive `G:/Мой диск/AGR-evidence` + Blender for `--scene`; replay limited to this host).
`run.py` re-runs the preflight into `NEW_OUT/pre`, asserts the frozen class/arm hashes, then measures.

## Результат (OBSERVE, ничего не применено к поставкам)

**H227 подтверждена** (`stop=complete`, 3/3 раунда, 0 промахов, `adopt=false`). Шаг `agr package triangulate`
(веер R217 + точное владение UCX R218) на корпусе R221 (89 пакетов без Сокольников) срабатывает ровно там, где
предсказал статический preflight: 8 `ucx_only_fixable` (все TEC26 VPM) — V003 `triangulated` fail→pass 3/3,
парная разница проваленных стадий −1/−1/−1 у каждого; Truba mixed — 0/0/0 (рендер n-gon остаются). M1 (сумма
проваленных V001–V007, медиана из 3): **165 → 157** (−8; остальные 81 пакет `not_exercised`, их after = before
по построению, байты идентичны). Ни один из 8 не становится проходящим: у всех остаётся V001 (GeoJSON/Ground/
состав), у 4 ещё V004 topology. Сдвиг вершин 0 м (Vertices байт-равны); пиксели листа приёмки **не измерены**.

**Вывод для шага**: охват узкий (8/84 поставленных/checker-пакетов, один объектный класс — TEC26 VPM с UCX-n-gon).
Шаг стоит делать как часть общего package-fix, но сам по себе блокер 3 не закрывает.

**Перепись остатка (delivered_or_checker, 84 пакета, 7 проходят V001–V007 — все KPP1 SM/package-v002..v008):**

| Находка | пакетов | объектов | единственная проваленная стадия |
|---|---|---|---|
| V004 topology defects | 48 | 20 | 1 |
| V001 GeoJSON | 36 | 10 | 11 |
| V001 FBX count | 26 | 12 | 10 |
| V001 Ground FBX | 22 | 10 | 10 |
| V004 co-directional clearance | 18 | 5 | 1 |
| V003 ground skirt depth | 17 | 4 | 0 |
| V003 triangulated | 13 | 7 | 0 |
| V002 system units | 8 | 2 | 4 |

Наборы проваленных стадий: только V001 — 21 пакет (KPP1 черновики/NPM, AC08 checker/NPM), V001+V004 — 20,
V001+V003+V004 — 11, V003+V004 — 10, только V002 — 4. Следующий рычаг с наибольшим «до прохода» — V001 состав пакета
(GeoJSON / Ground FBX / число FBX: 21 пакет падают только на V001); по объёму — V004 topology (48 пакетов).

**Нестабильно (отдельно, не результат H227):** три стресс-копии Vatutino Ground (188 MB, `all_tri`, не
задействованы шагом). В раунде 2 сценовая проверка у всех трёх упала по таймауту Blender
`src/twinqa/scene.py:67 readback(timeout=600)` (прогоны 587–754 с) → V002–V005 `not_run`, число проваленных
стадий 3→1 (4→2). Медиана из 3 это гасит, но **таймаут читается как «меньше ошибок»** — счётчик проваленных
стадий зависит от загрузки ПК на крупных Ground. Общий `passed=false` сохраняется (V001), т.е. ложного прохода нет.

**Не измерено:** пиксели листа приёмки; NPM/VPM в Max/SINTEZ/xView; Сокольники (#2001 открыт); ручные ворота.
Время: раунды 3936/4355/4174 с, всего 12 482 с при лимите 12 600 с (A1).

**Квитанция:** `C:/x/ev_t_b532e834/r227b/receipt.json` sha256 `08255bb3b90da82dabe2cb0267eeb56a8e4a7577f1c4239068cf3a89e0ae604c`
(head `70f7d839`, manifest `f96bf4d5…8e8d`, runs.jsonl `dc93a345…c21a`). Копия + отчёты всех 294 прогонов + preflight:
`G:/Мой диск/AGR-evidence/227-ucx-triangulation-reach/`, `SHA256SUMS.txt` sha256
`b4e03dd1e034c39dbdded6a98cd205ba631a735e055181b1849508bc96e327ba` (617 файлов). Копии входов `iso/` (1 GB) не
переносились: они привязаны хешами в manifest.json к исходникам Drive.

**Следующие цели:** (1) V001 состав пакета на 21 пакете «только V001» — какой одной правкой упаковки они проходят
(GeoJSON рядом с VPM, Ground FBX в NPM), сначала known-bad контроль; (2) V004 topology defects (48 пакетов, 20
объектов) — разложить по типу дефекта; (3) отдельная issue: `readback(timeout=600)` даёт `not_run` на Ground ≥ 188 MB
под нагрузкой — сделать таймаут видимым провалом/повтором (не ослабляя проверку).
