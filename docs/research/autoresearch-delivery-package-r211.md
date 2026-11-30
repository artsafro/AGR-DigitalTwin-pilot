# Autoresearch #211 — V007 one-colour full-size map: per-PNG oracle agreement, tolerance margin, collateral breadth (OBSERVE)

## Frozen contract (written and committed before any measurement)

Card t_217e9235, readiness `2026-11-30_1650` blocker 3 (package passes the official checks without Artem).
Continues #209 (branch `research/autoresearch-standing-209@98aec631`, candidate P) and #210 next (1): «stricter V007
calibration for full-size one-colour PNG, real v002/v003 plus full-size near-flat negative». #209 measured P **per
package** on 17 VPM ZIPs and found no accepted control on which it fires (collateral `not_exercised`). Open before a
stricter V007 can be proposed: (a) does P agree with SINTEZ **per PNG**, (b) is SINTEZ's «одноцветная» exact or
tolerant (a near-flat full-size map SINTEZ verified bounds the tolerance), (c) does P fire on any other delivered
VPM ZIP on the evidence drive. Not taken: V003/V004 Star `ours_only` scene series (~11 min/run, budget), Ground
production work (#1507/#2124/#2135), V006 wiring (#205). Sokolniki (#2001 open) is not opened. No SINTEZ/Max run;
stored SINTEZ outputs are read only. Production `src/twinqa/png.py` and `tools/qa/validate_package.py` are not edited:
P lives only in the harness and is injected into the official CLI process by an OBSERVE wrapper.

**Candidate P (frozen, identical to #209 `predicate.py`).** A VPM PNG in the ZIP is flagged when PIL
`Image.getcolors(1)` is not `None` (exactly one colour over all channels of its mode) and its size is not 256×256.
Finding for the wrapper: V007 `fail` «flat placeholder size», reg p.22 / p.31 §3.1 (requirements 2.5.3.1 + 2.5.3.4).

**H211a (primary number = per-PNG disagreements).** On every PNG of the 15 VPM packages with a stored SINTEZ verdict
(KPP1 #1278 sintez-v001..v004, AC08 pilot v007/v009/v010, Staropetrovskiy `pkg_customer`, `pkg_v001..v007`), P equals
the SINTEZ 2.5.3.1 «одноцветная текстура» per-PNG set: FN = 0 and FP = 0. SINTEZ per-PNG set = file names in the
2.5.3.1 `errors` text (raw `agr_check.json` / `result_*.json`); for AC08 `sintez-summary.json` (failures only) an
unlisted 2.5.3.1 = no PNG flagged.

**H211b (tolerance margin, reported, no threshold tuned).** Per PNG: size, mode, distinct colours (capped at 65),
max per-channel range (max − min over all pixels and channels). Report the 10 non-P full-size PNGs with the smallest
(distinct, range) among packages where SINTEZ verified 2.5.3.1. A verified PNG with range r refutes any SINTEZ
tolerance ≥ r; if the smallest verified range is large, tolerance is **not measured** below it.

**H211c (collateral breadth).** Every `SM_*.zip` ≥ 50 kB under `G:/Мой диск/AGR-evidence/` (Sokolniki excluded by
path), deduplicated by SHA-256, plus the Staropetrovskiy local set: count PNGs where P fires. Labels: `accepted` only
for KPP1 #1609 v004 (`d84d1df0`), ELV delivered (`23aac6a5`), AC08 v010 (`2fe98379`), Star v007 (`32e415f8`);
`witness` = KPP1 #1278 v001/v002; every other ZIP `unlabelled`. A fire on an `accepted` ZIP = collateral (user
decision, not a stricter check); a fire on an `unlabelled` ZIP = open question with the path, not a result.

**H211d (card number, wrapper).** `tools/qa/validate_package.py <copy> --profile vpm --json` (archive-only: V003–V005
are `not_run` in this scope — stated, not hidden) with and without P injected, 3 fresh processes each, on: KPP1 v002
(witness), KPP1 v003 (fixed), AC08 v010, KPP1 #1609 v004, ELV. Count = failed stages among V001–V007, median of 3.
Expected: v002 0→1 (V007), all others unchanged; any other change refutes the wrapper scope.

**Perturbations** (from the real KPP1 v002 `T_Kpp_1_Diffuse_1.1004.png`, written by the harness, P per PNG,
expected in brackets): s1 original 2048 one-colour [fire]; s2 s1 with one pixel R+1 [no fire — exact rule; marks the
FN risk if SINTEZ is tolerant]; s3 256 one-colour [no fire]; s4 512 one-colour [fire]; s5 RGBA one-colour 2048 [fire];
s6 256 with one pixel R+1 [P no fire; existing V007 «flat placeholder» fail unchanged].

**Determinism.** Every measurement 3×; outputs must be identical (else `unstable`). Pins: per-ZIP SHA-256 preflight
written by stage 0 (hashing only; no PNG decoded) before stage 1; oracle files hashed in the receipt.

**Budget / stop.** One series, 60 min wall for stages 1–3; no tuning, no rerun after reading results except an
infrastructure crash (recorded). Over budget → `inconclusive` for the unfinished stage with the exact command.

**Forbidden.** Editing validators/tolerances/standards, delivered packages or oracle files; deselecting tests;
opening Sokolniki; touching #1507/#2124/#2135/#2001/#432 files.

**Addendum (before measuring, after listing the drive).** The drive listing (`find`, 72 paths; a first listing
returned only 24 while Drive was indexing) shows `tec26-oks/FINAL-2026-10-22/*/VPM/*.zip` (TEC26 finals). They are
labelled `delivered-by-path` (folder name only, no acceptance receipt): a P fire there is reported as probable
collateral, still an open question for the user, not a result. AC08 `sintez-summary.json` lists failures as
`failed.hp[].req`; the per-PNG set is taken from its text.

**Replay.** `uv run --offline --locked python docs/research/autoresearch-delivery-package-r211/run.py OUT_DIR`
(stages `pins`, `scan`, `oracle`, `perturb`, `card`; `receipt.json` beside it). Inputs: Drive `AGR-evidence` +
`C:/x/staropetrovskiy-maf-claude/site5/sintez_vpm` (replay limited to this host for the Star set).
