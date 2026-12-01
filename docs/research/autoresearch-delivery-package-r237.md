# R237 — Moskovsky site NPM v001: shared MAF cleanup on GroundEl vs V004 (OBSERVE)

## Итог (для Артёма)

_Заполняется после замеров; контракт ниже заморожен до первого запуска._

## Contract (frozen before any measurement)

- Target (card #237 focus 2026-12-01): Moskovsky site NPM package v001 (#1979) to `passed`.
  R235/R236: 4 non-pass stages (V001 fail, V003 fail, V004 fail, V006 not_run). V001, V003 and V006 wait for
  Artem's answers (R235 questions 1-3; no new D-entry or conflicts.md change on `d12a952b`). V004 is the only
  stage whose failing findings have no open user question; this round measures the next V004 lever.
- Primary number (unchanged from R235): count of stages V001–V010 in the official report whose status is not
  `pass` (`fail` + `not_run` + `review` + error); stages absent from the NPM report are `absent`, not counted.
  A stage or finding turning `not_run` is a loss. Command per arm:
  `uv run --offline --locked agr validate ZIP --scene --profile npm --json`. Median of 3 rounds per arm, arms
  interleaved inside each round.
- Secondary (ledger, not a keep signal by itself): status of each V004 finding and its count.
- Hypothesis H237: the EXISTING shared MAF cleanup of `tools/blender/maf_site_set_build.py` (`cleanup`: weld
  1e-5 m, dissolve degenerate, drop zero-area faces, triangulate, `orient_outward`; then
  `flatten_soft_violations(obj, 40)`), applied only to `SM_MoskovskySosh1200_GroundEl` and exported with the
  archived assembly's exact FBX arguments, turns `MAF flipped normals` and `MAF smoothing` from fail to pass,
  lowers the GroundEl duplicate-vertex and topology counts, and changes no other finding status. Expected
  primary: 4 → 4 (V004 keeps `MAF dimensions vs specification` not_run, Ground UV review, clearance, Ground/Flora
  duplicates). H237 is confirmed only if both flips hold on 3/3 rounds with null parity; refuted otherwise.
- Arms (all on copies under NEW_OUT; the delivered ZIP and `assembled.blend` are read-only inputs):
  - `O` original ZIP `ca5b2128…f14d`.
  - `P` null round trip: `assembled.blend` `e8b92195…c816` opened, the four `SM_*` meshes exported with the
    archived arguments, no edit. Parity proof: `P` must reproduce `O` finding-by-finding (status and observed
    counts); if not, the round trip is a confound and the round is `inconclusive`.
  - `C` candidate: `P` + the cleanup above on GroundEl only.
  - `K` known-bad control: `C` + 25 deterministic GroundEl faces reversed (every 997th face). `MAF flipped
    normals` must fail on `K` (the check still bites after the step).
- Look: Blender workbench renders, 4 fixed oblique cameras, 960×540, `P` vs `C`: share of pixels whose max
  channel difference > 8/255; bound <= 0.5 %. This is a workbench proxy, not the signed acceptance sheet
  (which stays **not measured**). Max vertex move of `C` vs `P` (nearest surviving vertex per input vertex)
  reported; bound 1e-5 m (weld distance).
- Keep threshold: no code is kept in this OBSERVE round; a recommendation is published only when H237 is
  confirmed, parity holds and the look bound holds.
- Stop rule: 3 rounds × 4 arms, or 3 h wall time from the first arm build (then `inconclusive` + exact next
  command). Budget: one confirm series only; no new candidate inside this card.
- Forbidden: validator or tolerance edits, deselecting findings, editing delivered outputs or the job folder,
  touching #2001/Sokolniki, #2170–#2181 files, or other cards' research files.
- Invariance: per-object vertex/triangle counts in every arm; Ground, Flora and GroundElGlass are
  `not_exercised` by the candidate and must be byte-identical in mesh data (counts + coordinate hash) to `P`.
- Validator revision: `d12a952b89b5fc9dbdc6af705a0b2492f0ea8e50` (same as R236). Blender 5.1.2.
- Replay: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r237/run.py NEW_OUT`
  (needs Drive inputs + Blender; replay limited otherwise).

## Round log

_Filled after measurement._
