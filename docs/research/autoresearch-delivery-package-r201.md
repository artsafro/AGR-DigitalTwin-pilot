# Round 201 — native official checks + both V004 splits on Staropetrovskiy v007 (OBSERVE)

## Frozen contract (written and committed before any round-201 measurement)

Readiness 2026-11-30_0046, blocker 3; #200 next (1). Continues the round-197
(`decompose.py`, `topo_breakdown.py`) and round-199 (`clearance_split.py`)
harness unchanged (merged from `research/autoresearch-standing-199@bfb98f1b`
and `-200@38d0b28b`). No new scorer.

Question (H201, transfer of H197/H199 to a site/MAF package, the first
non-KPP1/ELV/AC08 one): on the pinned Staropetrovskiy v007 site package, are
the native official V002–V007 failures of the kind a per-piece package-fix
step can clear, or — as on KPP1/ELV — crossings between separate pieces /
objects that only a geometry-changing step or a user rule (conflict #44,
[D313]) can remove?

Primary number (card): failed official stages V001–V007 per archive (`fail`
only; `not_run`/`review` are **not measured**, never pass), from
`uv run --offline --locked python tools/qa/validate_package.py <zip> --scene
--profile {npm,vpm} --json`, unchanged validator at this branch head.
Diagnostic numbers: per render mesh, topology `total / inter / intra` and the
best per-piece bound (`decompose.py --official --inject`); per FBX,
co-directional clearance pairs below 5 mm as `cross_object / inter_piece /
intra_piece` and the left-after-best-per-piece / per-mesh bounds
(`clearance_split.py --inject`).

Outcome labels. H201 `confirmed` if every V004-failing render mesh with
parity has `total - intra > 100` (topology) and every failing clearance FBX
has `left_after_best_per_piece > 0`; `refuted` if at least one failing mesh /
FBX could be brought to pass by a component-local repair; `inconclusive` if
V004 does not fail on either archive (then V004 is `not_exercised`, reported
as not measured), a parity check fails, or the budget stops the series.

Parity: decompose `total` = official readback count of the same mesh
(`topo_breakdown.py`); clearance split status/bands = the unchanged
`_clearance_finding` on the same readback (built into `clearance_split.py`).
A mesh without parity is **not measured**. Determinism: 3 fresh split runs
per archive; any count drift stops the round. The official `--scene` run is
deterministic; it runs 3 times per archive for the card's median of 3.

Controls. Positive trigger witnesses (in memory, `--inject`): topology —
largest component shifted through itself, expected `inter` rises; clearance —
W1 (+3 mm copy into the same mesh, expected `inter_piece` rises) and W2 (own
mesh, expected `cross_object` rises). Accepted pass control re-run unchanged:
AC08 v010 NPM `0000_Nku_1.zip` (round 197: 1 failed stage, V001 only; Main 44
≤ 100, clearance 0) — must reproduce exactly. No package bytes are written;
no candidate archive exists, so pixel diff and vertex move are **not
measured** (0 by construction).

| Fixture | SHA-256 | Role |
|---|---|---|
| Star / `final_2026-11-20/VPM/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.zip` (149 members: 1 FBX, 1 GeoJSON, 147 PNG) | `32e415f872c58caaa8ab1b941ef96103027222664e27291ac6ab9225ff338bf0` | delivered VPM v007 (#200 binding) |
| Star / `final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip` (1 FBX) | `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f` | delivered NPM, same snapshot |
| Drive `AGR-evidence/559-tec26-oks-ac08-pilot-v010/0000_Nku_1.zip` | `8f0cb8b7…13ab3` (round 197) | accepted pass control |

Star root = `C:/x/staropetrovskiy-maf-claude` (local, as #200). Inputs are
copied to `C:/x/ar201/in/` under original names (no adjacent sidecars), hash
re-checked after the copy; any mismatch stops the round.

Budget: 3 archives × (3 official `--scene` + 1 `topo_breakdown` + 3
`decompose` + 3 `clearance_split`), zero repair candidates; ≤ 60 min wall in
total, measured from the first official run; time pair 1 first and stop
`inconclusive` (partial evidence kept) if 3× it cannot fit. Stop on hash
drift, parity failure, count drift, native tool failure or timeout.
Forbidden: changing any validator, tolerance, limit or standard; writing to
fixtures; counting `not_run`/`review` as pass; Max/SINTEZ/xView; Sokolniki
(#2001 open); fabricated sidecars.

### Budget amendment (committed after the budget stop, before resuming)

The frozen series hit its stop at ~26 min: Star NPM finished 3/3 (official
67–77 s, split pairs ≈ 210 s), but the first Star VPM official run took
678.6 s (147 PNG texture checks), so 3× it plus the splits could not fit the
remaining 34 min. Per the stop rule the original series is **inconclusive
(budget)** for VPM and AC08; the killed VPM r2 partial is kept in
`C:/x/ar201/killed/` and not scored. Resumed measurement, frozen now from the
measured pair: `series_resume.sh` runs, unchanged, VPM official r2–r3 +
topo + 3 decompose + 3 clearance, then the AC08 block; budget 60 min wall
from its start (forecast 2 × 680 + ≈ 1 100 s ≈ 41 min); same stop rules,
criteria, fixtures and outcome labels — nothing else changes. A second budget
stop leaves VPM `inconclusive` with the exact command recorded.

Amendment 2 (committed before the rerun): the first resume was contaminated —
`process_manage kill` stopped only the launcher, the original `series.sh`
bash survived and ran VPM official r2/r3 concurrently with the resume (both
writing `official_starvpm_r3.json`). Both were killed; all resume-1 outputs
moved to `C:/x/ar201/killed/resume1/`, not scored. `series_resume.sh` reruns
unchanged from a fresh start with the same 60 min budget; no criterion,
fixture or script changed.

Replay: `bash docs/research/autoresearch-delivery-package-r201/series.sh`
(paths inside), then `python
docs/research/autoresearch-delivery-package-r201/receipt.py C:/x/ar201 <out>`.
Replay limited to readers with the local Star snapshot and the Drive mount.

## Round 201 — observed result

**Кратко (для Артёма).** На сданном Staropetrovskiy v007 официальный
валидатор `--scene` даёт проваленных стадий V001–V007: NPM **3** (V001 —
нет ОКС в архиве; V003 «ground skirt: broken face geometry»; V004), VPM **2**
(V003 то же; V004), 3/3 прогона одинаковы. V001 у VPM и V006/V007 — `not_run`
/`review`/нет стадии, то есть **не измерены**, а не «пройдены». Провал V004
и здесь, как на KPP1/ЭЛВ, почти целиком — пересечения **между отдельными
кусками/объектами**: NPM топология 99,9–100 % между кусками (Flora 8 805,
Ground 2 843 из 2 855, GroundEl 63 793 из 63 802); зазор < 5 мм 726 пар =
670 Ground↔GroundEl + 47 между кусками + 9 внутри куска. Лучший «почини
каждый кусок» оставляет 8 805 / 2 843 / 63 793 (порог 100) и 717 пар зазора —
не проходит ни один провальный меш. VPM (весь участок — один меш, 791 863
полигона, 94 994 куска): 4 035 178 из 4 035 258 пар между кусками, зазор 1 716
из 1 755; тот же вывод, но VPM-разбиения измерены 1 раз из 3 (стоп по
бюджету), поэтому для VPM — **inconclusive**. Итог H201: NPM **confirmed**,
VPM **inconclusive (budget)**, в целом **inconclusive** по правилу контракта.
Принятые файлы не тронуты, валидаторы не менялись, Sokolniki не открывался.

| Archive (SHA-256) | Failed V001–V007 (3/3 identical) | Not measured | Official wall s |
|---|---:|---|---|
| Star NPM `5cbf2d88` | 3 (V001 FBX count 1; V003 ground skirt; V004 topology, clearance, MAF smoothing 7 050 soft edges, MAF flipped normals 6 055) | V006 not_run, V007 absent | 77.0 / 67.4 / 67.3 |
| Star VPM `32e415f8` | 2 (V003 ground skirt; V004 topology, clearance) | V001 not_run (no build manifest), V006 absent, V007 review (17 normal maps undecidable) | 678.6 / 668.3 / 674.9 |
| AC08 NPM `8f0cb8b7` (pass control) | 1 (V001) — reproduces round 197 | V003 not_run, V004 review, V006 not_run | 1.8 / 1.7 / 1.7 |

| Render mesh (topology) | Polygons | Pieces | Official = split | Inter | Intra | Best per-piece | Runs |
|---|---:|---:|---:|---:|---:|---:|---|
| NPM `…_Flora` | 4 336 | 2 168 | 8 805 | 8 805 | 0 | 8 805 (fail) | 3/3 identical |
| NPM `…_Ground` | 10 938 | 17 | 2 855 | 2 843 | 2 | 2 843 (fail) | 3/3 identical |
| NPM `…_GroundEl` | 141 098 | 4 134 | 63 802 | 63 793 | 0 | 63 793 (fail) | 3/3 identical |
| VPM `…_Ground` (whole site) | 791 863 | 94 994 | 4 035 258 | 4 035 178 | 55 | 4 035 178 (fail) | 1/3 (budget) |
| AC08 `SM_Nku_1_001_Main` (control) | 386 | 3 | 44 | 44 | 0 | 44 (pass) | 3/3 identical |

| FBX (clearance < 5 mm) | Official | cross / inter / intra | < 1 mm | Left after per-piece / per-mesh fix | Runs |
|---|---|---|---|---|---|
| Star NPM | fail, parity ✓ | 670 / 47 / 9 | 254 / 3 / 9 | 717 / 670 | 3/3 identical |
| Star VPM | fail, parity ✓ | 0 / 1 716 / 39 | 0 / 360 / 5 | 1 716 / 0 | 1/3 (budget) |
| AC08 NPM (control) | review, parity ✓ | 0 / 0 / 0 | — | 0 / 0 | 3/3 identical |

Parity: topology split total equals the official readback count on all 5
meshes; clearance split agrees with the unchanged `_clearance_finding` on all
3 FBX. Witnesses (`--inject`): topology inter rose on every mesh (e.g. NPM
Ground 2 843 → 4 440, AC08 44 → 119); clearance W1 rose inter_piece (NPM
+1 950, VPM +1 545; on VPM the copy also welded to its host, +59 943 intra —
the conservative piece rule, as round 197), W2 rose cross_object (NPM
+1 950, VPM +61 454, AC08 +695). First non-zero intra-piece clearance pairs
in this harness (NPM 9, VPM 39, all < 5 mm, 9/5 at < 1 mm): a per-piece fix
could remove them, but it would still leave 717 / 1 716 > 0.

Run log (honest). Original series stopped at its budget (VPM official 679 s);
amendment 1 resumed VPM; that resume was contaminated by the surviving
original bash (both runs discarded to `killed/resume1/`); amendment 2 reran
unchanged and hit the 60 min budget after VPM official 3/3 + topo + one
decompose/clearance pair (`decompose_starvpm_r2` killed at 03:47:31). The AC08
control ran after the budget, outside the scored series (1.2–1.8 s per run).
Wall times are recorded, not used for any decision.

Not measured: pixel diff and vertex move (no candidate archive: 0 by
construction), MAF smoothing/flipped-normal split (V004 sub-findings with no
decomposition), V003 «broken face geometry» cause, V006 atlas padding, V001
placement/MSK-77, VPM split determinism, Sokolniki (#2001 open).

Recommendation (unchanged from 197/199, now on a site/MAF package): a shared
package-fix step must **not** try per-piece cleanup for V004; build the
report-only `agr` step (core = `decompose.py` + `clearance_split.py`) that
prints official / inter / intra / best per-piece bound per failing mesh and
routes inter-piece crossings to the user (conflict #44, [D313]). New lead:
V003 «ground skirt depth: broken face geometry» fails on 3 of 7 delivered
archives measured so far (KPP1 NPM, Star NPM, Star VPM) — find out whether it
is a real defect or a readback limitation before any repair.

Receipt `docs/research/autoresearch-delivery-package-r201/receipt.json`
(from `receipt.py C:/x/ar201`), evidence
`G:/Мой диск/AGR-evidence/201-star-v007-v004-split/` (61 files, SHA256SUMS
`eb013aa88abd0b9cf6f26f418c387a569a0e271cc07b6cb5cd3661e51e7875b1`).
