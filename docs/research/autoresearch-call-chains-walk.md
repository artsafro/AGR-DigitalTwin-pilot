# Autoresearch #258 — one AST pass per file in `call_chains.edges` (OBSERVE)

Card: standing autoresearch #258 (kanban t_4955bc70). Branch `research/autoresearch-standing-258`.
Base (frozen): `40bd77b551d9297cf245cd90c264d3fa256dce0a`
(`tools/architecture/call_chains.py` SHA-256 `c866316a4b6104e789bfa9603408ba5d7e9338f96f81263b9a5c4d1ee40ee857`,
`tools/architecture/duplicate_guard.py` SHA-256 `194e0e640afa70e44c4c2f94633b7447445fb317b0be593608ce0444f23c5696`;
neither changed on `origin/main` up to `16f4a4376`).

## Why this target

Moskovsky v001 stays parked (D447, Artem 2026-12-08); the UCX night topic is closed by D451. Rule 68 makes every
card pay `repo_guards.sh`, and the merge batch pays the same scans. Readback at the base (2026-12-10, loaded host):
fresh-process `duplicate_guard.py` 19.8 s, of which `live_chains` (= `call_chains.load_live`) 9.41 s
(530 roots, 687 reached files). `call_chains` walks every tree **three times** with stdlib `ast.walk`
(`edges`, `_single_bindings`, `_path_join_edges`, 2 061 calls for 687 files; the `#2024` path fold added the two later
walks after standing #2 measured "one walk per file"). The scan side already uses the memoised `_walk`
(repo-guards R1, merged). Owners checked: no open PR or issue on `call_chains` / `duplicate_guard` / `repo_guards`;
standing #2 (t_05244ff2) measured a different lever (import-resolution memo, refuted); #255b/#256 measured the
Blender scan and overlap (refuted). Backlog lines "R2 call_chains.edges walk" (standing #1/#9/#11) are unmeasured.

## Hypothesis H258

C1: compute the BFS node list of a file once in `edges` (same nodes, same order as `ast.walk`, the inlined walk of
`duplicate_guard._walk`) and pass it to `_single_bindings` and `_path_join_edges` (optional `nodes=` argument; called
without it they compute it themselves). No other change: same resolution rules, same `is_file` probes, same output.
Expected direction: `load_live` time down; CLI time down by the same absolute amount.

## Metric and protocol (frozen before any change)

- **M (primary)**: in-process wall of `call_chains.load_live(ROOT)` on the frozen worktree tree, baseline module
  (`git show BASE:tools/architecture/call_chains.py`) vs candidate module, both imported from scratch copies and run on
  the SAME root. 5 interleaved pairs (B,C,C,B,B,C,C,B,B,C), median per arm. A fresh process per run.
- **M2 (secondary, reported)**: fresh-process `duplicate_guard.py` CLI wall, baseline vs candidate module, same root,
  5 interleaved pairs, median per arm (the scan half is unchanged; noise ~2x on this host, #255b).
- **Keep**: M median C/B <= 0.75 AND C faster in >= 4/5 pairs AND parity 100 %. M2 is reported, not gating.
- **Parity (exact)**: (1) `load_live` output `(roots, chains)` identical on the repo; (2) `edges(root, rel)` identical
  for every `*.py` under `src tools jobs adapters tests scripts` (every file that parses; a file that fails to parse
  must fail in both); (3) CLI stdout + exit code identical; (4) `tests/test_call_chains_path_join_2024.py`,
  `tests/test_duplicate_status_1424.py`, `tests/test_architecture_map_1359.py` pass on the candidate.
- **Known-bad control / positive trigger**: a mutant candidate whose node list drops `ast.Constant` nodes must FAIL
  parity (proves the shared list is on the path for `.py` string edges); a synthetic repo where a live tool imports
  a job script must give the job a chain in both arms (`chain_detected` both true).
- **Representative fixture**: the base tree itself (frozen sha above); not_exercised inputs: none (all `*.py`).
- **Stop rule**: one variant (C1), one series. Budget 25 min of measurement; if the series cannot finish, publish
  `inconclusive` with the exact replay command. No second variant in this card.
- **Forbidden**: changing resolution rules or fail-closed behaviour, deselecting tests, touching
  `duplicate_guard.py` rules, editing delivered packages, using a profiler run as the measurement.

## Replay

`PYTHONUTF8=1 .venv/Scripts/python.exe docs/research/autoresearch-call-chains-walk/run.py --base 40bd77b551d9297cf245cd90c264d3fa256dce0a --out OUT.json`
(run from the worktree root; it writes the baseline module copy under the OUT folder).

## Round log

### R258 C1 — 2026-12-10 06:27–06:35, host loaded (pairs 1–2 overlapped this card's own 322-test pytest run)

Итог (по-русски): гипотеза H258 **опровергнута по замороженному порогу**, код не сохраняется. Один общий
обход AST на файл в `call_chains` ускоряет `load_live` с 10,51 до 7,99 с (медианы, C/B **0,760** при пороге ≤ 0,75),
5/5 пар быстрее; CLI `duplicate_guard` 22,48 → 19,05 с (0,848, справочно). Паритет точный: граф и рёбра всех
1 953 файлов совпали байт в байт, мутант без `ast.Constant` пойман, синтетическая цепочка найдена в обеих ветках.
Эффект настоящий, но меньше порога, а две первые пары шли под нагрузкой — нужен повтор на свободном слоте с новым
предрегистрированным контрактом (не пересчёт этой серии).

| Arm | M `load_live` s (5 runs, interleaved BCCBBCCBBC) | median | M2 CLI s | median |
|---|---|---|---|---|
| B (base `c866316a…e857`) | 10.322, 10.925, 11.793, 10.428, 10.512 | **10.512** | 23.96, 24.08, 21.96, 22.48, 21.07 | 22.477 |
| C1 (`eccb26ea…85d8`) | 7.196, 8.452, 8.409, 7.991, 7.108 | **7.991** | 21.28, 19.01, 19.05, 20.89, 18.74 | 19.052 |
| ratio C/B | pairs C faster 5/5 | **0.760** (gate <= 0.75: FAIL) | pairs 5/5 | 0.848 (reported) |

- Parity (exact): `load_live` + `edges` of all 1 953 `*.py` under src/tools/jobs/adapters/tests/scripts, dump SHA-256
  B = C = `7ac0ffb25b597f9d585ebe70fa049ff925db505f8df28d2664eb2190775d09d0`; known-bad mutant K
  (`99e16d52…bc45`, drops `ast.Constant` from the node list) = `c826a23b…15d8` (differs, caught). Synthetic live tool
  -> job script: chain detected B true / C true / K false (K loses the `'jobs/J/run.py'` string edge).
- CLI: exit 0 in all 10 runs, stdout empty in both arms (SHA `e3b0c442…b855`) - stdout parity is **not measured**
  beyond exit code (green guard prints nothing). Tests on C1: `test_call_chains_path_join_2024`,
  `test_duplicate_status_1424`, `test_architecture_map_1359` 322 passed.
- Hypothesis H258: **refuted** at the frozen keep threshold (0.760 > 0.75); direction confirmed (5/5 pairs).
  Review readiness: OBSERVE result, no production code retained. Candidate kept as `c1_call_chains.patch`.
- Receipt: `r258_result.json` (SHA-256 `80896067d07157319b912b94672b8791d68f475ea1365ad03cfd63de35f4c486`),
  `r258_log.txt`; dumps + patch + SHA256SUMS on `G:/Мой диск/AGR-evidence/258-call-chains-walk/`.
- Replay of the exact variant: `git apply docs/research/autoresearch-call-chains-walk/c1_call_chains.patch`, run the
  Replay command above, then `git checkout tools/architecture/call_chains.py`.
- Full suite: deferred to merge batch (rule 68). Affected tests: `uv run pytest -q -n 4 tests/test_call_chains_path_join_2024.py
  tests/test_duplicate_status_1424.py tests/test_architecture_map_1359.py` on C1 = 322 passed; on head (code reverted)
  `bash repo_guards.sh` GREEN, 750 passed; `tests/test_search_noise_1614.py` 126 passed.

Next (not run): (1) the same series on an idle slot under a new pre-registered contract (one pair takes ~40 s);
(2) R3 - one parse per file shared by `scan` and `call_chains` (1 856 `compile` calls; ~690 files parsed twice);
(3) combined C1 + R3 judged on the `repo_guards.sh` wall with interleaved pairs.
