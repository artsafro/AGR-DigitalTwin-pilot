# R232 — Ground height as an independent placement screen (OBSERVE)

## Краткий итог

**Гипотеза H232 опровергнута. Не добавлять проверку по нижним вершинам ОКС в общий шаг подготовки пакета.** В трёх свежих повторах она пометила оба здания из сданного заказчиком NPM КПП‑1: 95-й перцентиль отклонения от Ground — 6,46 и 2,04 м. Подъём этих точек на 1 м не усилил сигнал, а уменьшил отклонение. В пакете с известным смешением систем координат ни одна из 1 895 точек не попала на Ground в плане — высоту в этом пакете измерить нельзя. Официальный валидатор на обоих пакетах стабильно насчитал **2 упавших этапа из V001–V007** (V003, V004); улучшения нет. Пакеты и валидатор не изменялись.

## Frozen protocol (before implementation and measurement)

Baseline `2d80602f24717a82f721365195c12ba6a6018677`; readiness `2026-12-01_0854`, delivery gate. Continue R231 next (2), not its disputed cut-out rule. #2171 (triangulation), #2172 (intersection split), #2173 (Sokolniki placement) and #2170/#2177 (validator defects) are owned elsewhere. Sokolniki is held out (#2001 OPEN); no accepted assets opened for that job.

**H232:** a report-only relative-height screen distinguishes the accepted KPP1 submission from the natural mixed-frame diagnostic and a 1 m vertical displacement, without requiring a hole, changing packages or supplying invented geodata. If it fires on either accepted building, or misses the vertical or natural mismatch, refute this candidate. Passing calibration does not prove repair; keep/recommend a shared repair only on a subsequent demonstrated reduction of at least one official failed V001–V007 stage (median of three) with no collateral stage deterioration, signed-sheet pixel change ≤0.5%, and recorded max vertex movement. Zero improvement here cannot justify that recommendation.

- **C**: R231 accepted customer NPM KPP1, #1371. Replay the three exact FBX members in a stored, canonical-basename ZIP, not a claim about the original container. **N**: R231 natural known-bad #1371 v007 ZIP, absolute OKS with customer local Ground. Both bound by full member/source hashes from R231; no visual approval is inferred from a validator status.
- Use the existing `twinqa.scene.readback` on fresh FBX copies. For each numbered OKS member use distinct world XYZ points (non-UCX) in its bottom 0.30 m inclusive, following R231's band. Use the non-UCX Ground member as context; require triangles, ignore zero projected area triangles, and interpolate the **highest** triangle at each point's XY (explicit diagnostic assumption, not a terrain-layer policy). Report sampled/matched counts and signed residuals (OKS minus Ground), and p95 absolute residual using nearest rank. Per piece: alarm if coverage <95% or p95 >0.50 m. This is a research parameter, not a new applicable regulation or a change to V017.
- **C**: both pieces must be measured and clear. **N**: at least one piece must alarm (including zero XY overlap, reported as no height measurement). **Z1**: actual sample lift +1 m on C before projection, identical XY/coverage and signed residuals +1 m within 1e-6 m at hits; must alarm on at least one piece. **T05**: +0.5 m world X, and **K2**: uniform ×1.02 about world origin; both expected to change the probes, report ability to detect but not decision criteria (flat surfaces and scaling at a common datum can defeat the screen). These three are injected query/coordinate controls, not FBX variants or official verdicts. Report changed XYZ counts and max Euclidean displacement per piece/state; no-op states are not exercised. Untouched FBX bytes give max stored vertex move 0 m across diagnostic arms. Signed acceptance sheet not supplied; visual measure not run.
- **Official KPI**: count stages with `status=fail` for V001–V007 from separate fresh `agr validate ZIP --scene --profile npm --json` reports, median of 3 per C/N, with full stage vectors and round spread. The diagnostic never enters the official validator, so O and P share the exact official operand and report; the separate diagnostic is not a V001/V002 verdict. No official run for query injections. Moskovsky and Staropetrovsky lack co-assembled accepted Ground+OKS fixtures in the preceding corpus (do not pair disjoint roles); VPM and additional transfers not measured.
- Budget: confirm this one candidate only, no tuning/replacement. Do one fresh C/N diagnostic pair as round 0 for cost, then three fresh alternating C/N diagnostic rounds (each contains all C query arms). Cap diagnostic series at 900 seconds; cap official C/N series at 2400 seconds, budget from the first complete C/N pair: if three pairs at its measured cost would exceed the cap, stop inconclusive for the official KPI. If repeat series cannot finish, keep raw measurements, never turn partial data into a median. No Max, SINTEZ, xView, validator weakening, edits to deliveries, or scope overlap.

Replay (same Python/Blender environment, new worktree-local output):

```sh
uv run --offline --locked python docs/research/autoresearch-delivery-package-r232/run.py prepare tmp/r232
uv run --offline --locked python docs/research/autoresearch-delivery-package-r232/run.py diagnose tmp/r232
uv run --offline --locked python docs/research/autoresearch-delivery-package-r232/run.py official tmp/r232
```

Preparation and every round check the fixture manifest against the frozen source hashes; diagnostic and official use the same copies. Replays require the Drive source files and pinned checkout (limited off workstation).

## Observations and checks

Diagnostic implementation and rounds: `fbd04664320ae079b8bf898c2cabcc7ecfbf456c`. Round 0 cost 138.3 s; rounds 1–3 cost 111.2, 118.8, 129.8 s per pair; total 500.0 s, complete. All per-sample diagnostic records identical in 4/4 fresh pairs, not a re-score of a stored dump. World metres, Blender 5.1.2.

| Query | Accepted `_01` (4/4 hit) p95 abs m | Accepted `_02` (176/176 hit) p95 abs m | Changed sample count `_01` / `_02` | Max sample displacement `_01` / `_02`, m |
|---|---:|---:|---:|---:|
| Clean | 6.463288 | 2.039762 | 0 / 0 (no injection) | 0 / 0 |
| Z1 | 5.463288 | 1.039762 | 4 / 176 | 1 / 1 |
| T05 | 6.463288 | 2.039765 | 4 / 176 | 0.5 / 0.5 |
| K2 | 6.592554 | 2.080558 | 4 / 176 | 0.700091 / 3.068863 |

C clean signed ranges were −6.463…−6.463 m and −4.833…−1.748 m; all base probes were **below** the sampled surface. Z1 preserved all matches and added 1 m to every signed residual. None of the injections is credited with new detection: the alarm was already on for both accepted pieces. N reports no XY support (0/1895), no signed residual or p95, and no injection. A distinct natural failure is not a co-registered grade label; lowest exported vertices do not establish design grade. Acceptance provenance is [#1371 customer-source intake](../../jobs/KPP1/delivered-1371/REPORT.md), not approval of reusing that local Ground with our absolute R1 OKS.

Official input hashes: C `8e5c850b4802f7a0d13609f730fbe9afeb7d95603340b59db3d9eac83ce5cc16`, N `3f4bfedde844a27fce7d9d298ad89a67ac304080666b7608bf708ac36a83b6d6`. No adjacent delivery receipt, packer fallback, or build manifest in the isolated replay directory; full reports retain the missing evidence. Initial measurement preserved in `official-wrapper-refusal/`: valid C report, wrapper wrongly demanded V007 for NPM. The parser regression checks a six-stage NPM report and rejects a genuinely missing applicable stage. Only the wrapper changed; diagnostic code and official validator did not. Official series reran at `abf56f0800b2ad85a1f11cede123c35ff85a23a4` with a new output directory. First pair 323.1 s, remaining pairs 308.9 and 313.8 s; 946.6 s total, complete.

| Official replay | V001 | V002 | V003 | V004 | V005 | V006 | V007 | Failed stage series / median |
|---|---|---|---|---|---|---|---|---|
| C (O/P same input) | not_run | pass | fail | fail | pass | not_run | N/A | 2, 2, 2 / 2 |
| N (O/P same input) | not_run | pass | fail | fail | pass | not_run | N/A | 2, 2, 2 / 2 |

Count spread and paired O→P deltas are both zero. V001 archive size passes, but build-manifest coverage is `not_run` in both; this is not a placement pass. The known-bad mixed frame was not detected by that official verdict. Query injections, visual sheet pixels, and other projects/profiles were **not measured** at the official package level. Max stored vertex move is 0 m (byte-identical package members before/after); query movements are separate. No retained production change, no PR; OBSERVE receipt ready for independent review after affected checks.

Evidence: `G:/Мой диск/AGR-evidence/232-ground-height-reference/`, `SHA256SUMS.txt` (70 entries) `c2bdd9c443a3a0a7dc616b228b7e8ff10b5f8c2ce13fd4cb148dab32baebaa9c`; `result.json` `6da79839af08e8e4751f5f423b82c16ae47767dfaaf31a7c5e023f8f03cfd49c`.

Next: use the approved survey frame and source-bound insertion/zero mark as an independent reference (KPP1 `site-1255/placement-export.json` is a lead, not authority for the different customer edition); explicitly test same-XY vertical offsets. Separately, pursue R229's drawing-to-real-size control. Reserve Sokolniki for after #2001; coordinate with #2173 rather than duplicate it.
