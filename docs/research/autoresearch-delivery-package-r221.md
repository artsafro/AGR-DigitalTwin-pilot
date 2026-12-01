# R221 — corpus census of archive-basename failures + report-only preflight (OBSERVE)

Russian summary for Artem: see «Итог» at the end (filled after the measurement).

## Frozen contract (written and committed before any validator run)

Readiness `2026-12-01_0052`, blocker 3 (delivery package passes the official checks without Artem). Continues
#220 next (1): «measure a report-only `package_core` basename preflight on additional packages». Production
code pinned at `088660c913fbf5d24bbaf6d3cec950a81a90c739` (origin/main). No product change, no edits to
delivered packages (originals on Drive are only read), no weakened checks/tolerances, no Max/SINTEZ/xView.
Sokolniki held out (#2001 open; 3 Sokolniki ZIPs excluded by path filter). #2162/#2165 own other checker defects;
V004 inter-piece (#44) and Moskovsky markings wait for Artem and are not touched.

**Corpus (frozen):** every ZIP > 100 kB under `G:/Мой диск/AGR-evidence` whose basename matches
`^(SM_|[0-9]{4}_)…\.zip$`, path not containing `sokol` (case-insensitive): 142 paths (`corpus.txt`,
SHA-256 `22dc64b7…7239`), folded by (SHA-256, basename) into **89 fixtures** (53 duplicate paths). Includes
accepted deliveries (KPP1 #1609 v004, TEC26 FINAL, Moskovsky `0000_MoskovskySosh1200`, Staropetrovsky
`0205_ProezdStaropetrovskyi_ZU_7_A`, Vatutino) and known-bad checker-mutation controls (#1261 corpus).
Accepted/rejected status is not re-labelled here; the census only measures name binding.

**Preflight P (frozen, `preflight.py` SHA-256 `6079acd0…92f3`):** reads member names only. VPM: archive stem
must equal the unique main FBX stem, every `_Light` FBX and every `T_{Address}` texture address. NPM: unique
stem of `*_Ground.fbx` ∪ `*_NN.fbx` parts. Classes `clean` / `candidate` (exactly one valid canonical stem C ≠
stem) / `refuse` (ambiguous). Grammar imported from the validator (`VPM_ARCHIVE`, `NPM_ARCHIVE`, `VPM_NAME`).
Predictions frozen in `predictions.json` (SHA-256 `5ccc5392…c991`): **87 clean, 2 candidate, 0 refuse** —
candidates `tec26-oks/AC06/build-v014/SM_Prg_1-VPM.zip` → `SM_Prg_1` (the #220 witness) and
`tec26-oks/AC06/build-v014/0000_Prg_1-NPM.zip` → `0000_Prg_1` (new, NPM).

**Name-dependent findings (oracle):** VPM `V001 main FBX`, `V001 FBX set`, `V007 texture address`; NPM `V012
FBX names` and `V001 Ground FBX` only when a `*_Ground.fbx` member exists (a Ground-less OKS package fails
`Ground FBX` regardless of name — not name-dependent).

**Measurement:** official `uv run --offline --locked agr validate ZIP --profile {vpm|npm} --json`
(archive-level, no `--scene`: name binding is archive-level; scene stages stay `not_run` and are **not
measured**), 3 rounds, each run in a fresh directory holding a hardlink of the pinned fixture bytes under the
arm's name (no sidecars, no master). ZIP SHA-256 re-checked after every run (max stored-vertex move 0 m by
byte identity). Score M1 = count of V001–V007 stages with literal `fail`, median of 3.

| Arm | Fixtures | Expected |
|---|---|---|
| orig | all 89 | — (census) |
| canon | 2 candidates | name-dependent fails orig > 0 → canon 0; paired M1 delta ≤ 0 each round; VPM AC06 −1 (replicates #220) |
| inject `<stem>-X` | first clean VPM and first clean NPM by SHA-256 (frozen rule: `SM_Vatutino_Ground` mutation-corpus copy, `0000_Kpp_1` site-v003) | P predicts candidate; name-dependent fails 0 → > 0; paired delta ≥ 0 |
| restore | same 2 | full stage/finding signature equal to orig in every round |

**H221:** P is exact on the corpus — every `candidate` has name-dependent failures on orig (TP), every `clean`
has none (no FN), and the canonical copy removes all of them. Secondary census number: how many of the 89
fixtures' failed V001–V007 stages are name-caused (M1 sum orig vs canonical).
Refuted if any FN or FP, or a canonical copy adds a new failed stage. Instability (signatures differing across
rounds) is reported per fixture, not averaged away.

**Budget / stop rule:** ≈ 285 official invocations; hard cap 1 800 s wall for the series (measured ~3 s/run in the
probe). If round 1 projects > 1 800 s the series stops `inconclusive` and the resume command is published
(`run.py validate` is resumable from `runs.jsonl`). No shortened median, no threshold tuning, one candidate rule.

**Not measured by design:** acceptance-sheet pixels (no bytes change; any rename is a copy), scene stages
(V003/V004/V005/V006 geometry), SINTEZ, transfer to Sokolniki.

Replay (host with Drive `G:` and the locked venv):
```
uv run --offline --locked python docs/research/autoresearch-delivery-package-r221/run.py inventory OUT docs/research/autoresearch-delivery-package-r221/corpus.txt
uv run --offline --locked python docs/research/autoresearch-delivery-package-r221/run.py validate OUT
uv run --offline --locked python docs/research/autoresearch-delivery-package-r221/run.py summarise OUT
```
`inventory` re-hashes every input; `predictions.json` must reproduce byte-for-byte (full-manifest hash preflight).
