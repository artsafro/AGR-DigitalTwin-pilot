# R228 — VPM whole-UDIM-set loss and exact recovery (OBSERVE)

## Frozen contract

Readiness `2026-12-01_0453`, blocker 3. Continue R224's real-archive omission/recovery experiment: V007 groups present names, so removing all three files for an occupied terminal tile may evade archive validation even though removing just Diffuse triggers it. R227 owns the triangulation census; #2162, #2165, #2169 and #2170 are out of scope. #2001 is open; no Sokolniki access. The R221-bound Moskovsky and Staropetrovsky archives are NPM, not transfer fixtures for this external VPM-map hypothesis.

Primary metric: number of official stages V001–V007 with literal `fail`, per-arm median of three fresh official `agr validate ZIP --profile vpm --json` processes and three independent `--scene` processes. `pass`, `review`, `not_run` and not applicable stay separate. Retain V008/V009 findings as coverage diagnostics, not in the primary metric. Unchanged validator, tolerance and tooling at `088660c913fbf5d24bbaf6d3cec950a81a90c739`. R224 helper blob and accepted/rejected delivery sources and label SHA-256 are pinned by the replay driver; all candidate ZIP and member hashes are sealed before the first validation call. No adjacent sidecar/master; compare clean/restore full stage signatures ignoring only ZIP size.

| Arm | Frozen change vs clean | Expected consequence |
| --- | --- | --- |
| clean | 0, baseline only | Preserve historical states, including accepted reviews |
| partial-tail | Remove exactly Diffuse at slot 1, last tile: 1008 accepted D382, 1007 SINTEZ-rejected v002 | V007 `map set` fails on both fixtures, exactly +1 in primary metric vs clean |
| whole-tail | Remove exactly Diffuse/ERM/Normal at that same slot/tile | No V007 `map set` or V008 archive sequence failure for the removed tail; if still used, native V009 coverage must report the missing Diffuse |
| whole-interior | Remove exactly Diffuse/ERM/Normal at slot 1 tile 1004 on each fixture | No V007 `map set` for 1004; V008 archive sequence fails (positive whole-set gap control) |
| restored | Add exactly the three original member bodies back to the whole-tail survivor inventory; 0 changes vs clean | Every full stage/finding signature returns to clean except ZIP size; exact FBX identity gives maximum stored vertex displacement 0 m |

H228 (package-fix sufficiency): exact tail recovery reduces native V001–V007 failed-stage count by exactly one on both fixtures in each pair and preserves clean parity. Any measured mismatch refutes H228; missing required native validation or failed positive controls leave it inconclusive. Whole-tail archive blindness and native coverage results are separate diagnostics; occupied status is supported only if native V009 identifies the tile. Evidence of a lost file is not authority to guess its bytes. No regeneration, cross-revision substitutions or product changes. Do not recommend adoption without exact authenticated package inventory, a naturally incomplete delivery replay and approved same-camera acceptance-sheet pixel diff ≤0.5%; signed-sheet pixels are not measured in this round.

Budget: one confirmation series (no new candidate), maximum 120 s archive and 450 s native. After the first clean/partial pair in each mode gate the remaining 28 calls on the pair estimate and remaining wall time; no shortened series or partial median. Hard timeout per process no larger than remaining budget, and any early stop is explicitly inconclusive for that mode. Full suite deferred to merge batch (rule 68). No production/DCC session changes, no Max, SINTEZ/xView, customer writes, validators or tolerance edits. All physical ZIP mutations are disposable task-local copies.

Replay from the sealed branch with Drive inputs and locked project environment (`--scene` requires installed Blender, so replay is host-limited):

```sh
uv run --offline --locked python docs/research/autoresearch-delivery-package-r228/run.py NEW_ARCHIVE_OUTPUT
uv run --offline --locked python docs/research/autoresearch-delivery-package-r228/run.py NEW_NATIVE_OUTPUT --scene
```
