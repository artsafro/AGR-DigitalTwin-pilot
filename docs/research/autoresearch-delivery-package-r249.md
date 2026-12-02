# R249 — Moskovsky v001: V006 `embedded texture size` on copies (OBSERVE)

**Кратко.** Ответы Артёма записаны как D447–D451. Свежая база Московского v001 на текущем main —
**5/5/5** непройденных стадий. Было 4: валидатор стал строже, добавились V005 (у GroundElGlass нет UV) и правило размера PNG в V006.
Пакет не менялся. В этом раунде разобрана V006 `embedded texture size`: семь тайловых карт Ground весят больше 3 MiB.
Пять из них (d_4–d_7, d_9, не больше 256 цветов) пересохранены как PNG с точной палитрой. Пиксели совпадают
полностью, геометрия не тронута, а вид в 5 ракурсах отличается на 0 %. В 3 из 3 прогонов число размерных провалов падает с 7 до 2.
Карты d_3 (36 650 цветов) и d_8 (270 цветов) без потерь в лимит не помещаются. Уже существующее правило
npm_auto уменьшает их до 1024 px, после чего размерных провалов 0. Вид в прокси меняется на 0,04–0,18 %, но это потеря разрешения, и решать здесь Артёму.
Число непройденных стадий осталось **5**: V006 ещё ждёт отступов атласа по списку тайловых карт [D450].
Гипотеза H249 **подтверждена**. Рекомендация: общий шаг пакета «точная палитра для PNG > 3 MiB». Сам пакет не изменён.

## Context and answers

Artem answered the five 0-PARK questions on 2026-12-02 22:40 («принимаю»), logged as [D447]–[D451] in
`docs/decisions.md`: V001 Moskovsky = `blocked: no source` ([D447]); V003 follows reg p.28-29 — hole under the
building footprint, not the 2026-11-26 Paving cap ([D448]; the GND-03 outer skirt rule is unchanged, the 0.018 m
in the answer is the failing perimeter drop R235 measured, see the open item below); V004 `maf_sizes` for fence
positions 35/39 = `not_run: no source` ([D449]); V006 8 px atlas padding does not apply to tiled Ground maps, by an
explicit list ([D450]); TOW02 export-v005 leaves the UCX etalon list and stays a negative ([D451]). The UCX night
topic is closed (median non-pass 1 = TOW02).

## Frozen contract (written before any arm was built)

- **Metric.** Count of official NPM `agr validate COPY.zip --scene --profile npm --json` stages V001–V010 that are
  not `pass` (fail, review, not_run, error all count; V007–V010 are not in the NPM report), median of 3 fresh runs.
  The named no-source exceptions ([D447] V001 OKS FBX, [D449] maf_sizes 35/39) are reported separately; a stage
  is "excepted" only when every other finding in it passes. A new `not_run` is a loss.
- **Baseline on the current head** (`ff55549f`, R235 driver, pinned ZIP `ca5b2128…f14d`): fresh 3/3 = **5/5/5**
  (V001 fail, V003 fail, V004 fail, V005 fail, V006 fail; V002 pass). Since R240 (4) two checks landed on main:
  V005 `UV set count` (GroundElGlass has 0 UV channels) and the V006 packed-PNG byte rule (7 Ground maps over
  3 MiB) — the same package, a stricter validator, not a regression of the package. Excepted count = 5 as well:
  V001 still has `build manifest` not_run besides the excepted FBX count.
- **Next blocking check (this round): V006 `embedded texture size`** (reg p.9 §5.3, `textures.max_file_bytes`
  3 145 728 B [D015]). Of the 13 images 7 tiled Ground maps (`T_…_Ground_d_3…d_9`, 2048², RGB) are over the limit.
  H249: an exact-palette PNG re-encode is pixel-identical and brings every map with <= 256 colours under the
  limit; the remaining maps need the existing shared npm_auto rule (`tools/materials/inbox_maps.py`, largest
  square 2048/1024/512 that fits 3 MiB), which is lossy and must be shown to the user, not adopted silently.
- **Arms** (`autoresearch-delivery-package-r249/run.py`, `arm.py`; archived `assembled.blend` `e8b92195…c816`
  opened read-only, archived `assemble_site_npm.py` FBX export arguments, as in R237): P null round trip; L exact
  palette (lossless maps only); A = L + npm_auto for the rest; K = A with one fixed map replaced by a 2048² noise
  PNG over the limit (known-bad control: must fail exactly one size finding). 3 rounds × 4 arms interleaved.
- **Keep rule.** Recommend L as a shared package step only if: L pixel-identical (decoded RGB equal) on every
  swapped map, geometry hashes unchanged (0 m move), V006 size failures drop by the number of swapped maps in 3/3,
  no other stage changes status vs P, K fails exactly 1 size finding, textured look proxy diff P vs L = 0 %.
  A is reported with its look diff (5 textured workbench views, % pixels with max channel diff > 8/255; card bound
  0.5 %) but is a **question for Artem** (resolution loss of tiled maps), never a keep by itself.
- **Not measured here:** the signed acceptance sheet (workbench proxy only); V006 `UV atlas padding` with the
  [D450] tiled list (needs a validator change — next round); V005 GroundElGlass UV; V003 hole (no OKS footprint
  source, [D447]).
- **Stop.** One candidate pair (L, A) + one control; no threshold tuning, no replacement candidates. Budget: the
  run must finish within 40 min wall; otherwise `inconclusive` with the replay command.
- **Forbidden.** Editing the delivered package/blend/`_tex`, validators or tolerances; Sokolniki (held out).

## Results — H249 confirmed (lossless part); stage count 5 → 5; no shared change applied

Measured head `e454c1ff` (contract `fde4b8ee` + D447–D451 docs; `src/`, `tools/`, `standards/` = `ff55549f`).
12 official reports, 76.0–108.6 s each; build 6.7–15.9 s per arm. Every report stamped `e454c1ff`.

| Arm | Non-pass (3 runs) | V006 size fails / 13 images | Status vector vs P | Look proxy diff vs P, % (5 views) | Geometry |
|---|---|---|---|---|---|
| P null round trip | 5/5/5 | 7/7/7 | = delivered baseline (44/44 findings; only re-zip archive bytes differ) | — | unchanged |
| L exact palette (5 maps) | 5/5/5 | 2/2/2 | identical | 0/0/0/0/0 | unchanged |
| A = L + npm_auto 1024 (d_3, d_8) | 5/5/5 | 0/0/0 | V006 fail → `not_run` (only `UV atlas padding` left) | 0.044/0.068/0.044/0.048/0.178 | unchanged |
| K = A + 2048² noise in d_4 (known-bad) | 5/5/5 | 1/1/1 | identical to P | 2.12/1.71/2.41/2.32/0.18 | unchanged |

- Candidates (`receipt.json` `candidates`): d_4 5 188 568 → 2 620 466 B (189 colours), d_5/d_6/d_7 ≈5.14 MB →
  2 603 561 B each (130 colours; the three decode to the same pixels and give byte-identical PNGs), d_9 5 465 598 →
  2 694 756 B (143 colours); decoded RGB equal to the source in all five. d_3 (36 650 colours) and d_8 (270) have
  no lossless fit: max-zlib RGB 4.11 / 7.81 MB, 256-colour quantisation of d_8 still 3.27 MB (> 3 145 728 B);
  npm_auto 1024 gives 1 000 804 / 1 594 707 B.
- Paired: size failures −5 (L) and −7 (A) in 3/3, spread 0; stage count delta 0 in 3/3. K bites (exactly one size
  failure, look moves 1.7–2.4 %), so the proxy and the check see the injected defect.
- Keep rule: L meets every condition → **recommend** a shared package step. A is under the 0.5 % proxy bound
  but halves the resolution of two tiled maps (≈38 → 19 px/m on a 54 m tile) → question for Artem, not kept.
- V006 becomes `not_run`, not `pass`, under A. That is not a gain. The remaining finding is `UV atlas padding`:
  `npm_atlas.json not given`. It needs the [D450] tiled-material list in the validator, which is the next round
  or card. Not measured: signed acceptance sheet (workbench textured proxy only), VPM, other packages.

### Recommendation

1. Shared package step (core + `agr package` option, OBSERVE until reviewed): for each NPM PNG over
   `textures.max_file_bytes`, re-encode with an exact palette when it has <= 256 colours and verify that the
   decoded pixels are equal; never quantise silently. Transfer test: KPP1 / Staropetrovsky NPM Grounds.
2. Question for Artem: for d_3/d_8-type maps, choose between npm_auto 1024 (existing rule, measured above) and
   remaking the tiled texture for a 2048 PNG of 3 MiB or less.
3. Next round: the [D450] tiled list plus per-image padding for atlas images (GroundEl 512, Flora) in V006, then V005
   GroundElGlass UV (one planar UV channel; check that the glass look is unchanged).

### Open item for Artem (wording of [D448])

His answer 2 says «hole … + skirt 0.018 m». In R235, 0.018 m is the *measured failing* perimeter drop of v001
(`ground skirt depth` fail). GND-03 requires >= 1 m (reg p.7 §3.4, p.28 §3.7). [D448] records the hole and keeps
GND-03 unchanged. A 0.018 m skirt as a target would weaken V003, so it was not recorded; please confirm.

### Replay

```bash
PYTHONUTF8=1 uv run --offline --locked python docs/research/autoresearch-delivery-package-r249/run.py NEW_OUT
```
Drive and Blender 5.1 are needed. The inputs are pinned by SHA-256 in `run.py`: ZIP `ca5b2128…f14d`, blend `e8b92195…c816`; the `_tex` maps are hashed in the receipt.
Evidence: `G:/Мой диск/AGR-evidence/249-moskovsky-v006-texture-size/`, `SHA256SUMS.txt`
`ebb9dd25801079ef3eaede2d7285cd3bad712f433d3d9eac8121f67893831dbe` (68 files), `arms/receipt.json`
`0be3f7d23e35325486a08b430c20307017c4c46e8e8c82dcb8154527bb1c6225`, `baseline/receipt.json`
`94cb81f0a46073929ccb5a9f8e16c60a62bb395ab175ade912f9ce4ccd47e67d`.

Full suite: deferred to merge batch (rule 68).
Affected tests: `uv run --offline --locked pytest -q tests/test_decisions.py` (24 passed).
