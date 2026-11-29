# Official package checks — round 196 (OBSERVE)

## Frozen contract (before scoring)

One metric: per archive, number of stage IDs V001–V007 with official aggregate
status `fail`, median of three fresh paired runs. Record all seven states where
applicable; `review`, `not_run` and not applicable are not passes or fails.
Pin validator/standards to `afaac543576dd4eb0ac078a6a7b3e5d6cef069ff`, locked uv;
no validator/tolerance changes, no Max, no SINTEZ/xView, no accepted-output writes.
Sokolniki is excluded pending #2001. Existing #1261 checker-mutation evidence
supplies the prior V004 witness; do not claim it as a fresh measurement here.

First isolate archive V001 composition (missing Ground), not MSK-77 accuracy or
cross-archive placement. Hypothesis: a fail-closed exact-member restoration can
undo an omitted Ground FBX when an independently verified same-package snapshot
is available. Never infer a donor from a similar name, a different project,
a stage status or a coordinate guess. This is a seeded recovery witness, not
an operator-rejected package or a claim to solve all stages.

| Frozen input (below Drive `AGR-evidence`) | SHA-256 | Scope |
|---|---|---|
| `1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip` | `0ee309e7a6c5e51b297a38a1b9be255e4e73e986ca353b2b39a1bb6d7e228bfe` | D382 accepted NPM; drop exactly its Ground FBX for the known-bad stimulus, restore only those bytes; untouched accepted archive is collateral control |
| `1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip` | `d84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9` | D382 VPM counterpart, status preserved; not exercised by NPM-specific operation |
| `1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip` | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` | actual incomplete diagnostic package, not a delivered or operator-rejected control. Its Ground is already present; do not invent OKS/placement |

Budget: one new candidate × three fresh pairs, zero confirmation series this
round, 60 s per pair / 240 s total, stop on mismatch or budget. In each pair
call unchanged `uv run --offline --locked agr validate <task-local copy>.zip
--profile {npm,vpm} --json` on the frozen inputs, the seeded KPP1 loss and
restoration; command to replay the matrix: `uv run --offline --locked python
docs/research/autoresearch-delivery-package/run.py tmp/ar196-fresh`. Archive-only:
sidecars and `--scene` deliberately omitted in all arms; no claim about build
manifests, FBX scene checks or official overall pass. Report order/identities
and per-input change counts, including `not_exercised`.

Bounds: seeded loss must flip KPP1 NPM V001 from non-fail to fail for the actual
Ground composition finding and worsen the primary count by exactly 1 in every
pair; candidate must restore exact original member inventory and bytes and the
original stages with no new fail/review/not_run. No other input may be edited;
report actual unchanged bytes and do not count no-ops as active controls. Reject
foreign donor/mismatched member bytes rather than produce an archive. Exact FBX
byte parity implies 0 m vertex displacement relative to the original in the
restored output, not relative to the incomplete archive. A fresh candidate
acceptance sheet must independently meet <=0.5% changed pixels for a KEEP;
byte parity does not substitute for this sheet. No KEEP absent an exercised
accepted active control, an operator-rejected witness, fresh coverage of the
requested checks and the image gate. If unavailable, publish the calibration
separately and mark the full package-fix hypothesis inconclusive.

## Round 196 — observed result

**Seeded V001 recovery confirmed; shared package-fix hypothesis inconclusive;
no implementation retained.** Three fresh pairs; exact pair payload parity
(SHA-256 `f9318858a787e01bc904df111ad85e37a29522bfd07a75d00f867437ff870d1d`).
Median 6.305 s, pairs 6.490 / 6.093 / 6.305 s, spread 0.396 s. The receipt
contains per-stage statuses, finding identities/statuses and candidate ZIP hashes.

| Input/state | V001 | V002–V005 | V006 NPM / V007 VPM | Median failed stage IDs | Changed members (vs original) |
|---|---|---|---|---:|---|
| KPP1 NPM, unmodified (D382) | not_run | not_run | not_run | 0 | 0, not_exercised |
| KPP1 NPM, seeded omission | fail (`Ground FBX`, `FBX count`) | not_run | not_run | 1 | 1, removed Ground |
| KPP1 NPM, exact restoration | not_run | not_run | not_run | 0 | 0 vs original; 1 restored vs omission |
| KPP1 VPM, unmodified (D382) | fail (`GeoJSON`) | not_run | review | 1 | 0, not_exercised |
| Moskovsky NPM diagnostic, unmodified | fail (`FBX count`: Ground without OKS) | not_run | not_run | 1 | 0, not_exercised |

Zero failed stages here is not a pass. Without the build manifest the
clean KPP1 NPM V001 aggregate was `not_run`, not a passing whole-stage control.
D382 is historical acceptance, not proof of the current validator result.
Moskovsky had no same-package missing-Ground trigger; its OKS must not be
synthesized. Staropetrovskiy was **not measured**: a Ground FBX exists under
`Desktop/!3D viz/NTR/33_Staropetrovskiy`, and evidence #1783 contains map/MAF
receipts, but no exact accepted archive was bound for this round. #2001 OPEN:
Sokolniki not opened. V002–V007 were not freshly calibrated on package defects;
existing scene unit controls and the #1261 V004 observation do not stand in for
native package replay. MSK-77 registration and image diff not measured. Maximum
vertex displacement from the original KPP1 NPM is **0 m by exact FBX byte
identity**, not a fresh vertex-correspondence run. All original full ZIP digests
were rechecked at the end. Repacked ZIP container bytes differ; a ZIP-hash-bound
manifest must be verified/reissued by its owner, not copied or ignored for release.

Recommendation: use this as a test for a staged, exact-member recovery path only.
Before a shared `agr` command, require an independently bound release/build
manifest, full surviving-member byte parity, the exact missing Ground digest,
and the approved coordinate evidence. Refuse wrong-address and stale donors,
and rerun export/package validation on a new archive. Do not auto-correct
survey coordinates, missing OKS, topology or the accepted originals. #1507 owns
Ground tooling and #1947 owns the stale NPM atlas-binding failure; no overlap.

Next: (1) bind an operator-rejected real archive and an accepted archive plus
its build/placement evidence, then replay V001 with manifests; (2) stage an
n-gon-only triangulation comparison with native reimport, V003/V004 collateral
checks and a same-camera acceptance sheet; (3) locate and pin the exact
Staropetrovskiy delivered ZIP before transfer, keeping Sokolniki blind until
#2001 closes.

Receipt: `autoresearch-delivery-package/receipt.json` (Git LF SHA-256
`6c9c1dc9cf84aa3a960936fbb3bab6dfbfa68e5208561b3086b95b2ebd31616f`).
Replay uses the Drive paths and all three preflight hashes above; no binaries
committed. Replay is limited to workers with access to that mount.

Affected tests: `uv run --offline --locked pytest -q -o addopts=''
docs/research/autoresearch-delivery-package/test_run.py tests/qa/test_validator.py
tests/qa/test_scene.py tests/qa/test_topology.py -m 'not blender and not max'`
— 897 passed, 18 DCC deselected. RED before the research implementation:
1 collection error (`run.py` absent). Repository guards: `PYTEST_ADDOPTS='--basetemp=C:/x/ar196-guards'
bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — GREEN, 581 passed.

Full suite: deferred to merge batch (rule 68)

---

# Round 197 — V004 topology split (OBSERVE)

## Frozen contract (written before any round-197 measurement)

Question: can a shared package-fix step that edits each connected piece on its
own (weld, triangulate n-gons, drop degenerate/duplicate faces) clear the V004
`topology defects` failure of delivered packages, or are the counted pairs
crossings BETWEEN separate pieces (tree cards, MAF parts, Revit elements sunk
into each other), which only a geometry-changing union/offset or a user
decision (conflict #44, [D313]) can remove?

Primary number (card): failed official stages V001–V007 per archive,
`uv run --offline --locked python tools/qa/validate_package.py <zip> --scene
--profile {npm,vpm} --json`, unchanged validator at this branch head, original
member/archive names. Diagnostic number (decides the fix): per render mesh,
`inter` = official `count_defects` total minus the sum over tolerance-connected
components of the same counter (`decompose.py`). A component-local repair can
at best remove `intra`; if `total - intra > 100` (the per-mesh limit) it cannot
pass that mesh, whatever it does. Pair counts are deterministic: three fresh
runs per input, median and spread of wall time; any count drift across runs
stops the round.

Parity proof: `decompose.py` total must equal the official Blender readback
count of the same mesh (`topo_breakdown.py`, which calls the unchanged
`twinqa.scene.readback`). A mesh without parity is **not measured**, not a result.

Controls: positive trigger witness = in-memory copy of the largest component
shifted through itself (`--inject`); expected direction inter rises (> 0),
intra of the original pieces unchanged. Accepted pass control = KPP1 NPM
`SM_Kpp_1_001_Main` (official 74 ≤ 100): must stay passing and its split must
not invent inter pairs it cannot explain. No package bytes are written; there
is no candidate archive, so pixel diff and vertex move are **not measured**
(0 by construction: nothing is changed).

| Fixture (Drive `AGR-evidence`) | SHA-256 | Role |
|---|---|---|
| `1609-kpp1-package-v004/draft-b25-r1/npm/0000_Kpp_1.zip` | `0ee309e7…28bfe` | D382 accepted; Ground failures accepted per package by [D313] |
| `1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip` | `d84d1df0…12ce1bf9` | D382 accepted VPM |
| `1104-elv-delivered/SM_Elevatornaya_1.zip` | `23aac6a5…5113b2dc9` | delivered ELV VPM |
| `559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip` | `8f0cb8b7…13ab3` | AC08 accepted pilot NPM |
| `559-tec26-oks-ac08-pilot-v010/SM_Nku_1.zip` | `2fe98379…38013bb` | AC08 accepted pilot VPM |

Excluded: Sokolniki (#2001 open), Staropetrovskiy (no bound archive, #196),
Moskovsky (diagnostic, no OKS). Budget: 5 archives × 3 fresh split runs + one
official `--scene` run each (validator output is deterministic; the official
run is the parity reference), ≤ 60 min wall in total; stop on parity failure,
count drift or budget. Forbidden: changing any validator, tolerance, limit or
standard; writing to fixtures; counting `not_run`/`review` as pass.
Outcome labels: H197 `confirmed` if every failing render mesh with parity has
`total - intra > 100`; `refuted` if a component-local repair could bring at
least one failing mesh to ≤ 100; otherwise `inconclusive`.
