# R230 — Can moving a non-delivery manifest out of a ZIP clear V001? (OBSERVE)

## Results — H230 refuted; no product change or PR

**Итог.** Вынос известного `manifest.json` не уменьшил число падающих V001–V007 ни в одном из двух реальных архивов Truba: **1 → 1** во всех трёх повторах. В VPM по-прежнему не было GeoJSON; в NPM остались лишние PNG и недостаточный состав FBX. В искусственном контроле KPP1 v002 лишний файл давал **0 → 1 → 0** при добавлении и удалении, но отсутствие `fail` не означало прохождение V001. Отдельный шаг исправления пакета не рекомендован.

| Mode | Fixture | Original → injected (if applicable) → separated, median of 3 | Paired separated−before deltas [range] | Remaining V001 reason |
|---|---|---|---|---|
| Archive | Truba NPM | 1 → 1 | 0,0,0 [0,0] | `FBX count` and `foreign files` (24 external PNGs); official report lists only the first 5, unchanged. Manifest removal verified from member bytes, not by the truncated list. |
| Archive | Truba VPM | 1 → 1 | 0,0,0 [0,0] | `GeoJSON`; `foreign files` disappears. |
| Archive + scene, independently | KPP1 v004 accepted | 1 → 1 → 1 | 0,0,0 [0,0] in each | `GeoJSON`; both negatives refused; both archive negative arms score 1, with `flat archive` also present on the nested arm. |
| Archive + scene, independently | KPP1 v002 historically rejected | 0 → 1 → 0 | −1,−1,−1 [−1,−1] in each | None with status `fail`; clean/separated V001 is `not_run`, not `pass`. |
| Archive | Moskovsky NPM | 1 → 1 → 1 | 0,0,0 [0,0] | `FBX count`; this retained ZIP contains one FBX. |
| Archive | Staropetrovsky NPM | 1 → 1 → 1 | 0,0,0 [0,0] | `FBX count`; this retained ZIP contains one FBX. |

54 archive and 18 native reports, three stable rounds, exact clean/separated finding and stage parity on all four injected lineages (ZIP size text excluded). Each injected arm added one member, each separated arm removed one; pre-existing clean controls were not modified. Every retained member, including FBX, remained byte-identical (max stored vertex move 0 m). The official failed-stage KPI does not rank the historical rejection worse than the accepted exception: do not use this run as a quality ranking. Signed-sheet pixels, NPM/Truba native, MSK-77, and Sokolniki not measured. No validator change, no retained package output.

Measurement at `8407269b88a8acc715cc9ef25277468da2b95dd8`: 333.314 s from inventory write to last saved report fact. The first driver exited 1 after all 72 reports: scorer incorrectly asserted absence of *all* `foreign files` findings in Truba NPM. Two scoring regressions failed before correction. Regraded the same 72 raw reports against their saved facts, retaining the unfulfilled secondary prediction; no validators rerun for the regrade, no stability claimed from rescoring. The frozen metric and thresholds are unchanged.

Evidence: `G:/Мой диск/AGR-evidence/230-v001-manifest-separation/`; 224 verified files sealed by `SHA256SUMS.txt` SHA-256 `fa527247822af05260630ba249468a6a5e3616e460c2240c52bcbf63c575b009`; `result.json` SHA-256 `bc745c6a1173691bfaa0017bcc7b28f7e320163725222f498505695ddead380a`. Full stage vectors, raw reports, member hashes and exact quarantined metadata are there. Replay via the command above (Drive/Windows/Blender limited); requires a new output root.

**Recommendation.** Treat non-delivery metadata as a preflight diagnostic in the existing packaging flow, not a shared repair command. V001 composition still needs the authorized deliverables: GeoJSON for VPM and the site Ground plus required OKS operands for NPM. Do not create missing metadata or remove additional files based on this result. Continue #2171 for the separately measured gain; for the next non-overlapping study, calibrate R229's baked-scale gap against an independent drawing dimension before proposing a report-only size check.

## Frozen contract

Readiness `2026-12-01_0453`, blocker 3. Continue #221's archive census and #224's fresh paired CLI procedure, not #227/#2171's triangulation. #2162, #2165, #2169, #2170, #2172 and #2173 are owned; inter-piece repair and Ground/MSK-77 are out of scope. #2001 is open: no Sokolniki inputs. Validator/standards base `8f3b88dc7e547f93d030a4c5a6c6214c43abc00b`; use locked uv, no Max/SINTEZ/xView, validator/tolerance changes, accepted writes, new production code or data invention.

**H230 (natural reach):** separating a known root `manifest.json` is enough to lower the official V001–V007 failure count by one on at least one of the two real Truba packaging-stage ZIPs with this extra member in the #221 corpus. If both report the target finding and both retain V001 failures, H230 is refuted, even if the injected calibration works. Neither Truba ZIP is assumed accepted. One metric: count of literal `fail` stages V001–V007, per arm median of 3 fresh CLI runs, with all three paired deltas and their range; `review`, `not_run`, missing profile stages and runs without reports are not passes. Report archive and scene series separately. Stop after one candidate and one three-round confirmation series; no second candidate. Hard measurement cap 540 seconds including controls, with a single first pair to check remaining budget; a budget stop is inconclusive, never a shortened median.

**Variant and fixtures.** Exact root member `manifest.json`, with the SHA-256 predeclared for that arm. Copy the exact bytes into a separate quarantined file; verify source ZIP hash, complete survivor names and decoded per-member hashes, and refuse changed, absent, ambiguous, nested or unknown-manifest matches. No general extension-based deletion, flattening, GeoJSON removal, arbitrary rename, or reuse of adjacent delivery evidence without rebinding. Candidate is an experimental replay rule, not approval to remove metadata from a release. Paths relative to `G:/Мой диск/AGR-evidence/`:

| ID | Scope | Path | ZIP SHA-256 |
|---|---|---|---|
| Tn | historical NPM package build, not canonical NPM basename | `560-tec26-oks3-truba/package-npm/SM_Truba_1_003_Main.zip` | `4a6e3a5db75b13486f1522b79ffeb32e695d1be5c3d46c1f3f3285544871749b` |
| Tv | historical VPM package build | `560-tec26-oks3-truba/package-vpm/SM_Truba_1.zip` | `2fe0dce55046baddce37fd64f9d11bc34a59d5a051ee4c7410266e84a358efa0` |
| A | D382 accepted KPP1 VPM (exception remains separate) | `1609-kpp1-package-v004/draft-b25-r1/vpm/SM_Kpp_1.zip` | `d84d1df0adc2b80e35bc5c5eaecc47ea9fb5ec95553ac3756635848b12ce1bf9` |
| R | prior KPP1 VPM rejected in saved SINTEZ result, not a new SINTEZ run | `1278-kpp1-package/sintez-v002/SM_Kpp_1.zip` | `3f4876addc766993fee18b8050518df4d7fb1241a9724bbe7986020c3193129b` |
| M | Moskovsky site NPM retained v001 | `1979-moskovsky-sosh1200/outputs/site-npm-v001/0000_MoskovskySosh1200.zip` | `ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d` |
| S | Staropetrovsky retained final NPM | `214-flora-opacity-recovery/star/final_2026-11-20/NPM/0205_ProezdStaropetrovskyi_ZU_7_A.zip` | `5cbf2d884a079c2a497ba52334c00dec00fd53b185cd72e9ec66b40f2b43a46f` |

Natural member SHA-256: Tn `08a6f3eeb800d0acfc9ef46618b878570eac1232d4b3814aeec76a3c95355e5d`, Tv `fd939ffa6196b0b424f78b7fd88fdd5fcdf846ee33421c5053033f6233fef24a`. R historical label from #224: `1278-kpp1-package/sintez-v002/agr_check.json`, SHA-256 `83038546c75116525df0eee6dfc12eb96bec2763a39dc8477303bb0a555ef20f`.

| Fixtures | Arms and predeclared bounds |
|---|---|
| Tn/Tv | Original → separated. Target V001 `foreign files` fail disappears on both; paired delta each in {−1, 0}. Keep remaining findings/statuses, except aggregate V001 and archive size observation. |
| A/R/M/S | Clean → inject one exact flat root `manifest.json` with bytes `{"r230":"diagnostic sidecar control"}\n` → separate. Clean no target, injected target fail, separated full clean parity apart from archive size. Delta injected minus clean in {0,+1} (exact +1 if clean V001 passes); separated minus injected its exact negative. Active on accepted and rejected lineages, not a claim that R is officially worse than A without the injection. Clean rule no-op = `not_exercised`. |
| A only | Wrong-content flat `manifest.json` (`{"r230":"wrong content"}\n`) and matching content under `nested/manifest.json`: both must refuse with no separated ZIP, retain `foreign files` and add exactly one failed stage vs clean if V001 initially passes. Neither may be silently accepted. |

**Replay / parity.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r230/run.py NEW_OUT`. Each arm in its own directory under the exact original basename, no external build/export/delivery/packer sidecars, no master, no `--npm-require-ucx-geojson` (default regulatory profile only). Run `uv run --offline --locked agr validate ZIP --profile PROFILE --json` for all 18 arms (three rounds, 54 invocations); also run with `--scene` for A and R clean/injected/separated (18 invocations). Pre/post source and arm hashes, quarantine content, complete member inventory, unchanged source and signed labels; full finding parity except `V001 foreign files` and archive-size text, other stages unchanged. Exact FBX byte parity bounds stored vertex movement to 0 m on all exercised arms; this is not a measured acceptance-sheet pixel comparison. Signed-sheet pixels (required ≤0.5% to retain a product change), NPM/Truba native readback, survey binding, other unevaluated checks and real rejected-vs-accepted ranking beyond these controls are not measured. Keep no production change even if H230 confirms. Readable evidence plus runner and exact fixture hashes required; Drive/Windows/Blender replay limited.
