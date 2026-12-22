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

| arm | pair 1 (B,C) | pair 2 (C,B) | pair 3 (B,C) | median | passed | failed |
|---|---:|---:|---:|---:|---:|---:|
| B `c7495ce2c` | 265.053 | 179.781 | 156.120 | **179.781** | 747 | 3 |
| C1 `707da944` | 151.435 | 122.449 | 124.145 | **124.145** | 745 | 3 |

- M: C/B = **0.6905** (gate <= 0.85 PASS), C faster 3/3 pairs (-113.6, -57.3, -32.0 s). Loaded host
  (other lanes running), so absolute seconds are context; the deterministic part is 6 -> 3 real-repo scans.
- Parity: passed B - C = 2 in every pair (exactly C1a + C1b); failed sets identical in all 6 runs:
  `test_scratch_input_guard::test_no_new_scratch_files` (known main RED, owned by t_80f7f4de) and two
  `test_search_noise_1614` failures caused by this card's own new research files (missing ownership rows /
  `.ignore`; fixed after the series in the same branch, identical in both arms during the series).
- Controls (the two changed files only):
  - clean: B 298 passed, C 296 passed, 0 failed in both.
  - K1 new copy `jobs/ZZ260/scripts/new_udim.py`: B 4 failed (`test_guard_fresh_process_cli`,
    `test_guard_green_on_repo_with_allowlist`, `test_guard_red_on_synthetic_copy_inside_the_real_repo_tree`,
    `--table` CLI); C 2 failed (synthetic copy, `--table` CLI). B - C = exactly the two dropped tests -> caught.
  - K2 live-bypass row without `step`: B 46 failed, C 44 failed; B - C = exactly the two dropped tests, C - B
    empty; C still fails `--table` CLI, `every_row` (row schema), `cli_exit_1`, `report_1424`.
- Result: H260 **confirmed** (KEEP, observe). Receipt `autoresearch-guard-test-scans/r260_result.json`
  SHA-256 of the committed (LF) blob `e8c24f12a5b64cba350736b57ee529d60f503b1bfb958f3e10732d1545ab982a`
  (`git show HEAD:<path> | sha256sum`; the CRLF scratch original was `b877789b…c605`), log `r260_log.txt`.
- Post-series `repo_guards.sh` on the branch: 747 passed, 1 failed = the known main RED
  `test_no_new_scratch_files` (`jobs/4bk-k3/revit-intake-2381/summary.json`, owned by t_80f7f4de); the two
  search_noise failures are gone after the ownership rows + `.ignore` entries.

## Кратко для Артёма
Тесты-сторожа `repo_guards.sh` шесть раз полностью сканировали репозиторий `duplicate_guard`. Три из этих
проверок — точные повторы одного запуска `duplicate_guard.py --table` (тот же путь проверки, то же правило
кода выхода). Убрали эти три повтора (2 теста, 1 тест укорочен). Время шага тестов-сторожей: медиана
180 -> 124 с (−31 %), быстрее в 3 из 3 пар. Ни одна проверка не ослаблена: на двух намеренно сломанных
копиях (новая копия UDIM-формулы, строка live-bypass без `step`) оставшиеся тесты краснеют, разница с
базой — ровно два удалённых теста.
