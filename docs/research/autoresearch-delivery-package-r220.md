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
