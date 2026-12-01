# R221 — corpus census of archive-basename failures + report-only preflight (OBSERVE)

## Итог (для Артёма)

Проверил все 89 уникальных пакетов NPM/VPM на Drive (кроме Сокольников): 285 официальных запусков
`agr validate`, 3 раунда, все результаты одинаковые, байты архивов не менялись. Неправильное имя архива
даёт ровно **1 из 73** проваленных стадий V001–V007 (AC06 VPM `SM_Prg_1-VPM.zip`, V007; копия с правильным
именем 2→1 ×3). Значит, переименование — не главный рычаг. Главная причина на уровне архива — нет GeoJSON у
VPM (41 из 53, у 38 это единственная причина V001) и NPM без Ground (FBX count 26, Ground FBX 22 из 36).
Гипотеза H221 в замороженной форме **опровергнута** (1 ложное срабатывание на NPM: ошибка имени уходит в V012,
не в V001–V007). Побочная находка: при неверном имени NPM-архива валидатор **пропускает** проверку
`Ground FBX` — ошибка исчезает из отчёта (на KPP1 0000_Kpp_1-X: была `Ground FBX` fail, стала не проверена);
в VPM неверный адрес текстуры скрывает `map set`. Рекомендация: отчётная проверка имени (preflight) перед
валидатором, а валидатор не должен пропускать проверки содержимого при плохом имени. Готовые пакеты не менялись.

## Result — H221 refuted as frozen (1 FP); VPM arm exact; census: names cause 1/73 failed stages

Series `complete`: 285 official invocations, 260.8 s wall (validate) / 256.7 s summed per-run; every arm's full
stage/finding signature identical across the 3 rounds (0 unstable fixtures); ZIP SHA-256 unchanged after all
285 runs (max stored-vertex move 0 m). Archive-level only (no `--scene`): V003–V006 scene findings `not_run`
= **not measured**. Receipt `autoresearch-delivery-package-r221/result.json`.

| Fixture | Arm | Failed V001–V007 ×3 | Name-dependent fails ×3 | Note |
|---|---|---|---|---|
| AC06 `SM_Prg_1-VPM.zip` (TP) | orig → canon `SM_Prg_1` | 2,2,2 → 1,1,1 | 41 → 0 | paired −1 ×3; no new failed stage; replicates #220 |
| AC06 `0000_Prg_1-NPM.zip` (**FP**) | orig → canon `0000_Prg_1` | 1,1,1 → 1,1,1 | 0 → 0 | orig fails V012 `archive name` (outside oracle); canon: V012 `FBX names` pass, **exposes** V001 `Ground FBX` fail |
| `SM_Vatutino_Ground` (#1261 mutation copy) | orig → inject `-X` → restore | 2 → 2 → 2 | 0 → 70 → 0 | inject adds `main FBX`/`FBX set`/`texture address`, **hides** V007 `map set` (missing Diffuse); size limit 1024→500 MiB; restore = orig 3/3 |
| KPP1 site-v003 `0000_Kpp_1` | orig → inject `-X` → restore | 1 → 1 → 1 | 0 → 0 → 0 | inject **hides** V001 `Ground FBX` fail (check skipped when NPM_ARCHIVE does not match); V012 `archive name` fail; restore = orig 3/3 |

Confusion (P vs oracle on orig): TP 1, FP 1, FN 0, TN 87, refuse 0, not measured 0. Census M1 sum (medians):
orig **73** → with canonical copies **72**. Distribution: 22 fixtures 0 failed, 61 one, 6 two; failed stages
V001 ×67, V007 ×6. Failing findings (fixtures; sole cause of that stage):

| Profile | Finding | Fixtures | Sole |
|---|---|---:|---:|
| VPM | V001 `GeoJSON` | 41/53 | 38 |
| VPM | V001 `foreign files` | 2 | 0 |
| VPM | V001 `main FBX` / `FBX set` | 1 / 1 | 0 |
| VPM | V007 `map set` / `map size` / `texture name` / `texture address` | 2 / 2 / 1 / 1 | all sole |
| NPM | V001 `FBX count` | 26/36 | 4 |
| NPM | V001 `Ground FBX` | 22/36 | 0 |

Interpretation:
- A basename preflight is correct for VPM (1/1 TP, 52/52 TN, injection detected 3/3) but its scored effect on the
  corpus is −1 stage of 73. For NPM the name error is a V012 finding; the frozen oracle omitted V012, hence the FP.
  No threshold or oracle was re-tuned after scoring.
- **Masking (side finding, measured 3/3):** a malformed NPM archive name skips `Ground FBX` and `FBX names`
  (`validate_npm_zip` `else` branch), and a VPM texture-address mismatch `continue`s past `map set`. A wrong name
  can therefore remove a real content failure from the report. No corpus fixture flips V001 to pass this way
  (every Ground-less NPM also fails `FBX count`), so M1 never improved by renaming — **not exercised** as a stage flip.
- The archive-level lever for blocker 3 is GeoJSON presence on VPM (38 packages fail V001 only for it) — an
  authorization/data question (no fabricated coordinates), and NPM Ground-less OKS packaging (`FBX count`).

Recommendation (OBSERVE, nothing applied): (1) issue: validator must still run `Ground FBX`/`FBX names`
(NPM) and `map set` (VPM) when the archive or texture name does not bind, or report them `not_run` — regression
= `0000_Kpp_1-X` (Ground FBX must stay `fail`) and `SM_Vatutino_Ground-X` (`map set` must stay `fail`);
(2) a report-only `agr package name-check` (core = `preflight.py` logic, V012 included in its oracle) run before
`agr validate`; never auto-rename a released ZIP; (3) GeoJSON audit per VPM object before any V001 remedy.

Evidence: `G:/Мой диск/AGR-evidence/221-basename-census/` — `SHA256SUMS.txt` SHA-256
`3a83a59c07ef6541dedbe7d3c1652aa6a77abfbefe0d180bd5ddffa0f10d421a` (5 files: result.json `3f495c33…35e2`,
runs.jsonl, validate.log, predictions.json, runs-stdout.tar = all 285 stdout/stderr, ZIP hardlinks excluded).
Note: the contract's `predictions.json` hash `5ccc5392…c991` is of the CRLF working file; Git stores it LF-normalised.
Replay limited to a host with Drive `G:` (fixtures are the pinned Drive files; `inventory` re-hashes them).

## Frozen contract (written and committed before any validator run)

Readiness `2026-12-01_0052`, blocker 3 (delivery package passes the official checks without Artem). Continues
#220 next (1): «measure a report-only `package_core` basename preflight on additional packages». Production
code pinned at `088660c913fbf5d24bbaf6d3cec950a81a90c739` (origin/main). No product change, no edits to
delivered packages (originals on Drive are only read), no weakened checks/tolerances, no Max/SINTEZ/xView.
Sokolniki held out (#2001 open; 3 Sokolniki ZIPs excluded by path filter). #2162/#2165 own other checker defects;
V004 inter-piece (#44) and Moskovsky markings wait for Artem and are not touched.

**Corpus (frozen):** every ZIP > 100 kB under `G:/Мой диск/AGR-evidence` whose basename matches
`^(SM_|[0-9]{4}_)…\.zip$`, path not containing `sokol` (case-insensitive): 142 paths (`corpus.txt`,
SHA-256 `22dc64b7…7239`), folded by (SHA-256, basename) into **89 fixtures** (53 duplicate paths). Includes
accepted deliveries (KPP1 #1609 v004, TEC26 FINAL, Moskovsky `0000_MoskovskySosh1200`, Staropetrovsky
`0205_ProezdStaropetrovskyi_ZU_7_A`, Vatutino) and known-bad checker-mutation controls (#1261 corpus).
Accepted/rejected status is not re-labelled here; the census only measures name binding.

**Preflight P (frozen, `preflight.py` SHA-256 `6079acd0…92f3`):** reads member names only. VPM: archive stem
must equal the unique main FBX stem, every `_Light` FBX and every `T_{Address}` texture address. NPM: unique
stem of `*_Ground.fbx` ∪ `*_NN.fbx` parts. Classes `clean` / `candidate` (exactly one valid canonical stem C ≠
stem) / `refuse` (ambiguous). Grammar imported from the validator (`VPM_ARCHIVE`, `NPM_ARCHIVE`, `VPM_NAME`).
Predictions frozen in `predictions.json` (SHA-256 `5ccc5392…c991`): **87 clean, 2 candidate, 0 refuse** —
candidates `tec26-oks/AC06/build-v014/SM_Prg_1-VPM.zip` → `SM_Prg_1` (the #220 witness) and
`tec26-oks/AC06/build-v014/0000_Prg_1-NPM.zip` → `0000_Prg_1` (new, NPM).

**Name-dependent findings (oracle):** VPM `V001 main FBX`, `V001 FBX set`, `V007 texture address`; NPM `V012
FBX names` and `V001 Ground FBX` only when a `*_Ground.fbx` member exists (a Ground-less OKS package fails
`Ground FBX` regardless of name — not name-dependent).

**Measurement:** official `uv run --offline --locked agr validate ZIP --profile {vpm|npm} --json`
(archive-level, no `--scene`: name binding is archive-level; scene stages stay `not_run` and are **not
measured**), 3 rounds, each run in a fresh directory holding a hardlink of the pinned fixture bytes under the
arm's name (no sidecars, no master). ZIP SHA-256 re-checked after every run (max stored-vertex move 0 m by
byte identity). Score M1 = count of V001–V007 stages with literal `fail`, median of 3.

| Arm | Fixtures | Expected |
|---|---|---|
| orig | all 89 | — (census) |
| canon | 2 candidates | name-dependent fails orig > 0 → canon 0; paired M1 delta ≤ 0 each round; VPM AC06 −1 (replicates #220) |
| inject `<stem>-X` | first clean VPM and first clean NPM by SHA-256 (frozen rule: `SM_Vatutino_Ground` mutation-corpus copy, `0000_Kpp_1` site-v003) | P predicts candidate; name-dependent fails 0 → > 0; paired delta ≥ 0 |
| restore | same 2 | full stage/finding signature equal to orig in every round |

**H221:** P is exact on the corpus — every `candidate` has name-dependent failures on orig (TP), every `clean`
has none (no FN), and the canonical copy removes all of them. Secondary census number: how many of the 89
fixtures' failed V001–V007 stages are name-caused (M1 sum orig vs canonical).
Refuted if any FN or FP, or a canonical copy adds a new failed stage. Instability (signatures differing across
rounds) is reported per fixture, not averaged away.

**Budget / stop rule:** ≈ 285 official invocations; hard cap 1 800 s wall for the series (measured ~3 s/run in the
probe). If round 1 projects > 1 800 s the series stops `inconclusive` and the resume command is published
(`run.py validate` is resumable from `runs.jsonl`). No shortened median, no threshold tuning, one candidate rule.

**Not measured by design:** acceptance-sheet pixels (no bytes change; any rename is a copy), scene stages
(V003/V004/V005/V006 geometry), SINTEZ, transfer to Sokolniki.

Replay (host with Drive `G:` and the locked venv):
```
uv run --offline --locked python docs/research/autoresearch-delivery-package-r221/run.py inventory OUT docs/research/autoresearch-delivery-package-r221/corpus.txt
uv run --offline --locked python docs/research/autoresearch-delivery-package-r221/run.py validate OUT
uv run --offline --locked python docs/research/autoresearch-delivery-package-r221/run.py summarise OUT
```
`inventory` re-hashes every input; `predictions.json` must reproduce byte-for-byte (full-manifest hash preflight).
