# Autoresearch: Blender exit-code repository scan inside `repo_guards.sh` (standing #255b, t_da7be612)

## Кратко для Артёма

Проверку `repo_guards.sh` запускает каждая карточка, и один её тест (поиск вызовов Blender без
`--python-exit-code`) занимает 20–35 с. Я проверил, можно ли его ускорить без ослабления проверки:
сначала искать в файле строку `--background`, а полный разбор запускать только при находке. Не ускоряет:
медиана 20,0 → 21,8 с, отношение 1,09 при пороге ≤ 0,50. Результат проверки совпал на всех 3035 файлах,
все 5 нарушений-свидетелей пойманы. Основное время уходит на разбор Python-файлов (`ast.parse`), а не на
обход дерева. Код не менялся: режим OBSERVE, внедрять нечего. Главный резерв скорости — шесть полных
сканов `duplicate_guard` в тестах, по 25–41 с каждый.

## Why this target

Orchestrator 2026-12-10: Moskovsky V001/V003/V004 stay parked (no GroundEl/school source); pick another
unowned measurable target that needs no missing source and no 3ds Max. `repo_guards.sh` runs on every card
twice (implementer + reviewer, rule 68 addendum) and has grown from 542 to 750 tests since the last
measurement (standing #7/#11, 2026-11-20). No open issue/PR owns it (`gh issue/pr list --search
"repo_guards OR duplicate_guard"`: empty). Profile at `origin/main` `92a7cdab` (one unpaired run, loaded PC):
duplicate_guard CLI 23 s + guard pytest 110 s (`750 passed`). Slowest calls: six real-repo duplicate_guard
scans in tests (41 / 30 / 30 / 27 / 25 / 25 s; studied in #7-#11, needs a cross-process cache - not this round)
and **`test_repository_headless_blender_calls_pass_exit_code` 35 s** - never studied. cProfile of that scan:
3035 tracked files (2104 .py), 0 violations, ~2/3 of the time in `ast.walk` (bindings walk + node walk +
nested `_string_constants` walks); `ast.parse` itself ~13 %.

## Frozen contract (written before any candidate run)

- Base: `origin/main` `92a7cdabcbe11abf8b4501261bf3786fc3555023`, scratch detached worktree
  `C:/x/ar_t_da7be612/wtB`. Nothing in `src/`, `tools/` or `tests/` of this branch changes (OBSERVE).
- Candidate C1 `c1_constant_gate` (harness `autoresearch-repo-guards-blender-harness/bench_scan.py`): per .py
  source (and per markdown python fence, which calls the same function) parse once and do ONE `ast.walk`;
  if no `str` Constant contains the substring `--background`, return `[]`; otherwise run the original
  `_scan_py_source` unchanged. Exactness argument: every violation kind needs `_BACKGROUND` to match either a
  str constant inside a List/Tuple, or a segment of a command that is itself a str Constant; segments from
  `_strip_shell_comment` / `_split_commands` are newline-free contiguous substrings of that constant (comment
  removal keeps the newline), so a match implies the substring in some constant. Implicit concatenation,
  escapes and f-string parts are resolved by the parser before the gate.
- Stage 1 metric (in-process): wall seconds of `repository_violations()` on wtB, B vs C1 interleaved
  B,C / C,B / B,C in one process, median of 3. Gate to stage 2: ratio <= 0.50, every pair faster.
- Parity (stage 1, untimed): per-file `(lineno, kind)` lists over every tracked file identical B vs C1
  (sha256 of the sorted JSON); witnesses: argv literal, implicit concatenation, `\x62` escape, f-string part,
  `subprocess.run` command string -> each >= 1 violation in B and identical in C1; clean control (flag present)
  -> 0 in both. Mutation witness: a gate that drops the fallback (always `[]`) must fail the witnesses
  (shown by the witness rows themselves: B >= 1).
- Stage 2 metric (only if stage 1 passes): wall seconds of the whole
  `bash C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh`, wtB vs wtC (wtC = wtB + C1 written as real
  code into `tests/test_blender_exit_code_guard.py`, uncommitted scratch), driver `e2e_bench.py run --work
  C:/x/ar_t_da7be612` (one untimed warm-up each, pairs B,C / C,B / B,C, median of 3).
  Keep: median C <= 0.90 x median B (one test of 750; the 0.80 bar of #7 was for the whole scanner), every pair
  faster, every run GREEN with the same pass count.
- Stop: stage 1 fails its gate, any parity mismatch, stage 2 recorded, or 75 min of measurement.
  Budget: one candidate, no confirm re-run beyond the 3 pairs.
- Forbidden: deselecting/skipping tests, changing `-n`, editing `repo_guards.sh`, weakening the guard
  (the gate must be exact - parity above), touching delivered packages or other cards' files.
- Calibration (card rule 3) does not apply: wall time with exact output parity, not a quality score.
- Loaded workstation, not an idle slot; all samples reported.

## Round log

### Stage 1, C1 `c1_constant_gate`: REFUTED (stop per contract, stage 2 not run)

Replay: `cd C:/x/ar_t_da7be612/wtB && PYTHONUTF8=1 uv run python <branch>/docs/research/autoresearch-repo-guards-blender-harness/bench_scan.py --repo C:/x/ar_t_da7be612/wtB --out <new json>`
(wtB = detached `92a7cdab`; harness at contract commit `34593999`). Raw record: `C:/x/ar_t_da7be612/stage1.json`
(scratch on this PC; all numbers are reproduced below).

| pair | B s | C1 s |
|---|---|---|
| 1 (B,C) | 19.982 | 27.195 |
| 2 (C,B) | 22.165 | 21.841 |
| 3 (B,C) | 20.000 | 19.465 |
| **median** | **20.000** | **21.841** -> ratio **1.092** (gate <= 0.50 failed; 2/3 pairs faster) |

- Parity: 3035 tracked files, per-file lists identical, sha256 `00165a3425c1f7016585175a88eb270da7f89ef6d9240752d9544a2f19ba864a`
  both sides, 0 repository violations. Witnesses: argv literal, implicit concatenation, `\x62` escape, f-string part
  -> `python argv literal` at line 1 in B and C1; `subprocess.run` string -> `python command string` at line 2 in both;
  clean control -> 0 in both. All five positive triggers exercised; the clean control is the only negative.
- Why it lost (diagnostics after the stop, not timed for keep): `read` of the 2104 .py files 0.5 s (26 MB);
  one `ast.walk` over all trees 5.0 s (5.68 M nodes); the gate's walk 4.5 s, and 153 files still pass the gate
  (they contain a `--background` constant) and run the full original path. Streaming `ast.parse` alone took
  8.3-12.7 s with GC on and 5.4-9.3 s with GC off, while the full unchanged `_scan_py_source` loop took 17.0-36.4 s
  in the same process: **parse is about half of the scan, and the PC swings by about 2x between identical runs**.
  The extra walk that cProfile blamed was profiler overhead (61 s profiled vs 20 s plain).
- Hypothesis "the bindings/node/constant walks dominate and an exact constant gate halves the scan": **refuted**.
  No candidate code was written into any worktree; nothing to adopt.

### Next targets (not measured here)
1. The only lever left in this test is skipping `ast.parse` for files that cannot match. An exact gate needs a parser-free
   proof (escapes, implicit concatenation); a raw-text pre-filter would be a weakening and is not proposed.
   Cross-run cache keyed by blob sha (`git ls-files -s`) keeps exactness: measure it only if the guard's 20-35 s becomes
   the critical path.
2. The real wall of `repo_guards.sh` is the six full duplicate_guard scans inside tests (25-41 s each under `-n 4`) plus
   the CLI scan (23 s). #7-#11 proposed reusing one scan of the unchanged tree per pytest worker: still unmeasured, the
   largest remaining lever.
3. Noise: identical runs differ by about 2x on this PC under load. Every future wall round here needs interleaved pairs, and
   one unpaired run is not evidence.
