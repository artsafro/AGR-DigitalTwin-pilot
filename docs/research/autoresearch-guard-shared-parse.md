# Autoresearch #259 — one `ast.parse` per file in `duplicate_guard` (OBSERVE)

Card: standing autoresearch #259 (kanban t_34f29a55). Branch `research/autoresearch-standing-259`.
Base (frozen): `f28626aec57dfc9247c67cbaff6c1c15af796883`
(`tools/architecture/call_chains.py` SHA-256 `c866316a4b6104e789bfa9603408ba5d7e9338f96f81263b9a5c4d1ee40ee857`,
`tools/architecture/duplicate_guard.py` SHA-256 `194e0e640afa70e44c4c2f94633b7447445fb317b0be593608ce0444f23c5696`;
both identical to the #258 base `40bd77b5`).

## Why this target

Moskovsky v001 stays parked (D447); the UCX night topic is closed (D451); readiness blockers 2026-12-10_0605 are
owned (#2293, #2328, #2333). No open PR or issue on `duplicate_guard` / `call_chains` / `repo_guards`. Backlog #258
next (2) "R3 one parse per file shared by `scan` and `call_chains`" is unmeasured. #258 C1 (walk sharing inside
`call_chains`) is a different lever and is NOT part of this candidate.

Readback at the base (2026-12-10, loaded host, one in-process `main([])`, `ast.parse` wrapped): wall 67.1 s,
`ast.parse` 1 864 calls = 26.85 s, only 1 069 distinct files: 795 re-parses (742 files parsed more than once:
`scan` -> `call_chains.parse` in `load_live` -> `calls_owner`). A full `duplicate_guard` run happens once in
`repo_guards.sh` and 6 more times inside its guard tests (durations 31-57 s each under `-n 4`).

## Hypothesis H259

C: a content-keyed parse memo `call_chains.parse_source(source, rel)` -> key `(rel, source bytes)`, active only inside
`with call_chains.shared_parse():` (outside it every call parses, as today). `call_chains.parse`,
`duplicate_guard.scan` and `duplicate_guard.calls_owner` use it; `duplicate_guard.main` wraps its body in the context,
which empties the memo on exit. Same source + same filename -> same AST (no code here mutates trees), so the output
cannot change; a changed file has different bytes and is parsed again. Expected: parse calls 1 864 -> 1 069; CLI
wall down by the re-parse share (~15-20 %).

## Metric and protocol (frozen before any change)

- **M (primary)**: fresh-process wall of `duplicate_guard.py --root WT` measured by the parent, B = base copy of
  `tools/architecture/` in scratch, C = same copy with `c_shared_parse.patch` applied; both on the SAME root (this
  worktree at base). 5 interleaved pairs, order B,C / C,B alternating, median per arm. Interpreter
  `.venv/Scripts/python.exe`, `PYTHONUTF8=1`.
- **Keep**: median C/B <= 0.85 AND C faster in >= 4/5 pairs AND parity 100 % AND C peak working set <= 1.5x B.
- **Secondary (reported, not gating)**: `ast.parse` call count per arm (in-process, deterministic); peak working set
  per run (Win32 `GetProcessMemoryInfo` in the child).
- **Parity (exact)**: (1) exit code + stdout SHA-256 identical B vs C in every run; (2) known-bad control: untracked
  `jobs/ZZ259/copy.py` (a UDIM tile copy) in the worktree -> both arms exit 1 with identical stdout naming it,
  removed afterwards; (3) staleness witness: inside `shared_parse()`, two different sources under one `rel` give two
  different trees, and the memo is empty after the context; (4) `tests/test_duplicate_status_1424.py`,
  `tests/test_architecture_map_1359.py`, `tests/test_call_chains_path_join_2024.py`,
  `tests/test_duplicate_guard_walk_memo.py` pass with C applied.
- **Mutant K (the witness must catch it)**: memo keyed by `rel` only -> witness (3) FAILS.
- **Confirm-vs-new budget**: one candidate (C) and one mutant (K); no second candidate in this round.
- **Fixture**: the whole base tree (1 069 scanned files); untouched inputs: none (every file is parsed in both arms).
- **Stop rule**: one series of 5 pairs (~15 min loaded); if it cannot finish within 60 min, `inconclusive` with the
  next command. A budget stop is not a hypothesis result.
- **Forbidden**: deselecting or editing tests, weakening any guard rule, editing delivered jobs, touching other
  cards' files, caching across processes or across `main()` calls, keeping on a loaded-host overrun.

## Replay

```
PYTHONUTF8=1 .venv/Scripts/python.exe docs/research/autoresearch-guard-shared-parse/run.py --out OUT.json
```

## Round log

### R259-1 (2026-12-10, loaded host: other lanes running) — REFUTED, REJECT

Harness fix before any timing: the first launch crashed in the child at `GetProcessMemoryInfo` (missing ctypes
`argtypes`, commit `26bc148ca`); no measurement existed, the series was then run once, unchanged otherwise.
Receipt `autoresearch-guard-shared-parse/r259_result.json` (patch SHA-256 `7c41e4e3…afda`, head `26bc148ca`).

| | B (base) | C (shared parse) |
|---|---|---|
| walls, s (pairs BC,CB,BC,CB,BC) | 64.4, 67.3, 83.8, 78.0, 91.3 | 64.3, 72.8, 70.3, 87.1, 70.3 |
| median, s | 78.009 | 70.295 |
| C/B | | **0.901** (gate <= 0.85: FAIL) |
| C faster | | 3/5 (gate >= 4/5: FAIL) |
| `ast.parse` calls | 1 864 | 1 069 (as predicted) |
| peak working set, MB (median) | 48.4 | **775.8** (16x; gate <= 1.5x: FAIL) |

Parity: exit code identical in all 5 pairs + the count run (clean runs print nothing: stdout is empty in both arms,
so clean parity is exit code only); known-bad `jobs/ZZ259/copy.py`: both exit 1, identical stdout naming ZZ259
(SHA-256 `78c7be72…c8c3`), file removed. Witness: C re-parses changed bytes, reuses identical ones, empty after the
block; mutant K (key = rel) caught (`fresh_on_change` false). Affected tests with C applied: 326 passed.

Reading: the re-parse share is real (795 calls removed) but the wall gain is at most ~10 % on a loaded host and not
stable, while holding all 1 069 trees costs ~730 MB per process (x7 full scans per `repo_guards.sh` incl. 4 xdist
workers). Not measured: whether cyclic-GC traversal of the retained trees eats the parse saving (plausible, the
single count run was slower in C: 62.4 vs 46.9 s). Hypothesis H259 **refuted** at the frozen gates; no code kept.

Next (unmeasured): (1) reuse a tree only while hot - compute `scan` findings and `call_chains.edges` of a file from
the same parse in one pass, then drop it (no retention, needs `load_live` to accept precomputed edges);
(2) `gc.freeze()`/raised gen2 threshold around the scan, measured as its own candidate with peak memory;
(3) the test-side lever is larger: 6 full real-repo runs inside the guard tests (31-57 s each).
