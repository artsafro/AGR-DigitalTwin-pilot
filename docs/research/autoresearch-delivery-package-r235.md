# R235 — Moskovsky site NPM v001 to `passed`: stage blocker ledger (OBSERVE)

## Кратко (для Артёма)

Пакет Московский v001 (`0000_MoskovskySosh1200.zip`, SHA-256 `ca5b2128…f14d`) не проходит 4 из 6 официальных
проверок V001–V006, которые профиль NPM выдаёт в диапазоне V001–V010 (V007–V010 в отчёте NPM нет). Медиана 3 из 3
свежих прогонов `agr validate --scene` = **4**, разброс [4, 4], отчёты побайтно одинаковы. Ни одна из 4 проверок не может
стать `pass` общим шагом пакета на имеющихся исходниках: в каждой есть находка, которой не хватает исходника, пути в
CLI или вашего решения. Гипотеза H235 («ни одна стадия не переключается без новых исходников/решений») **подтверждена**
на этом пакете; изменений кода и пакета нет, PR нет. Чтобы число пошло вниз, нужны три ответа (см. «Вопросы»).

## Frozen contract (written before the series)

- Target: one delivery, the Moskovsky site NPM package v001 (#1979, readiness `2026-12-01_0854` blocker «5,6,7,8»).
  Input: hash-pinned copy `C:/x/ar235/in/0000_MoskovskySosh1200.zip` of
  `G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip`
  (SHA-256 `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d`, same bytes as R205's W copy).
- Metric (ONE number): count of stages V001–V010 in the official report whose status is not `pass`
  (`fail` + `not_run` + `review` + error count; stages absent from the `npm` report are listed as `absent`, not counted).
  A stage turning `not_run` is a loss. Command: `uv run --offline --locked agr validate ZIP --scene --profile npm --json`.
  Median of 3 fresh runs; keep threshold: −1 stage on all 3 runs with look unchanged (sheet pixel diff ≤ 0.5 %, max
  vertex move reported) and the fix firing on a known-bad control.
- Stop rule: one round (≤ 60 min measurement); stop at the first round whose ledger shows no stage that a shared step
  can flip with available sources.
- Forbidden: weakening a validator/tolerance, editing the delivered/accepted outputs, synthetic inputs posing as sources
  (e.g. an invented footprint or an empty `--footprint-holes`), touching #2170–#2181, Sokolniki (#2001 open).
- Budget: baseline series only (3 × ~3 min); a candidate round is entered only if the ledger names a flippable stage.

## Result — H235 confirmed; next blocking check needs a decision, not code

Measured at `3090d9904cb863073fe2e7eb4828bc46479b9bde` (validator `code_commit`), standards `533991c8de3a…`.
Walls 171 / 83 / 94 s; counts 4 / 4 / 4; stage vectors and non-pass findings identical; the three reports are
byte-identical (SHA-256 `c01c5cb9b6c1e945300a…`).

| Stage | Status | Non-pass findings | Why it cannot flip now |
|---|---|---|---|
| V001 | fail | `FBX count` 1 ∉ 2..21; `build manifest` not_run | **blocked: no source** — no OKS FBX of the school in this job (passport: «OKS delivered by another job, or the site ZIP goes alone with V001 fail?»). `agr build-manifest build` exists for the second finding; not measured (cannot change the stage). |
| V003 | fail | `ground skirt depth` 0.018 m; `ground footprint coverage`, `ground footprint hole coverage`, `master quads` not_run | Footprint area/rings: **blocked: no source** (no OKS footprint); hole coverage also conflicts with the user decision 2026-11-26 «no hole, cap = Paving ID» (`specs/ground_site_v003.json` `unhatched.reason`), so a real footprint would turn it `fail`, not `pass`. No Ground quad work FBX for the merged site FBX. Skirt: markings inside `SM_Ground` (R213/R215 fixes refuted). |
| V004 | fail | GroundEl topology 2010, MAF smoothing 721 edges, 220 flipped, co-directional clearance (970 pairs < 5 mm), duplicate vertices 1349, unwrapped UV review 4446; `MAF dimensions vs specification` not_run | In-scope MAF defects exist, but the stage stays non-pass: `maf_sizes` has no package CLI path (only `twinqa.maf_checks`, #1716) and GroundEl is one merged mesh, so per-MAF sizes are not measurable (R232). |
| V006 | not_run | `UV atlas padding` | **tool scope**: `npm_atlas.json` describes ONE atlas image whose cells hold every textured face (`twinqa.npm_uv`), while the site FBX embeds 13 images (10 tiled 54 m Ground maps, GroundEl 512 atlas, Flora d/o). No honest atlas file exists; and 7/13 Ground PNG > 3 MiB would fail once the byte rule is wired (R205). |

Not measured: sheet pixels and vertex moves (no candidate was applied), known-bad controls (no fix proposed),
V012/V014/V015/V017 (outside V001–V010), MSK-77/Baltic binding.

## Вопросы Артёму (что сдвинет число)

1. V001: ОКС школы для этого NPM-архива — сдаёт другая задача (и тогда пакет собирается вместе с её FBX), или
   площадка идёт одна с зафиксированным fail «FBX count» (как D235)? Без ответа V001 и V003 (площадь/вырез) — `blocked: no source`.
2. V003: ваше решение 2026-11-26 «под зданием без выреза, крышка = мощение» против проверки «Ground не покрывает
   пятно ОКС» (рег. стр. 28–29). Оставить крышку (тогда стадия V003 не пройдёт никогда) или делать вырез?
3. V006: правило «8 px padding атласа» (рег. стр. 9 §5.4) — применять ли к тайловым картам Ground NPM? Сейчас
   у площадочного FBX нет и не может быть одного `npm_atlas.json`, проверка всегда `not_run`.

## Next targets

1. After answer 3: V006 for site Ground FBX — per-image padding for atlas images (GroundEl 512, Flora) and a declared
   tiled-material exemption list, measured on Moskovsky + KPP1/Star NPM Grounds (stricter, never skip).
2. V004: per-MAF split of GroundEl by placement points + a package `--maf-sizes` path (#1716) so the stage can reach
   `pass` at all; then GroundEl topology/flip fixes are worth a candidate round.
3. V003 skirt 0.018 m with markings kept outside `SM_Ground` perimeter — only after decision 2.

## Replay

```bash
cp "G:/Мой диск/AGR-evidence/1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip" NEW_IN/
uv run --offline --locked python docs/research/autoresearch-delivery-package-r235/run.py NEW_IN/0000_MoskovskySosh1200.zip NEW_OUT
```

Evidence: `G:/Мой диск/AGR-evidence/235-moskovsky-to-passed/` (`base1-3.json`, `receipt.json`, `runs.log`, `head.txt`),
`SHA256SUMS.txt` SHA-256 `d93f04d2831bb8d50ae392a3345517b9db7a488cd0b4af11fea816f93a341810`; `receipt.json`
SHA-256 `c7fa4f0bb519427afe5d37f468b3d83101dfeead82978a9459a3d6cf59f82dac` (summarised with `--reuse`; walls in
`runs.log` for runs 2–3, run 1 timed by `time`). Drive-limited replay (input ZIP on Drive).
