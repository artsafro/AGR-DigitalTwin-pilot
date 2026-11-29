# Round 198 — AC08 UCX triangulation confirmation (OBSERVE)

## Frozen contract (before measurement)

H198: the already produced #1016 UCX-only re-export of the AC08 pilot VPM
reduces the number of official failed stages V001–V007 by exactly one without
regressing V004 or the measured V010 collision checks. This is confirmation of
one retained diagnostic variant, not a new candidate or a release trial.
Readiness 2026-11-29_0842 blocker 3; continue #196/#197, not view-to-face. #1016
already owns the historical AC08 change; no production change here. Ground
placement and inter-piece V004 repair are out of scope. #2001 OPEN: Sokolniki
blind. Staropetrovskiy remains unbound; Moskovsky has no OKS positive control.

Inputs relative to `G:/Мой диск/AGR-evidence`, SHA-256 required before and after:

| Path | SHA-256 | Role |
|---|---|---|
| `559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip` | `2fe983791566477e297aeefa09f04a1b7d176312c3fce1a8c9f1cf26138013bb` | Real delivered pilot, known-bad V003 trigger (six UCX quads, not a user rejection of the whole package) |
| `1016-ac08-ucx/package-vpm/SM_Nku_1.zip` | `f550a44f2da8a7a6d6bf3f3929e88d986b483ecb1db12dfedc483183ecf6a717` | Exact #1016 versioned diagnostic re-export, expected 12 UCX triangles |
| `559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip` | `8f0cb8b7e922850eab15198d0bd40cf2ca1e2bfed12e9c4912173b4aef565ab3` | Published companion, unchanged non-failing V003 control; not exercised by UCX transform |

Replay from repository revision `ada59f665a60e84bedbd58a1efbafdd083c14894`
(unchanged checker, standards and lock, with this read-only replay driver):
`uv run --offline --locked python docs/research/autoresearch-delivery-package/r198.py tmp/ar198-fresh`.
Reuses `agr validate <copy>.zip --scene --profile {npm,vpm} --json` and
`tools/qa/archive_diff.py <old.zip> <new.zip> --expect-changed UCX_SM_Nku_1_Main_001:geometry`.
Archive names and member inventory unchanged; no sidecars, no Max, no
SINTEZ/xView, no tolerance/code changes, no accepted-source writes. Scope is
output FBX readback; do not run a production export or alter collision hulls.

Budget: one confirmation series of 3 independent fresh-process pairs plus the
same NPM control each round; zero new candidate or injected variants; 75 s per
round, 240 s total. Stop on source mismatch, timeout, missing named check, drift
or bound failure. Count `fail` only from applicable stage IDs V001–V007; show
full stage states, pair spread, and median for each arm. Expect VPM 2→1 (only
V003 fail→pass; V001 stays fail); NPM V003 stays pass. Require identical V004
and measured V010 findings (status and details). With existing raw archive
comparator require no changes outside the precise UCX topology and zero indexed
position delta; if not met, report the exact protected drift. Index delta in
meters requires verified scene units; not a registration check. No V001/V004
mutation trials here (rounds #196/#197 are historical), and no fresh seeded
V002/V005/V006/V007 checks. Record untouched NPM as `not_exercised`.

Confirmation of the narrow V003 observation requires all three pairs and the
raw parity gate. Adoption of a shared `agr` package-fix step additionally
requires a same-camera acceptance-sheet comparison (≤0.5% changed pixels),
active accepted input and operator-rejected calibration, and independent UCX
coverage. Those are not established by raw geometry parity or by V010 coverage
of neighbour-pair evaluation. Absent them, full adoption remains inconclusive;
no KEEP and no automatic fix. Replay is limited to Drive readers.

## Original strict gate stop and separate confirmation contract

Attempt 1 stopped after pair 1 (6.968834 s): stage V003 was `fail → not_run`,
not `fail → pass`. `triangulated` is `fail → pass`; the missing `--master`
leaves `master quads` `not_run` in both arms. The NPM stage likewise is
`not_run` despite its passing triangulation finding. Archive diff exit 0.
The original strict-stage hypothesis is refuted for the archive-only context;
this result is not overwritten by the narrower diagnostic below.

Freeze a separate three-pair confirmation of only the reduction in *failed*
stage count (2→1) and finding-level correction. Same inputs, limits, commands,
coverage and parity constraints as above; the only accepted aggregate delta
is `fail → not_run` with the exact `master quads` no-master finding still
present and unchanged, and the rest of V003 unchanged. NPM must remain
`not_run` with passing `triangulated`. Any other drift still stops. Replay with
`uv run --offline --locked python docs/research/autoresearch-delivery-package/r198.py tmp/ar198-confirm --finding-only`.
Do not introduce unbound masters just to claim `pass`.
