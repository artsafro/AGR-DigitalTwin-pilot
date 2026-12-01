# R220 — VPM archive basename replay (OBSERVE)

## Frozen contract (before scoring)

Readiness `2026-12-01_0052`, blocker 3. Continue R219's `call` + `summarise` harness at `1709464bb938dc51fa17a3533fae1347c149814a`; production validator/standards/lock are pinned to `088660c913fbf5d24bbaf6d3cec950a81a90c739`. No production change, edits to delivered assets, weakened checks/tolerances, fabricated GeoJSON, Max/SINTEZ/xView or Sokolniki (#2001 open). #2162 and #2165 own the Flora and Ground checker defects. V004 topology and marking geometry remain deferred pending decisions.

H220: a byte-identical copy of AC06 VPM under `SM_Prg_1.zip` will remove at least one failed official V001–V007 stage, without losing check coverage. Score = count of stages whose literal status is `fail`, median of three fresh `uv run --offline --locked agr validate COPY --scene --profile vpm --json` invocations per arm. Report `review`/`not_run` separately; V006 is not applicable to VPM. A remaining V001 failure for absent GeoJSON is expected, not waived. A correct stem may expose checks; do not suppress those failures. Candidate is an explicit manifest-bound basename, not unrestricted `-VPM` stripping. No archive is rebuilt.

| Arm | Frozen variant | Expected |
|---|---|---|
| AC06 baseline | Original `SM_Prg_1-VPM.zip` | `main FBX`, `FBX set`, `texture address` fail |
| AC06 candidate | Same bytes named `SM_Prg_1.zip` | All three findings cease to fail; failed-stage delta ≤ −1 each pair; V002–V005 no new fail/review or coverage loss |
| AC07 clean sibling (historical FINAL delivery, not an official all-pass package) | `SM_Prg_2.zip` | No failures for those three finding names |
| AC07 injected | Same bytes named `SM_Prg_2-VPM.zip` | All three finding names fail; failed-stage delta ≥ +1 each pair |
| AC07 restored | Fresh copy of the injected bytes under `SM_Prg_2.zip` | Full ordered stage/findings identical to clean in each round |

Inputs, relative to `G:/Мой диск/AGR-evidence/tec26-oks/FINAL-2026-10-22`:
- `AC06_PRG1/VPM/SM_Prg_1-VPM.zip`: `d562abe0d9f59e35f04913fc806af82e1332b3e1cffd84a1cd2833a6db3b7871`.
- `AC07_PRG2/VPM/SM_Prg_2.zip`: `f580890261004a0a3955d3b8ceea146ed2bfd7e823ff6a74e1dcae047393f986`.

Variant parity: whole ZIP SHA-256 before/after per arm/round (implies all member bytes incl. FBX unchanged; max stored-vertex movement 0 m), fresh directory per invocation with just the ZIP; no/absent `<stem>.build.json`, `<zip>.delivery.json`, `package_report.json`; no explicit master or other optional operands. Original Drive files never opened for writes. Record changed archive basenames and affected findings separately; unchanged basename has no active perturbation. Approved acceptance-sheet diff is not measured by ZIP identity; no signed sheet or independently human-rejected counterpart identified in this pair. Passing findings on a historical FINAL are not a full delivery pass. Even if the narrow stage hypothesis confirms, no automatic fix should be kept unless the look gate (≤0.5% on the signed sheet) and genuine accepted/rejected calibration are measured.

Budget: one candidate, four additional arms used only for baseline/calibration/confirmation; 15 official invocations total. Measure AC06 baseline/candidate first; extrapolate 15 calls from their two-call elapsed time and stop inconclusive if that projection exceeds 480 s or remaining card time. Hard series cap 480 s, no shortened median, no threshold tuning. Report all raw outputs and wall time distinct from the hypothesis verdict. Replay (host/Drive/Blender limited): `uv run --offline --locked python docs/research/autoresearch-delivery-package-r220/run.py tmp/r220-replay` at the published research head; driver verifies pinned production-file parity and R219 blob before launching.

## Result — narrow H220 confirmed; delivery/adoption inconclusive

15 fresh Blender 5.1.2 readbacks; series `complete`, 59.705 s wall time against the first-pair projection of 67.648 s. Every official invocation exited 1 (real remaining failures). VPM only. V006 is outside this profile; `not_run` is not a pass.

| Fixture / arm | Failed V001–V007 by round | Median | Changed basenames vs original per round | Name-dependent failure findings per round |
|---|---|---:|---|---:|
| AC06 original witness | 3 / 3 / 3 | 3 | 0 / 0 / 0 (baseline) | 41 |
| AC06 canonical copy | 2 / 2 / 2 | 2 | 1 / 1 / 1 | 0 |
| AC07 canonical clean control | 3 / 3 / 3 | 3 | 0 / 0 / 0 (injection not exercised on clean arm) | 0 |
| AC07 injected suffix | 4 / 4 / 4 | 4 | 1 / 1 / 1 | 38 |
| AC07 restored from injection | 3 / 3 / 3 | 3 | 0 / 0 / 0 vs original; **1 / 1 / 1** vs injected | 0 |

AC06 paired candidate-minus-baseline deltas `[-1, -1, -1]`; AC07 injection-minus-clean `[+1, +1, +1]`, restored-minus-clean `[0, 0, 0]`. Zero within-arm spread; full stage/finding parity within all five arms across rounds, and AC07 restored equals clean 3/3. AC06 V007 alone lowers the scoped score (`fail`→`pass`, 39 `texture address` findings removed). V001 loses `main FBX` and `FBX set` but stays `fail`: there is no GeoJSON. V002 gains a passing FBX header finding; its prior units/scale findings remain unchanged. V003 `not_run` (master missing), V004 `fail` (topology), and V005 `pass` have exact finding parity. Outside the score, V008/V009 gain coverage (`not_run`→`pass`); V012 goes `fail`→`review`, not `pass`; V010 still fails.

Both original ZIP hashes and every copied ZIP hash matched before/after; no sidecar was discovered on any copy. Thus no FBX, material, PNG, or stored vertex bytes changed and max stored vertex move is **0 m**. Pixel diff on the signed acceptance sheet, an independently human-rejected comparison, an official all-pass accepted control, NPM, placement and transfer to #2001 were **not measured**. AC07 is an active naming control from a historical delivery, not a substitute for those gates.

Recommendation: add a **report-only archive-name preflight** before proposing any apply mode. Reuse `package_core` VPM naming grammar; compare the expected stem from the approved package plan against the unique main FBX, any light/GeoJSON members and every texture address. Report the mismatched basename and missing required operands separately, and refuse ambiguity, existing destination or untrusted lineage. Do not infer approval from the filename, strip a suffix blindly, invent GeoJSON or change a released file. If a later card receives approval for an explicit versioned copy, require ZIP SHA-256 equality, rebind hash/name-dependent receipts, then re-run the full applicable validator. No product change retained here.

### Replay and evidence

- Measured checkout: `be502711ec2a439faf3cd45ae36075ee577c928a`. Driver SHA-256 `ab4554922da03ab5b3876dc131f07dd22b9558f923dee1f8114e4850e27c0780`. If the parent harness object is absent, `git fetch origin research/autoresearch-standing-219` before replay. The validator uses locked deps and the machine's installed Blender 5.1.2. The native and Drive prerequisites restrict replay to a host with these dependencies; no synthetic replay substitutes for the original inputs.
- Historical publication listing `FINAL-2026-10-22/manifest.json` SHA-256 `b5053ac6e96f19c4b78bb2d8f7107c0fd024614e498ff945c710bf942d8ecfff` identifies AC06 build-v014 and AC07 build-v006; the run consumes the two pinned archive files, not this listing. It is not an acceptance signature.
- `G:/Мой диск/AGR-evidence/220-tec26-vpm-basename/receipt.json` SHA-256 `3ab5531eabff5163e0ce16e41363afd8499ec747874c56dd3e52873e1ef63b8e`. `SHA256SUMS.txt` SHA-256 `afdcf0cbb1de63dd9a663557499c56fa66d205f4048f56b139f0bdfd31560c1b` (31 files independently read back). Inputs/candidates are reproducible from the original byte pins and the literal names in the frozen contract; stdout/stderr and the reduced receipt are sealed on Drive.
