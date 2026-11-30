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
