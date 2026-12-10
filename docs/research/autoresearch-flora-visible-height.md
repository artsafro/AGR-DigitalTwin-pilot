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

## Round log

### R257b (2026-12-10, t_21d757b9) — result: C1 KEEP as a recommendation (OBSERVE, nothing applied)

**Кратко (RU).** Размещение вписывает в полосу D099 полную высоту куста, а затем заглубляет его на 0,10 м; проверка
меряет высоту над Ground. Поэтому 1 004 из 3 170 экземпляров Flora Ватутино (Cornus 325, Physocarpus 191,
Sorbaria 470, Pinus 18) оказываются ниже нижней границы `0,8·lo`, которую обещает сам код размещения.
Кандидат C1 (полоса считается по надземной высоте `H·s − 0,10`) даёт 0 из 3 170 при тех же семенах.
Побочный эффект: кусты становятся выше до 0,11 м, а у Stephanandra в диапазон спецификации попадает 341
экземпляр вместо 726 (полоса D099 при этом соблюдена). Поставку не менял; решение за Артёмом.

| | baseline | C1 |
|---|---|---|
| `M` = outside `[0.8 lo, 1.2 hi]`, above-ground (3 runs) | 1004, 1004, 1004 (median 1004, spread 0) | 0, 0, 0 (median 0, spread 0) |
| outside schedule band `[lo, hi]` (secondary) | 2306 | 2691 |
| fail ±20 % of band midpoint (secondary, the 2,806 in readiness) | 2806 | 2807 |

- Parity: the baseline prediction reproduces all 11 `checks-v002` `flora_table` rows (`n`, `in_band` exact,
  `h_min`/`h_max` ≤ 0.0015 m); 0 mismatches. So the measured 0.10 m shortfall is the sink, not export or rotation.
- Controls: Malus at `0.8 lo − 0.01` and `1.2 hi + 0.01` flagged; at `0.8 lo` and `1.2 hi` not flagged (4/4).
  Positive witness Cornus 325/325 out → 0. Accepted controls Malus 21 and Prunus 11 unchanged (in band, Δh 0).
- Per species changes (C1): base scale Cornus 1.0284→1.1312, Physocarpus 1.0106→1.1117, Sorbaria 1.0→1.0237,
  Stephanandra 0.9947→1.0; max height change Cornus/Physocarpus 0.110 m, Sorbaria 0.100, Tilia 0.098,
  Stephanandra 0.076, Pinus 0.024, Crataegus 0.015, others 0. Crown vs reference ≤ 10 % (jitter only).
  Instance count unchanged; triangles unchanged (uniform scale only). Visible look changes: shrubs grow up to 0.11 m.
- Keep threshold (frozen): `M` −100 % ≥ 90 %, crown ≤ 20 %, `n` unchanged → met. Collateral (not in the threshold,
  reported): Stephanandra in schedule band 726 → 341, because C1's jitter is no longer clipped by the full-height
  ceiling; band midpoint failures unchanged (+1).
- Hypothesis "the placement band ignores the 0.10 m sink" — **confirmed**. Review readiness is separate (below).

Recommendation for a shared step (not implemented here; needs Artem's OK since the look changes): in
`dt_ai.placement.scene.flora_base_scale` / `flora_entry` and `engine.place` (scale-range narrowing) size the
above-ground height `H·s − SINK_M`, matching `twinqa.flora.plant_size`; regression test = Cornus-like model
(H 1.0 m, band 1.25–2.0) placed and measured with `plant_size` must be ≥ `0.8 lo`.

Open questions for Artem (not blocking this OBSERVE round):
1. Which height target applies for a schedule range: the D099 band `[0.8 lo, 1.2 hi]` (what placement does),
   the schedule range `[lo, hi]`, or ±20 % of the midpoint (what the Vatutino driver checked; 2,806 fail by design
   for wide bands)? Recommendation: `[lo, hi]` as target, `[0.8 lo, 1.2 hi]` as tolerance.
2. Accept shrubs up to 0.11 m taller in the next placement (sink-aware sizing)? Recommendation: yes.

Replay (default inputs = Drive copy `G:/Мой диск/AGR-evidence/257-flora-visible-height/inputs`, 4 files,
`SHA256SUMS.txt` beside them): `PYTHONUTF8=1 uv run --offline python docs/research/autoresearch-flora-visible-height/run.py --out NEW_DIR`.
The measured run read the workstation originals (`C:/x/t_5e2eb833/place-v004/...`, `checks-v002/result.json`);
the Drive replay gave a byte-identical `run.json` and identical metrics.
Inputs SHA-256: engine_report `46f0eca4…f160e`, facts `7f7bc6a5…dd7df7d`, results `40e29151…85b5d`,
checks `dc81929e…7154e`. Outputs: `autoresearch-flora-visible-height/r257b/{metric,run}.json`.
