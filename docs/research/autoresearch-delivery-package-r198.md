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

## Result — no PR, no production change

**Кратко.** На реальном AC08 VPM триангуляция одного UCX убрала один из двух
провалов в каждой из трёх проверок. Но V003 не зачтён: без рабочего FBX
проверка квадов осталась `not_run`. Изменились только 6 четырёхугольников UCX
(стало 12 треугольников); смещение вершин 0 м. V004 и проверенные поля V010
не изменились; V001 всё ещё падает из-за отсутствующего GeoJSON. Лист приёмки
не сравнивался. Автоматическое исправление пакетов пока не рекомендовано.

Strict-stage H198 **refuted** in archive-only context; reduction and named
triangulation correction **confirmed**. Shared-step adoption **inconclusive**.
Fresh Blender 5.1.2 readbacks, validator stamp
`e69e3a87ce7e2b8174b89214764402db2c28965b`; unchanged checker and lock from
`ada59f665a60e84bedbd58a1efbafdd083c14894`. Standards SHA-256:
`533991c8de3a319f46f7da08d1d23ccf79dd9e910fa4a376513d46a474d44058`.

| Arm | V001 | V002 | V003 | V004 | V005 | V006 | V007 | Median failed |
|---|---|---|---|---|---|---|---|---:|
| Pilot VPM | fail | pass | fail | review | pass | n/a | review | 2 |
| #1016 VPM | fail | pass | not_run | review | pass | n/a | review | 1 |
| Pilot NPM, untouched | fail | pass | not_run | review | pass | not_run | n/a | 1 |

Pair times 7.280767 / 7.817401 / 7.138388 s (median 7.280767 s, spread
0.679013 s). The failed-stage delta was −1 in every pair (spread 0). The named
UCX was the only changed object and `SM_Nku_1.fbx` the only changed ZIP member;
all other members stayed byte-identical. `SM_Nku_1_Main` (213 vertices, 386
faces) had zero changed geometry, transforms, UV or material assignments under
the raw comparator. Both objects had 0/213 and 0/8 vertices moved (indexed,
exact max 0 m; official units finding passed at 1 file unit = 1 m). NPM:
0 changed archives/members, operation `not_exercised`. All source/copy hashes
matched postflight. Both VPM variants have 7 passing measured V010 findings;
`UCX coverage and offsets` stays `not_run`. No whole-package compliance claim.

Not measured: acceptance-sheet pixel delta, architectural UCX coverage, an
operator-rejected package vs a passing accepted control exercised by the same
operation, native injected V001/V002/V004–V007 or Ground/MSK-77 placement. No
transfer to Moskovsky, Staropetrovskiy or Sokolniki. #196 seeded archive
composition and #197 seeded inter-piece topology are previous findings, not
new controls. Untouched V004 checker evidence in this run is collateral parity,
not proof that V004 is calibrated or solved.

**Recommendation.** A future core + `agr` step should start with report-only
classification: propose UCX triangulation only for named non-triangular hulls,
show missing master/placement separately, and refuse broad render-mesh repair.
For any future versioned publication, require exact protected-object and
member parity, an unchanged hull vertex set, closed/convex and independent
coverage readback, matching work masters, and same-camera acceptance-sheet
pixels. Then rerun official validation and report unmeasured states, not a pass.
Do not address V004 inter-piece conflict #44 or MSK-77 by changing tolerances.

Receipts (raw LF SHA-256, Drive read access required for replay):

- `autoresearch-delivery-package/receipt_r198.json`: `61440e5822f690c41aefb5dea73217645fa177e7286f821c4f10ff8f6265876b`.
- `autoresearch-delivery-package/receipt_r198_strict_stop.json`: `7669ecb67bd4cae7112be51f283ab7c136e51d1146b5cc54150c817053419ade`.

Affected tests: `uv run --offline --locked pytest -q -o addopts='' --basetemp=C:/x/ar198-tests-final docs/research/autoresearch-delivery-package/test_r198.py tests/qa/test_archive_diff.py tests/qa/test_scene.py tests/qa/test_validator.py tests/test_tec26_ac08_ucx_tri.py -m 'not blender and not max'` — 778 passed, 18 DCC deselected. RED: 1 collection error before research driver existed. Repository guards: `PYTEST_ADDOPTS='--basetemp=C:/x/ar198-guards' bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — GREEN, 582 passed.

Full suite: deferred to merge batch (rule 68)
