# #185 — Size-orphan filter for elevation point registration (OBSERVE)

## Кратко для Артёма

_(заполняется после замера; см. Round log)_

## Why this cue (pre-contract diagnosis, not a score)

#183/#184 next: the KPP1 short side `А-В` (drawn in two pieces on L01 and L02) abstains on all 4 full clusters
(true-face share 0.21–0.49 < 0.6). A pre-contract look with the pinned #181 harness (x-ray P, face 0, best bin;
script outside the branch, family names read **only** for this diagnosis) shows what the unmatched drawn points are:
L01 piece n=17: 10 level marks («Высотные отметки»), 1 grid bubble («Ось сетки»), 1 mullion; L01 piece n=41: 13 level
marks, 3 door tags («Марка_Дверь»), 1 grid bubble, 2 railings, 1 grille, 1 mullion. Annotation inserts have no 3D
counterpart but stay in the share denominator; in short pieces they are the majority. No method was scored here.

## Frozen contract (before any measurement)

- **H185:** #183 mesh visibility (MV) stays fixed (vote, tolerances, gate share >= 0.6 / margin >= 0.2 / >= 4
  matched, fixture, truth). The only change (variant **OF**): before `decide`, drop every drawn insert with extent
  >= 50 mm whose size (w, h) has **no** model point on **any** of the 4 candidate MV faces within the existing
  `SIZE_TOL` = 150 mm on both axes ("size orphan"). Metadata-free: no block, family or view names enter the matcher.
  Gate: clean exact answers **>= 56/100** (MV 55/100), all 55 MV answers retained, **0 wrong** clean, **20/20**
  injected X reflections / Z flips refused. Report full (10), synthetic crops (90) and both injected states separately.
  No threshold tuning, no second variant.
- **Fixture and parity:** identical to #184: KPP1 L01/L02 (10 labelled clusters, 90 crops at 25/40/60 %, 10
  x-reflections, 10 z-flips), L03 frame preflight only. Pins: `1ecdcd6b:docs/research/autoresearch-view-face-meshvis/
  {run.py,vis_blender.py}` (hashes checked against `a01dfe2c:.../receipt.json`), `226d08fc` #181 harness, uv.lock,
  3 DXF + 7 census + 7 FBX hash preflight, Blender 4.4 visibility hash = #183 receipt, fresh MV complete rows digest
  must equal `ff01f9f3903e131d52225728ba35bc282f917b7a01b5a27d734db1013868315e`. Both arms share one native ray
  readback per pair; case identities and perturbation counts must agree between arms.
- **Witnesses (expected direction):** positive trigger: L01/L02 `А-В` long pieces (n=41/39) — the filter must fire
  (dropped >= 1) and the true share should rise; accepted control on which the rule fires: L02 `4-1` full (MV correct)
  must stay correct with dropped > 0 (if dropped = 0 it is reported `not_exercised`); injected states: the filter
  is size-only, so mirror/flip keep the same drop set — refusals must come from geometry. Per case the runner logs
  dropped count; cases with dropped = 0 are `not_exercised`. Diagnostic only (not a gate, not a matcher input):
  share of dropped inserts whose DWG block family is an annotation family (level mark / grid / tag), and share of
  annotation inserts dropped — filter precision/recall against family labels.
- **Budget:** one candidate, 3 fresh MV/OF paired executions, 600 s from runner start; after pair 1 forecast
  1.15× its duration per remaining pair, stop `inconclusive` if it cannot fit. Record samples, median, max–min;
  a timing stop or parity error is not a refutation.
- **Forbidden:** changing truth, tolerances, gate or case list; deselecting cases; editing delivered assets or other
  cards' files; applying any assignment to a model; opening Sokolniki (#2001 OPEN). #2075, atlas/trainer/form not
  in scope. Not measured: real untitled fragments, wall/bay, finish transfer, a second project, field error rate
  (synthetic refusals are not user-rejected outputs).
- **Replay (mounted Drive):** `git fetch origin research/autoresearch-standing-183 research/autoresearch-standing-181`;
  `uv run --offline --locked --extra cad python docs/research/autoresearch-view-face-orphan/run.py <fresh-dir>`
  (optional `--evidence-root`, `--blender`). Writes only to the new directory.

## Round log

_(after measurement)_
