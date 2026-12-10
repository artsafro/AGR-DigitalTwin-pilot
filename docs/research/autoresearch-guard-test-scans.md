# Autoresearch R260 — guard tests: real-repo `duplicate_guard` scans subsumed by one CLI run

Standing card #260 (t_9952946d), OBSERVE. Base `c7495ce2c` (origin/main 2026-12-10 08:48).

## Why this target
Moskovsky v001 is parked (D447, Artem 2026-12-08), UCX closed (D451), readiness blockers are owned
(#2293 / #2328 / #2333). No open issue or PR touches `duplicate_guard` or its tests. Backlog #259 next (3):
"test-side: 6 full real-repo runs inside the guard tests - the largest remaining lever". Every card pays
this cost in `repo_guards.sh` (rule 68) and in every merge-batch full suite.

Readback at base (`--durations=14`, loaded host, guard step 257 s, 749 passed, 1 failed = known main RED
`test_scratch_input_guard`, owned by t_80f7f4de):

| test | s | what it runs on the real repo |
|---|---:|---|
| `test_architecture_map_1359::test_guard_green_on_repo_with_allowlist` | 93.6 | in-process `main([]) == 0` |
| `test_architecture_map_1359::test_guard_fresh_process_cli` | 92.8 | fresh `duplicate_guard.py` exit 0 |
| `test_architecture_map_1359::test_guard_red_on_synthetic_copy_inside_the_real_repo_tree` | 89.0 | copied tree, `--copies-only` x2 |
| `test_duplicate_status_1424::test_cli_exit_1_on_a_new_live_bypass` | 86.8 | in-process `main([])` with empty baselines == 1 |
| `test_duplicate_status_1424::test_repo_guard_cli_fresh_process_exit_0_and_prints_the_russian_table` | 69.4 | fresh `duplicate_guard.py --table` exit 0 |
| `test_duplicate_status_1424::test_repo_every_row_has_a_status_and_agrees_with_call_chains` | 45.0 | `live_chains` + `status_problems == []` |

## Hypothesis H260
`duplicate_guard.main` (lines 1081-1124) runs the identical check path with or without `--table`
(`--table` only prints the table afterwards); exit 0 means `new`, `stale` and `problems` are all empty, and
`problems` starts with `status_problems(root, rows, chains, roots, finished)` with exactly the arguments the
`every_row` test computes. Therefore three real-repo verdicts are strict subsets of the fresh `--table` run:

- C1a drop `test_guard_fresh_process_cli` (same command without `--table`);
- C1b drop `test_guard_green_on_repo_with_allowlist` (same `main([])`, in-process);
- C1c `test_repo_every_row_...`: keep the cheap row-count / STATUSES asserts, drop `live_chains` + `status_problems`.

Kept real-repo work: fresh `--table` CLI (green verdict), in-process exit-1 positive (empty baselines),
synthetic copy inside the copied tree. Full real-repo scans 6 -> 3 (deterministic count).

## Metric and command (frozen before any change)
- M = wall seconds of the `repo_guards.sh` pytest step:
  `uv run pytest -q -p no:cacheprovider -n 4 <the 9 guard test files of repo_guards.sh>`.
- Series: 3 interleaved pairs (B C, C B, B C), arms toggled by `git show <rev>:<path>` of the two test files
  only; median per arm; keep gate median C / median B <= 0.85 AND C faster in >= 2 of 3 pairs.
- Parity (each pair): passed(B) - passed(C) == 2 (C1a + C1b), same failed set in B and C
  (pre-existing known RED allowed in both).
- Known-bad controls, each in both arms, on the two changed files only:
  K1 new job-local copy `jobs/ZZ260/scripts/new_udim.py` = `t = 1001 + u + 10 * v` -> C must still fail
  (the `--table` CLI test) ; K2 drop `step: "#1380"` of the first live-bypass row in `contexts.yaml`
  (`live-bypass needs step`) -> C must still fail. Expected: every B failure kind has at least one C failure.
  Clean control = the same two files on the unmodified tree: green in both arms.
- Budget: one pair ~ 4-9 min on this host; 3 pairs + 4 control runs <= 60 min. Overrun -> `inconclusive`
  with the exact next command, never a shortened series.
- Stop rule: one candidate (C1), one series. No retries of the same idea.

## Forbidden shortcuts
Deselecting tests other than the three subsumed verdicts above; weakening `duplicate_guard` or its
allowlist; editing delivered packages or other cards' files; changing `repo_guards.sh`.

## Replay
`PYTHONUTF8=1 uv run --offline python docs/research/autoresearch-guard-test-scans/run.py --base c7495ce2c --cand <C1 sha> --out OUT.json`

## Round log
(filled after the series)
