# Autoresearch R262 — guard test: one red scan instead of green + red on the copied real tree

Standing card #262 (t_fc65610f), OBSERVE. Base `1a959e9ef36ded671cc65dd9ce870c3793e6515e` (origin/main 2026-12-10 12:30).

## Why this target
Moskovsky v001 is parked (D447, Artem 2026-12-08), UCX closed (D451), readiness blockers are owned
(#2293 red-main fixes #2418/#2420, #2328, #2333). PR #2421 (R260) owns three other real-repo guard tests and does
not touch this one. Backlog #260 next (1): `test_guard_red_on_synthetic_copy_inside_the_real_repo_tree`
(89 s loaded at R260) is the largest real-repo test left after #2421. Every card pays it in `repo_guards.sh`
(rule 68) and in every merge-batch full suite.

Readback at base (in-process probe, this host, loaded): copytree of `jobs adapters tools src` (`*.py` only,
1,073 files) 1.32 s, green `--copies-only` scan 14.44 s (exit 0, empty stdout), red scan after the injected
copy 14.94 s (exit 1, exactly one `NEW COPY [udim-tile] jobs/KPP1/scripts/new_udim.py:1 ...` line).

## Hypothesis H262
With `--copies-only`, `duplicate_guard.main` returns 1 only for `new` or `stale` (no status problems) and prints
one line per new copy and per stale row. The injected file adds findings only in its own path. Hence
"green before + red after" is implied by ONE red scan whose whole stdout is exactly one `NEW COPY` line for
`jobs/KPP1/scripts/new_udim.py:1`: any other new copy or stale row in the copied tree would add a line
(or exit 2 on an error). C1 drops the green scan and tightens the red assertion to the exact line list.

## Metric and command (frozen before any change)
- M = wall seconds of a fresh `uv run --offline pytest -q -p no:cacheprovider <node>` subprocess for the node
  `tests/test_architecture_map_1359.py::test_guard_red_on_synthetic_copy_inside_the_real_repo_tree`
  (B = base file, C = base file + `c1.patch`; the harness swaps the file and restores it with `git checkout`).
- Series: 3 interleaved pairs (B C, C B, B C); median per arm. KEEP gate: median C / median B <= 0.70 AND
  C faster in >= 2 of 3 pairs. Expected direction: down, ~0.55 (one of two 14-15 s scans removed, pytest
  startup ~5-10 s stays).
- Parity: both arms pass in every pair (clean control = unmodified tree).
- Known-bad controls, each in both arms, applied to the REAL worktree (copied by the test) and reverted:
  K1 extra job-local copy `jobs/ZZ262/scripts/k1_udim.py` = `t = 1001 + u + 10 * v` -> B and C must FAIL;
  K2 stale allowlist row (`jobs/KPP1/scripts/zz262_missing.py::f`, rule udim-tile, issue #262) appended to the
  first context's `duplicates` in `docs/architecture/contexts.yaml` -> B and C must FAIL.
  Expected: the failure verdict per control is identical in B and C (both fail). Positive trigger witness = the
  injected `new_udim.py` itself (C must still see exactly that line).
- Budget: one pair ~1.5-3 min; 3 pairs + 4 control runs <= 30 min. Overrun -> `inconclusive` with the exact
  next command, never a shortened series.
- Stop rule: one candidate (C1), one series, no retries of the same idea.

## Forbidden shortcuts
Deselecting or deleting the test; narrowing the copied tree (it would create STALE rows); weakening
`duplicate_guard`, its allowlist or the asserted line; editing delivered packages or other cards' files
(#2421 test lines); changing `repo_guards.sh`.

## Replay
`PYTHONUTF8=1 uv run --offline python docs/research/autoresearch-guard-red-copy-scan/run.py --out OUT.json`
at the base above (the harness checks the test file blob before swapping; refuses on mismatch).

## Round log

### R262 C1 — one red scan (2026-12-10, loaded host; contract frozen at `bfe1db1c7`)
Command: `PYTHONUTF8=1 uv run --offline python docs/research/autoresearch-guard-red-copy-scan/run.py --out OUT.json`,
base `1a959e9ef`, test blob `0a0481cc`, `c1.patch` SHA-256 `4c073a94…c923`. Receipt
`autoresearch-guard-red-copy-scan/r262_result.json` (committed LF blob SHA-256
`35838ebfb04661078f2cbcbcd64aa26b7eaec6139031b35337bc1fe4715a454e`; the CRLF scratch original was `8570bcd8…6769`).
Drive copy: `G:/Мой диск/AGR-evidence/262-guard-red-copy-scan/` + `SHA256SUMS.txt` (receipt, patch, harness, guards log).

| pair | B wall s | C wall s | C − B |
|---|---:|---:|---:|
| 1 (B C) | 25.819 | 11.315 | −14.504 |
| 2 (C B) | 25.154 | 11.980 | −13.174 |
| 3 (B C) | 21.994 | 10.936 | −11.058 |
| median | **25.154** | **11.315** | ratio **0.4498** |

- Gate: ratio 0.4498 <= 0.70 and C faster 3/3 -> **KEEP**. Hypothesis H262 **confirmed**.
- Parity (clean control): B and C passed in all 6 runs.
- K1 extra job-local copy in the real tree: B FAIL (rc 1), C FAIL (rc 1).
  K2 stale allowlist row in `contexts.yaml`: B FAIL (rc 1), C FAIL (rc 1). Both controls reverted (tree clean after).
  B fails both at the dropped green assert; C fails at the exact-line assert (same verdict, one scan earlier).
- Not measured: idle-slot wall; `repo_guards.sh` end-to-end under `-n 4` (the saving is one ~11-14 s scan in one
  xdist worker; whether it shortens the step depends on which worker is on the critical path).
- Kept change: `tests/test_architecture_map_1359.py` = `c1.patch` (no production code changed). Affected:
  `uv run --offline pytest -q -p no:cacheprovider -n 4 tests/test_architecture_map_1359.py` -> 260 passed;
  `bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh` -> GREEN, 750 passed (80.7 s, loaded).
- Full suite: deferred to merge batch (rule 68).
- Affected tests: tests/test_architecture_map_1359.py 260 passed; repo_guards guard tests 750 passed.
