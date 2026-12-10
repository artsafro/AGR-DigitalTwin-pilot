# Autoresearch #256: `repo_guards.sh` wall time — overlap duplicate_guard with the guard tests (OBSERVE)

**Кратко (по-русски):** каждая карточка по правилу 68 запускает `repo_guards.sh`. Сейчас скрипт сначала
последовательно выполняет `duplicate_guard.py` (~29 с), а уже после него — guard-тесты (`pytest -n 4`, ~95 с).
Гипотеза H256: если запустить `duplicate_guard.py` в фоне одновременно с pytest и вывести результаты в прежнем
порядке, проверки, их вывод и код возврата не изменятся, а общее время сократится не меньше чем на 20 %.
Это режим OBSERVE: скрипт в `hermes_kanban/scripts` не меняется, на выходе рекомендация с замером.
Результаты — в разделе «Round log» ниже.

## Why this target

- Owner check (2026-12-10): Moskovsky V001/V003/V004 parked (D447, Artem 2026-12-08), V006 with #2295/#2303/#2304,
  native checks #2191, cold-entry tokens with epic #2328 (#2343), readiness blockers owned (#2293, #2333).
  No open issue or autoresearch card owns `repo_guards.sh` wall time. Backlog #11 (2026-11-20) asked for a fresh
  e2e `repo_guards.sh` critical-path view after #1708; nobody ran it.
- Every card pays this cost before every review request (rule 68 addendum), so the saving compounds across the board.

## Frozen contract (written before any measurement)

- Revision: worktree at `412ae6b58e9096296af21f569ac9acaa8226a96a` (branch `research/autoresearch-standing-256`).
- Baseline B: `C:/Users/artsafro/hermes_kanban/scripts/repo_guards.sh`, SHA-256
  `c791229cdcae402aeb0b68f82d1dff039476e69c421cf4906fe829e199044f36`, byte copy in
  `autoresearch-repo-guards-overlap-r256/baseline_repo_guards.sh`.
- Candidate C: `autoresearch-repo-guards-overlap-r256/candidate_repo_guards.sh` — same commands, same test list,
  same `-n 4`; only `duplicate_guard.py` runs in the background during pytest; `wait` collects its exit code;
  sections are printed after both finish, in the baseline order.
- Metric: end-to-end wall seconds of `bash <script>` from the worktree root. Median of 3 per variant.
- Samples: one untimed warm-up of B (uv venv already built), then pairs B,C / C,B / B,C in ONE driver process
  (`run.py`), so load from parallel board lanes hits both variants alike. All six times are reported.
- Keep threshold: median C <= 0.80 x median B AND every pair C < B AND parity below in all six runs.
- Parity (all six runs): exit code 0, last line `repo_guards: GREEN`, stdout identical after masking only
  the pytest duration (`in N.NNs (H:MM:SS)`), same `747 passed`.
- Known-bad control (both variants, once each): an untracked `jobs/ZZ256/scripts/new_udim.py` containing
  `t = 1001 + u + 10 * v` (a new udim-tile copy). Expected: exit 1, `repo_guards: RED`, the
  `NEW COPY [udim-tile] jobs/ZZ256/scripts/new_udim.py:1` line printed, and identical masked stdout in B and C.
  The file is deleted right after the control; `git status --porcelain` must be empty afterwards.
- Collateral: CPU work is the same commands; only concurrency changes (+1 process next to 4 xdist workers on a
  32-thread host). Reported, not a keep criterion.
- Stop rule: one round (this candidate only); budget 30 minutes of measurement. Over budget = `inconclusive` with the
  exact replay command; never a shortened series.
- Forbidden: deselecting or skipping tests, changing `-n`, removing the standalone duplicate_guard step, caching
  across processes or commits, editing `hermes_kanban/scripts/repo_guards.sh`, touching delivered packages or other
  cards' files.
- Replay: `PYTHONUTF8=1 python docs/research/autoresearch-repo-guards-overlap-r256/run.py <out.json>` from the
  worktree root (pairs + control, ~15 min).

## Round log

Measured head `fc724df3e2c950368c3e66eca9e5b4e63065f672` = `412ae6b5` + this contract, harness and its four
ownership rows in `docs/architecture/README.md` (no product, test or guard code changed). Candidate script SHA-256
`28aebbb33df3213acdfeead0c5b0dbc48491a23714e65e740b4e4dee976bf752`. Host load: two other standing autoresearch lanes
(#255, #257) ran at the same time, so absolute seconds are loaded, not idle numbers; the comparison is paired.

Repair before the series (attempt 1, not a measurement): the first B run was `RED` — `test_real_docs_ownership_guard`
flagged the four new research files without ownership rows. Fixed by adding the rows (r249 pattern), then
`search_noise.py --check-docs` → 0 problems; the series was restarted from a clean tree.

| Pair | B wall, s (pytest part) | C wall, s (pytest part) | C − B, s | C faster |
|---|---:|---:|---:|---|
| 1 (B,C) | 193.336 (144.14) | 158.644 (156.45) | −34.7 | yes |
| 2 (C,B) | 170.191 (114.16) | 173.260 (170.68) | +3.1 | **no** |
| 3 (B,C) | 186.996 (160.91) | 140.416 (137.96) | −46.6 | yes |
| **median** | **186.996** | **158.644** | ratio **0.848** | 2/3 |

- Warm-up B 132.38 s (untimed for the metric).
- Parity: all six runs exit 0, `repo_guards: GREEN`, `747 passed`, masked stdout identical (one SHA-256).
- Known-bad control: B 103.4 s and C 78.7 s, both exit 1, `repo_guards: RED`, the
  `NEW COPY [udim-tile] jobs/ZZ256/scripts/new_udim.py:1` line printed, identical masked stdout; `jobs/` clean after.
- What the series shows: in B the serial duplicate_guard step costs 26–56 s (wall − pytest part); in C the wall is
  pytest + ~2.5 s, so the step is fully hidden, but pytest itself ran 1–56 s slower next to it on this loaded host.
  Net gain 15 % median, one pair slower.

**Verdict: REJECT at the frozen threshold (0.848 > 0.80, 2/3 pairs). H256 refuted under load; idle-slot effect not
measured.** Nothing is retained; `hermes_kanban/scripts/repo_guards.sh` is unchanged.

Evidence (outside git): `G:/Мой диск/AGR-evidence/256-repo-guards-overlap/` — `r256_result.json`
SHA-256 `4916747249d52ff3398a72482dd31eff5235ce647d56b0072abe0a4d16bba99f`, `r256_log.txt`
`9c63ec3384c1e5a2e86145985b9f6036d0da54306c77b5ea49e7427020d9c661`, `SHA256SUMS.txt`.

Next (not run): (1) the same pairs on an idle night slot (no other suite or lane) — only then can overlap be judged
on its own; (2) the redundant work is the larger lever: `repo_guards.sh` runs `duplicate_guard.py` standalone and
`test_guard_fresh_process_cli` runs the identical command again, plus `guard.main([])` in-process — three full scans
of the same tree per call; a proposal must keep one fresh-process scan and prove identical verdicts on the known-bad
control.
