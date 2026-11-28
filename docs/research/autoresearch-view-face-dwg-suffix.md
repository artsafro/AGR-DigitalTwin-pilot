# Autoresearch #180 — corroborating Revit DWG view suffixes (OBSERVE)

## Кратко для Артёма

**H180 опровергнута.** На КПП1 имя вида из Revit-блока дало 48/50 верных направлений (2 отказа на пустых
обрезках), но приняло все пять подменённых имён. Обязательное подтверждение по геометрии плана отсеяло все
подмены, однако оставило лишь 1/50 верных ответов. Для `view↔face map sheet` имя блока стоит показывать как
подсказку, а не как разрешение переносить отделку. Плановые символы в этой пробе слишком слабы для обязательного
подтверждения. При отсутствии подтверждённой физической стены и участка — отказ с вопросом, не догадка.

## Frozen contract

`t_54bd43a6`, KPP1 L01/L03 only. #2001 is open; do not access Sokolniki. #2075 owns physical-wall scoring; do not change it. KPP1 has no approved 3D source with preserved Revit ElementIds in #179's inventory, so this round reuses the plan-symbol diagnostic, not a 3D join. L02 is excluded because #179 derives its truth from the very suffix being tested. No claim about PDF, a second album, true untitled fragments, wall/bay identity, or finish transfer.

- **Inputs:** KPP1 L01 DXF SHA-256 `f2b6dda8e93ad7d692efbeed78520bdb2bfd981d078c06a413f64bd687006111`, L03 DXF `72f9397e6d924c0595379464ff70505208730952f94fbcbe13e9751af8910406` (#179 source locations). Use `git show` raw blobs from `f03f0746d31667843dfe0a2803066e5b7f10c7fa:docs/research/autoresearch-view-face-elementid/`: `run.py` SHA-256 `9e120831c76c5dd9652b11e84a9558f65d23482482b68c70914cd1a265a58a72` and `rows_D1.json` SHA-256 `581689763b7621734d4770d44b7ca850ee979fef175935732d4f3a108d5d4760`. Pin `ezdxf==1.4.3` via this branch's `uv.lock`. Refuse mismatches before scoring.
- **Truth and case construction:** use #179 L01 X-range oracle (grid bubble coordinates in `jobs/KPP1/rerun-1209/RUN-LOG.md`, registered plan/model frame), not the individual suffix in a row. Reuse 3000 mm gap clusters, including the split cluster (do not deduplicate into views for the metric), and the 9 existing synthetic crops per cluster. Cluster/crop IDs, exact D1 diagnostics and picks must match #179 D1 row-by-row on all clean cases. Fail closed on absent truth or parity drift. This is calibration of a known naming convention, not independent validation of the project's geographic-name convention.
- **Baseline S:** at least one parsed INSERT, and every INSERT returned by #179's parser must have the same exact project-dictionary direction suffix: `О_АР_Ф_Южный` -> 270, `О_АР_Ф_Северный` -> 90, `О_АР_Ф_Западный` -> 180, `О_АР_Ф_Восточный` -> 0. Else abstain. These are KPP1-specific aliases, not geographic/project-frame assumptions for other albums. No drawn titles read. **Variant C:** S only if unchanged #179 D1 also returns exactly that direction, otherwise abstain. Neither scorer receives X-range truth, labels, or view/crop ID. D1 gets no suffix. Same rows, same crop, unchanged D1 thresholds and candidate directions.
- **Clean and rejected controls:** expected clean S answers on all recognized rows; H180 requires C to keep at least 4/5 correct full clusters and 30/45 correct crops, zero clean wrong, and retain clean `1-4` on which the conjunction must actively pass. `swap`: for each full cluster replace every recognized suffix with the exact valid opposite suffix, leaving all geometry and IDs unchanged. Expect an exercised wrong S answer and no C answer on every changed full cluster. `mirror`: reflect full-view drawing X around its midpoint, leave metadata/plan fixed; expect no C answer on any changed full cluster. `erase`: blank suffixes only, expect both to abstain on every changed full cluster. Count actual per-row suffix/X changes; no-ops `not_exercised`. For swaps, report true non-null disagreements separately from vetoes where D1 was already absent. No user-rejected delivered model exists for this assignment hypothesis; wrong synthetic view identities are the rejection control, not a proxy for package quality.
- **Metric:** correctly answered clean cases / all clean cases, plus abstention rate, wrong count and the full/crop bounds above. KEEP a recommendation only if all bounds and witnesses pass; report answered accuracy separately. Three fresh paired reads from DXF, deterministic full payloads, median and max-minus-min paired wall time (not speedup). One candidate, no threshold tuning and no post-hoc candidate after score; pair one calibrates budget, stop inconclusive on parity failure, timeout or if elapsed + 1.25 × pair-one seconds × remaining pairs exceeds 180 s; only repeated native parses count. No edits to inputs, existing harnesses, tests, package or production code.
- **Replay** from this branch with the #179 remote branch fetched and the two hash-matching DXFs available; output is a new file. `uv run --offline --extra cad python docs/research/autoresearch-view-face-dwg-suffix/run.py --l01 PATH_TO_L01_DXF --l03 PATH_TO_L03_DXF --out NEW_RECEIPT.json`. The runner checks exact dependency and input hashes and records its executing source SHA-256. Research only; no harness or rule is proposed for merge on an unconfirmed result.

## Result — H180 refuted; ready for research review, not adoption

Three completed, fresh DXF parse/scoring pairs: 4.557, 4.789 and 4.728 s (median 4.728 s; spread 0.231 s).
All 50 clean D1 rows per pair matched the historical diagnostics and verdicts exactly. The three 65-row paired payloads
had the same SHA-256 `abe0cf6b47b6e8a30f0457743ce3b3f8ab1199dd57938c383cda2d3b974afd67`.

| Case | S: correct / wrong / abstain | C: correct / wrong / abstain |
|---|---:|---:|
| Clean full clusters | 5 / 0 / 0 | 1 / 0 / 4 |
| Clean synthetic crops | 43 / 0 / 2 | 0 / 0 / 45 |
| Opposite name | 0 / 5 / 0 | 0 / 0 / 5 |
| Mirrored drawing | 0 / 5 / 0 | 0 / 0 / 5 |
| Erased name | 0 / 0 / 5 | 0 / 0 / 5 |

Clean answered accuracy was 48/48 vs 1/1; clean coverage 48/50 vs 1/50, abstention 4% vs 98%. The two S crop
abstentions had zero inserts. The pre-registered `1-4` full control returned 270 in both arms. Swapping its name
moved S to 90 while D1 remained 270 (one actual non-null disagreement); D1 already abstained on the four other
swaps and on every mirrored row. A mirror response is counted as unsafe by the rejection contract, not as a
separately labelled azimuth. All five clusters exercised each injection (per-cluster changed insert counts 212, 154,
88, 21, 60; only the intended field changed). Thus the swap witness was real on this source, but broad independent
corroboration was not. Both clean coverage thresholds failed. No quality comparison with rejected delivered models,
no second-project transfer, no genuine untitled-fragment or physical-wall mapping measurement. Sokolniki stayed held out.

### Evidence and replay

Measured runner commit `5d2c89ca`; runner SHA-256 `1d34020d6271264d71ef00a49a00ee436cf9797efb2cf3bc57bdc12c52950cbb`.
Raw receipt `receipt.json` SHA-256 `d367310bd7738fabada7664dcaa0a9ffd3934857875f9e4afedd5fa779066115`.
Inputs and raw receipt copied and hash-verified on the mounted Drive (cloud sync not measured):
`G:/Мой диск/AGR-evidence/180-view-face-dwg-suffix/`, `SHA256SUMS.txt` SHA-256
`6de567faa99e8f420a29aaf6f666cebdf7666edde9f57ab3593f4c05f8ad6bbd`. Replay requires access to that Drive and the
pilot #179 branch:

```bash
git fetch origin research/autoresearch-standing-179
D='G:/Мой диск/AGR-evidence/180-view-face-dwg-suffix'
uv run --offline --extra cad python docs/research/autoresearch-view-face-dwg-suffix/run.py \
  --l01 "$D/L01.dxf" --l03 "$D/L03.dxf" --out new-receipt.json
```

Next: test a 3D ElementId join on a same-project Revit DWG and IFC/FBX that preserve those IDs; freeze independent
plan/section wall and bay truth on genuine fragments outside Sokolniki; transfer to STOP 04 only after #2001 closes.
