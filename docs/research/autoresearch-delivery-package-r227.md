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
