# Autoresearch R241: why the UCX benchmark never says `pass` on Artem's etalons (OBSERVE)

Card t_5a655922 (standing #241), night topic 0-TEMP (Artem 2026-12-02 ~02:00). Base `origin/main` `396e10ab`.
OBSERVE only: no edit to `src/`, `tools/`, a validator, a tolerance, a delivered package or a benchmark row.

## Frozen contract (written before any measurement)

**Question.** Why does the UCX benchmark status (`tools/methods/methods_metrics.ucx_check`, the `UCX check` column of
`docs/methods/ucx-collisions/RESULTS.md`, V010 + V012 UCX names over a scene readback) come out `open` / `fail`?

**ONE number.** Count of etalon cases whose status is not `pass` (open + fail + error), median of 3 fresh runs.
Etalons = Artem's delivered FBX with his own UCX (inputs below). Per case a reason class.

**Cause under test this round (one).** C1: `src/twinqa/scene.py` (V010 block) appends the finding
`UCX coverage and offsets` with status `not_run` unconditionally for every VPM non-light FBX that has UCX.
`ucx_check` counts every non-advisory `not_run` as `open`, so `pass` is unreachable on any input.

**Measurement.** `docs/research/autoresearch-ucx-benchmark-r241/run.py OUT` - per input: copy to `OUT/in/`
(SHA-256 before/after), 3 fresh `twinqa.scene.readback` Blender runs (no reuse of a readback), per run:
- `as_is` = `ucx_check(rb, vpm)` unchanged;
- `cf_C1` (counterfactual, observe-only, computed in the harness) = the same gating with ONLY the finding named
  `UCX coverage and offsets` removed. Nothing else changes; no check is weakened in code.

**Attribution rule.** C1 is the cause for a case iff `as_is` = open and `cf_C1` = pass, in 3/3 runs.
A case still not `pass` in `cf_C1` gets its next reason class from its remaining non-pass gating findings.

**Controls (frozen).**
- Known-good: Artem's accepted etalons (inputs 1-4) - expected `as_is` open, `cf_C1` pass if C1 is the only cause.
- Known-bad K1: copy of AC08 v010 with one face of its UCX deleted in Blender (open hull) - expected `fail`
  in BOTH `as_is` and `cf_C1` (`UCX shape`), i.e. removing the placeholder must not hide a real defect.
- Known-bad K2: TOW02 `section-boxes` build from #2188 (UCX triangle budget 11544 > 3534) - expected `fail` in both.
- Parity K0: the same AC08 copy re-exported by the K1 script WITHOUT deleting a face - expected equal to case 4, so a
  K1 `fail` is attributable to the deleted face, not to the Blender re-export.
- Positive trigger witness: the placeholder fires on every input with UCX (count recorded per run).

**Inputs (SHA-256).**

| # | Case | File | SHA-256 |
|---|---|---|---|
| 1 | Skolkovo | `C:/x/t_46c46a77/in/SM_BolshoyBulvar_64.fbx` | `aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014` |
| 2 | Mashi | `C:/x/t_46c46a77/in/SM_MashiPoryvaevoj_34_001.fbx` | `52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd` |
| 3 | KPP1 (package-vpm-v007) | `C:/x/t_46c46a77/in/SM_Kpp_1.fbx` | `5b0869a1f989fe9cfc98fb8c89c874f097b42fb7bd3571138a73700941bf6238` |
| 4 | AC08 v010 (benchmark pin) | `G:/Мой диск/AGR-evidence/1016-ac08-ucx/readback/v010/SM_Nku_1.fbx` | `ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b` |
| 5 | TOW02 export-v005 (benchmark pin) | `C:/Users/artsafro/.AGR-DigitalTwin_pilot/jobs/vyatskaya-tow02/outputs/export-v005/SM_Vyatskaya_Vl_47_49_013_Main.fbx` | `ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a` |
| 3b | KPP1 v005 (benchmark pin, #2188 provisioned copy) | `.worktrees/t_5c83c0d0/tmp/2187-native-v1/inputs/kpp1/SM_Kpp_1.fbx` | `20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398` |
| K2 | TOW02 section-boxes (#2188 native run) | `.worktrees/t_5c83c0d0/tmp/2187-native-v1/out/tow02/section-boxes/SM_Vyatskaya_Vl_47_49_013.fbx` | `08c51a3b31110a5aab68f7f0232461ae126fc4c769c7b3bae3022f4dc8cd01f7` |

KPP1: both the benchmark pin v005 (3b) and package-vpm-v007 (3) are measured; the ONE number counts the four UCX
etalons 1, 2, 3b, 4 plus TOW02 (5); case 3 is reported beside it. TOW02 delivered 0 UCX (benchmarks.json facts): it is not a UCX etalon; its expected class is `no UCX`.

**Keep / stop.** Keep = C1 attributed on >= 3 of the 4 UCX etalons (1, 2, 3b, 4) in 3/3 runs AND K1, K2 stay `fail` under `cf_C1`.
Refuted = some etalon is `open` for another reason with C1 removed, or a known-bad turns non-fail. Stop: one round,
<= 2 h wall; a budget overrun = `inconclusive` with the replay command.

**Forbidden.** Editing `scene.py`/`methods_metrics.py`, dropping a check in code, changing tolerances, touching
delivered files (inputs are read from copies), touching other cards' files, reusing a stored readback as a run.

**Deliverable.** A measured recommendation (what would replace the placeholder; which part needs Artem), not the change.
