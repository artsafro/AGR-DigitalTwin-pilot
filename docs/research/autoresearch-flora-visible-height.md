# Autoresearch: Flora visible height vs placement band (standing #257, round R257b)

Status: OBSERVE. Contract frozen before measuring. No change to `src/`, to delivered packages or to any check.

## Why this target

Readiness `2026-12-10_0204`, area 8 (Flora, score 65): Vatutino v009 records 2,806/3,170 failed Flora height
checks. Unowned: #2323 is a parked diagnostic, #2352/#2360 are merged; no open card measures placement heights.
Moskovsky v001 (the previous #257 focus) is paused by Artem 2026-12-08 (no GroundEl/OKS source, D447).

Observed mismatch (read from code, to be measured):

- Placement sizes the FULL model height into the band: `dt_ai.placement.scene.flora_base_scale` targets
  `[0.8 lo, 1.2 hi]` ([D099], model-flora step 4) and `engine.place` narrows the ±10 % jitter ([D100]) with
  `hr = model_height / schedule_height`, also full height.
- The same instance is sunk `SINK_M = 0.10 m` below the Ground ([D095], [D100], FLO-17).
- The check measures the height ABOVE the Ground: `twinqa.flora.plant_size` = bbox height − 0.10 m.

So a model scaled to the band floor lands 0.10 m below it once sunk (Cornus band 1.25–2.0 → floor 1.0 m,
measured 0.902–1.000 m).

## Metric (one number)

`M` = number of placed Flora instances whose above-ground height `h = H_baked * s - 0.10` lies outside
`[0.8 lo - 1e-6, 1.2 hi + 1e-6]` (the band the placement code itself promises, FLO-17 "scale ±10 % inside the
±20 % tolerance"). Lower is better. Fixture: Vatutino NPM placement `C:/x/t_5e2eb833/place-v004/npm`
(3,170 Flora of 3,299 instances, 11 species), measured check `C:/x/t_5e2eb833/checks-v002/result.json`.

Secondary, reported only (not the target): count outside the schedule band `[lo, hi]`; count failing the twinqa
±20 % of the band midpoint (the Vatutino driver's choice). Which of band-floor / band / midpoint is the delivery
rule is a user decision, not settled here.

## Command

```
PYTHONUTF8=1 uv run --offline python docs/research/autoresearch-flora-visible-height/run.py --out <NEW_DIR>
```

Deterministic arithmetic on frozen JSON; run 3 times, median of 3, spread must be 0.

## Parity (must hold before any candidate is scored)

Baseline prediction `h = H_baked(facts.json bbox z) * instance.scale(engine_report.json) - 0.10` must reproduce
`checks-v002/result.json` `flora_table` per species: `n`, `in_band` exact, `h_min`/`h_max` within 0.0015 m
(table rounds to 3 decimals). Any mismatch = harness invalid, stop.

## Controls

- Positive trigger witness: Cornus_sericea_NPM (expected all 325 below `0.8 lo` at baseline).
- Accepted control where the rule should NOT fire: Malus_niedzwetzkyana_NPM / Prunus_padus_NPM (in band at
  baseline, must stay in band, candidate heights reported).
- Injected perturbations on a copy in memory: one instance with scale lowered so `h = 0.8 lo - 0.01` must be
  counted (+1); one with `h = 1.2 hi + 0.01` must be counted (+1); one at exactly `0.8 lo` must not be counted.

## Candidate C1 (sink-aware sizing, harness-only)

Apply the band to the visible height `H*s - sink`:
base scale `b' = (0.8 lo (1 + 1e-4) + sink) / H_raw` when `H_raw - sink < 0.8 lo`,
`(1.2 hi (1 - 1e-4) + sink) / H_raw` when above `1.2 hi`, else 1; schedule height = clamp(visible, lo, hi);
jitter range `[max(0.9, (0.8 sched + sink)/H'), min(1.1, (1.2 sched + sink)/H')]` (crown term unchanged; crown is
not sunk). Each instance keeps its seeded uniform `u = (s - s_lo)/(s_hi - s_lo)`.

Keep threshold: `M` drops by ≥ 90 % with crown max deviation vs the catalogue crown × base scale ≤ 20 % for
every species, no species with `n` changed, triangle count unchanged (scale only). Report max height change per
species (look change: shrubs grow by up to ~0.1 m; this is a visible change, so the result is a recommendation
for Artem/the placement owner, never applied to the delivery).

## Stop rule

One candidate, one round (≤ 2 h card time). If parity fails or C1 misses the threshold: `inconclusive`/`refuted`
with the exact numbers; no second variant in this card.

## Forbidden

Editing `src/`, `twinqa`, delivered packages, `C:/x/t_5e2eb833` inputs; changing `SINK_M`, `BAND_TOL`,
`SCALE_JITTER` or the check's tolerance; deselecting tests; Blender/3ds Max runs (not needed).
