# Autoresearch: Blender exit-code repository scan inside `repo_guards.sh` (standing #255b, t_da7be612)

## Кратко для Артёма

(заполняется после замера — см. «Result»)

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

(filled after measurement)
