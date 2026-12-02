# R249 — Moskovsky v001: V006 `embedded texture size` on copies (OBSERVE)

**Кратко.** (заполняется после замера, см. Results)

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

## Results

(pending)
