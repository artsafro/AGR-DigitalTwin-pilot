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

## Round 197 — observed result

**Кратко (для Артёма).** На 5 сданных архивах (KPP1 NPM/VPM v004, ЭЛВ VPM,
AC08 v010 NPM/VPM) официальный валидатор `--scene` даёт 2/1/1/1/2 проваленных
стадий V001–V007 (медиана 1). Провал V004 «topology defects» есть в двух
архивах (KPP1 NPM — Flora/Ground/GroundEl, ЭЛВ — Main), и он почти целиком
состоит из пересечений **между отдельными кусками** одного меша (деревья друг
с другом, МАФ и куски в рельефе, элементы Revit друг в друге): 99,2–100 %.
Поэтому общий шаг «починить пакет» вида «сварить/триангулировать/почистить
каждый кусок» V004 не проходит ни на одном провальном меше (лучший
достижимый счёт 15 976…150 455 при пороге 100). Это решение пользователя
(конфликт #44, исключения [D313]) или изменяющий геометрию шаг
объединения/разведения кусков с листом приёмки — не автоматика. Гипотеза
H197 **подтверждена**; кода в продукт не внесено, принятые файлы не тронуты.

H197 **confirmed** (receipt summary). Fresh: one official `--scene` run per
archive (deterministic validator; walls 86.4 / 8.7 / 84.0 / 2.0 / 2.4 s) and
three split runs per archive, 3/3 identical counts, median walls 111.5 /
11.5 / 46.7 / 1.5 / 1.3 s (machine loaded: the first, discarded-label series
had 75.7 / 8.0 / 35.7 / 1.1 / 1.0 s with the same counts). Parity 9/9 render
meshes: split `total` equals the official Blender readback count exactly.

| Archive (SHA-256 prefix) | Failed V001–V007 | Failing stage findings |
|---|---:|---|
| KPP1 NPM `0ee309e7` | 2 | V003 ground skirt «broken face geometry»; V004 topology + co-directional clearance |
| KPP1 VPM `d84d1df0` | 1 | V001 GeoJSON missing |
| ELV VPM `23aac6a5` | 1 | V004 topology + co-directional clearance |
| AC08 NPM `8f0cb8b7` | 1 | V001 FBX count / Ground FBX |
| AC08 VPM `2fe98379` | 2 | V001 GeoJSON; V003 `triangulated`: `UCX_SM_Nku_1_Main_001` not triangulated |

| Render mesh | Polygons | Pieces | Official | Inter (between pieces) | Intra | Best per-piece repair | Left if only inter removed |
|---|---:|---:|---:|---:|---:|---:|---:|
| KPP1 `SM_Kpp_1_Flora` | 109 327 | 10 895 | 150 567 | 150 455 | 112 | 150 455 (fail) | 112 (fail) |
| KPP1 `SM_Kpp_1_Ground` | 18 891 | 241 | 15 976 | 15 976 | 0 | 15 976 (fail) | 0 |
| KPP1 `SM_Kpp_1_GroundEl` | 51 598 | 4 202 | 63 537 | 63 537 | 0 | 63 537 (fail) | 0 |
| ELV `SM_Elevatornaya_1_Main` | 131 384 | 1 211 | 66 182 | 65 675 | 507 | 65 675 (fail) | 507 (fail) |
| KPP1 `SM_Kpp_1_(001_)Main` (pass control) | 22 592 | 20 | 74 | 28 | 5 (+41 dup. vertices) | 28 | 46 |
| AC08 `SM_Nku_1_(001_)Main` (pass control) | 386 | 3 | 44 | 44 | 0 | 44 | 0 |
| ELV `MainGlass` / KPP1 `MainGlass` | 1 280 / 524 | 462 / 42 | 11 / 0 | 11 / 0 | 0 | — | — |

Controls. Accepted pass controls (KPP1 Main 74, AC08 Main 44) stay ≤ 100 and
their split is exact. Positive witness (`--inject`, in memory): total and
inter rose on every exercised mesh (e.g. Ground 15 976 → 19 382, AC08 44 →
119). On the two OKS Mains (KPP1, ELV) the shifted copy also welded to the
original through coincident vertices, so part of its crossings counted as
intra (KPP1 5 → 1 069, ELV 507 → 1 010): the conservative piece rule merges
touching pieces, which can only move pairs from inter to intra, never the
other way, so the «best per-piece repair» bound above is a lower bound. The
contract's «intra unchanged» expectation held on 7/9 meshes only; recorded,
not re-tuned. `SM_Elevatornaya_1_Light.fbx` (lights only) is **not measured**
(Blender FBX light import ZeroDivisionError). Not measured: V004
co-directional clearance split, V001 placement/MSK-77, V006 atlas padding,
pixel diff and vertex move (no candidate archive exists: 0 by construction),
Staropetrovskiy (no bound archive), Sokolniki (#2001 open).

Side finding for a separate card (not changed here): the only V003 n-gon fail
in this set is a **collision** hull, `UCX_SM_Nku_1_Main_001` in AC08 v010 VPM;
triangulating UCX hulls is invisible in the render and component-local, so it
is the one clean package-fix candidate; it needs a native re-export plus
V003/V004/UCX readback, not a Blender re-export of the whole FBX.

Recommendation for a shared package-fix step: do **not** build a per-piece
cleanup for V004; build a report-only `agr` step (core = `decompose.py` logic)
that prints, per failing mesh, official / inter / intra / best per-piece bound
before any repair attempt, so the agent stops at once with exact numbers and
routes inter-piece crossings to the user (conflict #44, [D313]-style
exception) instead of spending repair rounds. Repairs worth a measured card:
UCX triangulation (AC08 V003) and the intra remainder only where
`inter ≤ 100` (none in this set).

Replay (Drive mount needed, otherwise limited): copy the five ZIPs above
(original names) to `<dir>/in/...` as in `official.sh`/`series2.sh` from
`G:/Мой диск/AGR-evidence/197-v004-topology-split/` (SHA256SUMS.txt
`dbdcb86c953ffb552010673580e0714f5442f1649291ccdbc85417cb689a64b2`, 29 files);
official topology per archive: `uv run --offline --locked python
docs/research/autoresearch-delivery-package/topo_breakdown.py <zip> <topo.json>`;
split: `uv run --offline --locked python
docs/research/autoresearch-delivery-package/decompose.py <zip> <out.json>
--official <topo.json> --inject`; stages: `uv run --offline --locked python
tools/qa/validate_package.py <zip> --scene --profile {npm,vpm} --json`;
receipt: `python docs/research/autoresearch-delivery-package/receipt_r197.py <dir>`.
Receipt `autoresearch-delivery-package/receipt_r197.json`, script hashes inside.
Attempt log: (1) pure-Python split via `tools/qa/archive_diff.py` and the
counter's own broad phase — > 6 min on KPP1 NPM, no output, killed; cannot
share the readback's BVH candidates; (2) first Blender series mislabelled the
bound (`best_component_local_total` = duplicates + intra); fixed, whole series
re-run, only the re-run is reported.

Affected tests (round 197): `uv run --offline --locked pytest -q -o addopts=''
docs/research/autoresearch-delivery-package/test_run.py tests/qa/test_topology.py
-m 'not blender and not max'` — 186 passed (3 new harness tests: refuse-existing
output ×2, two sunk boxes = inter-only crossings; written with the scripts, not
run RED first). No product code changed. Repository guards:
`PYTEST_ADDOPTS='--basetemp=C:/x/ar197-guards' bash
C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` — GREEN, 581 passed.

# Round 199 — V004 co-directional clearance split (OBSERVE)

## Frozen contract (written before any round-199 measurement)

Question (#197 next 2, #198 next 3): the second V004 failure, `co-directional
clearance` (any co-directional overlapping face pair closer than the 5 mm band
minimum fails; threshold 0 pairs), on the same delivered archives — are its
below-band pairs inside one connected piece (a per-piece package fix could
remove them), between separate pieces of one mesh, or between different
meshes of the FBX (an assembly/placement question: MAF on terrain, Flora on
Ground, Revit elements sharing a plane)?

Primary number (card): failed official stages V001–V007 per archive, unchanged
from round 197 (no candidate archive is built). Diagnostic number: per FBX,
the official below-band pairs split into `cross_object` (pair faces in
different meshes), `inter_piece` (same mesh, different 0.002 m
tolerance-connected component, the round-197 piece rule) and `intra_piece`.
Bounds: best per-piece repair leaves `cross_object + inter_piece`; best
per-mesh repair (anything that edits one mesh, incl. moving its own pieces
apart) leaves `cross_object`. The check passes only at 0, so H199 `confirmed`
if every failing FBX with parity keeps `cross_object + inter_piece > 0`;
`refuted` if at least one failing FBX has all its below-band pairs intra-piece;
otherwise `inconclusive`. The per-mesh bound is reported, not part of H199.

Command (`clearance_split.py`): official `twinqa.scene.readback` of every FBX
member, faces built exactly as `_clearance_finding`, unchanged
`co_directional_pairs` + `co_directional_distribution`, then the
classification. Parity: the script calls the unchanged `_clearance_finding`
on the same readback and its `status` / `observed` text must equal the
recomputed numbers, and its below-band count must equal the round-197
official `--scene` JSON (ELV 46, KPP1 NPM Ground 406, others 0). An FBX
without parity is **not measured**. Three fresh runs per archive (fresh
readback each), counts must be identical; median and spread of wall time.

Controls. Pass controls = the three archives whose clearance is `review`
(KPP1 VPM, AC08 NPM, AC08 VPM; 0 below band): must stay 0 below band; their
in-band/above-band pairs are classified too, so the classifier is exercised on
accepted geometry. Positive witnesses (in memory, per FBX, on the mesh with
most polygons, its largest component copied and moved +3 mm in Z; 3 mm >
0.002 m piece tolerance, < 5 mm band): W1 copy appended to the same mesh —
expected `inter_piece` rises, `intra_piece` and `cross_object` unchanged; W2
copy as a separate mesh — expected `cross_object` rises, the other two
unchanged. Intra-piece path: a unit test (two parallel faces 3 mm apart joined
by a strip = one piece); no delivered control, so on packages it is
**not measured** if no real intra pair exists. Pixel diff and vertex move:
**not measured** (0 by construction, no bytes written).

| Fixture (local copy of the round-197 Drive fixtures) | SHA-256 | Official clearance |
|---|---|---|
| `C:/x/ar197/in/0000_Kpp_1.zip` (KPP1 NPM v004) | `0ee309e7…6e228bfe` | Ground FBX fail 406, `_01` review |
| `C:/x/ar197/in/kpp1vpm/SM_Kpp_1.zip` | `d84d1df0…b12ce1bf9` | review |
| `C:/x/ar197/in/SM_Elevatornaya_1.zip` (ELV VPM) | `23aac6a5…75113b2dc9` | fail 46 |
| `C:/x/ar197/in/ac08v010/0000_Nku_1.zip` | `8f0cb8b7…4aef565ab3` | review |
| `C:/x/ar197/in/ac08v010/SM_Nku_1.zip` | `2fe98379…cb38013bb` | review |

Excluded: Sokolniki (#2001 open), Staropetrovskiy (no bound archive),
Moskovsky (no OKS package). Budget: 5 archives × 3 runs ≤ 60 min wall;
stop on parity failure, count drift or budget (then `inconclusive`).
Forbidden: changing any validator, tolerance, band, limit or standard;
writing to fixtures; counting `review`/`not_run` as pass; re-tuning the piece
tolerance after seeing results.

## Round 199 — observed result

**Кратко (для Артёма).** Второй провал V004 — «co-directional clearance»
(сонаправленные перекрывающиеся грани ближе 5 мм; порог 0 пар) — на сданных
архивах есть в двух FBX: KPP1 NPM Ground (406 пар) и ЭЛВ VPM (46 пар). Ни одной
из этих пар нет **внутри** одного куска: KPP1 — 406/406 между отдельными
кусками одного меша (GroundEl 387, Ground 19; 92 из них совпадают в одной
плоскости, d < 1 мм), ЭЛВ — 42 пары между мешами `Main` и `MainGlass` (стекло
в плоскости рамы, 6 при d < 1 мм) и 4 пары между кусками `Main`. Значит общий
шаг «починить каждый кусок» эту проверку не проходит нигде (остаётся 406 и
46). Шаг, правящий один меш целиком (развести куски на ≥ 5 мм), в принципе
мог бы закрыть KPP1 (останется 0), но это изменение геометрии принятого
Ground ([D313] уже принял эти 406 пар); у ЭЛВ останется 42 пары стекло/рама —
это вопрос сборки (на сколько стекло отстоит от рамы), решение за Артёмом.
Гипотеза H199 **подтверждена**; принятые файлы не тронуты, кода в продукт нет.

H199 **confirmed** (receipt `receipt_r199.json`, `stops: []`). Three fresh
runs per archive (fresh official readback each), counts identical 5/5
archives; median wall (spread) KPP1 NPM 228.0 s (1.7), KPP1 VPM 35.5 s (0.3),
ELV 222.9 s (1.2), AC08 NPM 1.57 s (0.05), AC08 VPM 1.47 s (0.11). Parity 6/6
non-light FBX: the unchanged `_clearance_finding` status and below/in/above
counts equal the recomputed split, and the below-band counts equal the
round-197 official `--scene` JSON (406, 46, 0, 0, 0, 0). Primary number
unchanged from round 197 (failed V001–V007 2/1/1/1/2, median 1): no candidate.

| FBX (official clearance) | Below 5 mm | cross_object | inter_piece | intra_piece | Left after best per-piece fix | Left after best per-mesh fix |
|---|---:|---:|---:|---:|---:|---:|
| KPP1 NPM `0000_Kpp_1_Ground.fbx` (fail) | 406 | 0 | 406 (GroundEl 387, Ground 19; 92 at d < 1 mm) | 0 | 406 (fail) | 0 |
| ELV VPM `SM_Elevatornaya_1.fbx` (fail) | 46 | 42 (Main / MainGlass; 6 at d < 1 mm) | 4 (Main) | 0 | 46 (fail) | 42 (fail) |
| KPP1 NPM `_01`, KPP1 VPM, AC08 NPM, AC08 VPM (review, pass controls) | 0 | 0 | 0 | 0 | 0 | 0 |

Accepted controls exercised: the classifier ran on their in-band and
above-band pairs too (KPP1 Main in band 268 cross_object, above 6 009 / 12 370
/ 33 402; AC08 in band 12 inter_piece), and below band stayed 0.
Witnesses (in memory, +3 mm copy of the largest component of the biggest
mesh). W2 (copy as its own mesh): below-band `cross_object` rose on 6/6 FBX
(+26 893 KPP1 Main, +329 KPP1 Flora, +60 157 ELV Main, +695 AC08), the other
two classes unchanged on 6/6 — as frozen. W1 (copy inside the same mesh):
expected direction on KPP1 Ground (Flora host, `inter_piece` +329, others
unchanged); on the four OKS-Main hosts the copy was linked to the original by
the 0.002 m single-linkage piece rule, so its pairs counted as `intra_piece`
(+26 893 / +60 153 / +695) — the same effect round 197 recorded; recorded, not
re-tuned. That rule can only move pairs from inter to intra, so the 0
`intra_piece` on both failing FBX is exact and the per-piece bound is a lower
bound. Not measured: a real intra-piece below-band pair on a package (none
exists; covered by the unit test), the light FBX (`SM_Elevatornaya_1_Light`,
official clearance not run for role `light`), pixel diff and vertex move (0
by construction), V001/V003/V006, Staropetrovskiy, Sokolniki (#2001 open).

Recommendation for the shared package-fix step: extend the round-197
report-only `agr` step with this split — per failing FBX print below-band
pairs by `cross_object / inter_piece / intra_piece`, the object pairs and the
two bounds, and stop before any repair when the per-piece bound is > 0 (here
always). Do **not** build an automatic «move pieces apart» repair: on the only
case it could close (KPP1 Ground) it edits accepted Ground geometry that
[D313] already accepted, and the ELV glass/frame case needs a user rule for
the glass offset from the frame. Question for Artem (not a validator change):
should glass that lies in the frame plane (< 5 mm, ELV 42 pairs) be pushed
to ≥ 5 mm in production, or accepted per package like [D313]?

Replay (fixtures local or from the round-197 Drive set, hashes in the
contract table): `bash docs/research/autoresearch-delivery-package/series_r199.sh`
(writes `C:/x/ar199/split_<tag>_r<1-3>.json`, 15 runs, ≈ 25 min), then
`python docs/research/autoresearch-delivery-package/receipt_r199.py C:/x/ar199
<out.json>`. Single archive: `uv run --offline --locked python
docs/research/autoresearch-delivery-package/clearance_split.py <zip>
{npm,vpm} <out.json> --inject`. Evidence: `G:/Мой диск/AGR-evidence/199-v004-clearance-split/`
(32 files, SHA256SUMS.txt `f3d402d2b10e953ff664ea0690c4757da178c6d115ac01f61960fbc362472e23`).
Receipt `receipt_r199.json` SHA-256 `d189ccee5d0756c8d6cad5328c5d47424a8de38607cd685138c5705d44a30e1b`
(working copy, CRLF; Git LF blob `1f8ba19e1cf0b04ea46dcb5945a2b755cf660abf88a0836e874ef7b6d79b8794`),
script hashes inside. Attempt log: one attempt, no repair attempts needed.

Affected tests (round 199): `uv run --offline --locked pytest -q -o addopts=''
docs/research/autoresearch-delivery-package/test_clearance_split.py
docs/research/autoresearch-delivery-package/test_run.py tests/qa/test_clearance.py
-m 'not blender and not max'` — 79 passed, 1 deselected (5 new harness tests,
written with the script, not run RED first; no product code changed).

Full suite: deferred to merge batch (rule 68)
