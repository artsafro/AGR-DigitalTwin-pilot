# R223 — Light FBX spot importer refusal: official `--scene` coverage on VPM packages (OBSERVE)

## Итог для Артёма

_Заполняется после измерений (см. «Measured result»). Контракт ниже заморожен до первого запуска валидатора._

## Frozen contract (before any validator run)

**Context.** Readiness `2026-12-01_0052`, blocker 3 (package passes the official checks without Artem). R222 stopped
its native series on the accepted ELV package: Blender 5.1.2 `io_scene_fbx.import_fbx.blen_read_light` computes
`1 - InnerAngle / OuterAngle` for a Spot and raises `ZeroDivisionError` when `OuterAngle = 0`. The validator
(`tools/qa/validate_package.py`, loop at the `readback(path)` call) catches the refusal and leaves the `_Light.fbx`
scene findings of V002–V005 `not_run`, so such a package can never be `passed=true`, whatever the light contains.
Not owned elsewhere: #2165 (GEOSException in V004 clearance), #2169 (name masking), #2162 (Flora V005) are different
code paths; R222 recorded the refusal but did not measure it. Sokolniki (#2001 OPEN) is excluded entirely.

**Scan (read-only, done before freezing, stdlib FBX walk `autoresearch-delivery-package-r223/scan_lights.py`, output `scan_drive.json`):** 386 non-Sokolniki ZIP paths
under `G:/Мой диск/AGR-evidence` and `AGR-assets` (14 TEC26 R219 copies unreadable as Drive placeholders) hold two
`_Light.fbx` members: ELV accepted (29 Spot, 29 with `OuterAngle = 0.0`, `InnerAngle = NaN`) and KPP1 Ground
customer delivery 2026-11-14 (36 Spot, `OuterAngle ≈ 45`, `InnerAngle ≈ 38.25`, none zero). A Blender-only probe
(not a validator measurement) confirmed: official readback refuses the ELV light; the candidate reads 30 objects and
records 29 substitutions.

**H223.** On a VPM package whose `_Light.fbx` holds a zero-OuterAngle Spot, the unchanged official `--scene` leaves
the light's V002–V005 findings `not_run` 3/3; an importer guard that substitutes the importer's own default (45°)
only for that zero divisor, and records each substitution, makes the light readback succeed 3/3, removes exactly
those `not_run` findings, and changes nothing on packages where it does not fire (accepted KPP1 Ground: identical
findings, 0 substitutions).

**Candidate (exact variant).** `docs/research/autoresearch-delivery-package-r223/readback_guard.py`: runs the
official `tools/blender/fbx_readback.py` unchanged via `runpy`, wraps `blen_read_light` only, and appends
`light_guard = {substituted, hits}` to the readback report. Selected in the validator process by setting
`twinqa.scene.READBACK` (launcher in `run.py`); the validator, its checks, tolerances and `scene_findings` are
untouched. No product file changes in this round.

**Metrics (per fresh process).**
- M1 (card number): count of stages V001–V007 with status `fail`.
- M2 (coverage): count of `not_run` findings in V001–V007 whose evidence is the `_Light.fbx` member.
- Also recorded: all V001–V007 stage statuses, `passed`, a SHA-256 over sorted (stage, name, status, evidence,
  observed) of every V001–V014 finding (invariance), wall seconds, validator exit code.
- Light observation: one direct readback of the light member per arm state (official vs candidate) → `readback_ok`,
  object count, `light_guard.substituted`.

**Fixtures (pinned by SHA-256, preflight refuses a mismatch).**
- E — positive witness, accepted (customer delivery #1104): `G:/Мой диск/AGR-evidence/1104-elv-delivered/SM_Elevatornaya_1.zip`
  `23aac6a5f42579e8d30ce64dcaab275f2cfabf16b51aa5141d7f6a75113b2dc9`; light member `3117e29c80f6…` (full hash in receipt).
- K — accepted control where the rule must NOT fire: `G:/Мой диск/AGR-assets/KPP1/delivered-customer-2026-11-14/SM_77_05_0009005_117_Ground.zip`
  `a7dc3745ac587f9669e14d7020182495058eb648434006ad6269ea66b792f778`.
- J — representative perturbation (known-bad, injected): copy of K with ONLY the first Spot's `OuterAngle` double set
  to 0.0 in `SM_77_05_0009005_117_Ground_Light.fbx` (1 member changed, all other members byte-identical).
- Human-rejected fixture with a light FBX: none found in the scan → **not measured**.

**Arms and expected direction (3 fresh processes each).**

| Arm | Fixture / readback | Expected M2 | Expected M1 vs official | Light readback |
|---|---|---|---|---|
| E0 | E, official `uv run --offline --locked agr validate E --scene --profile vpm --json` | 4 (V002–V005 light) 3/3 | — | refused (ZeroDivisionError) |
| E1 | E, candidate | 0 3/3 | any value, reported (a new light fail is a real finding, not a regression) | ok, 29 substituted |
| K0 | K, official | 0 3/3 | — | ok |
| K1 | K, candidate | 0 3/3 | equal; finding hash equal to K0 3/3 | ok, 0 substituted |
| J0 | J, official | 4 3/3 | — | refused |
| J1 | J, candidate | 0 3/3 | equal to K1 except the light findings | ok, 1 substituted |
| N | E, launcher with READBACK unchanged (parity of the launcher path), 1 run | = E0 | finding hash = E0 | — |

**Keep / stop.** OBSERVE: no product KEEP. Recommendation to build the guard (core `tools/blender/fbx_readback.py`
beside `light_import_compat`, reachable through `agr validate --scene`) only if: E0 M2 = 4 and E1 M2 = 0 in 3/3,
K1 finding hash = K0 3/3 with 0 substitutions, J0/J1 behave as the table, N parity holds, and every run's finding
hash is stable within its arm. Otherwise refuted / inconclusive as measured.

**Budget.** One series, 19 validator processes. The first E0 + K0 pair projects the total; hard stop 3 600 s validator
wall. Fallback scope frozen now: if the projection exceeds 3 600 s, K/K1/J/J1 run on the loose `_Light.fbx` member
(validator target = the FBX, same profile) and are labelled `member scope`, ELV arms stay package scope. An
incomplete series is published `inconclusive`, never shortened silently.

**Forbidden.** Editing delivered packages or the validator / tolerances / checks; treating `not_run` as pass; using
Sokolniki; Max, SINTEZ, xView. Acceptance-sheet pixels: **not measured** (FBX/ZIP bytes of E and K are untouched;
the guard changes only Blender's in-memory lamp cone, no geometry, so max vertex move = 0 m by construction of
unchanged input bytes and is reported as such, not as a pixel result).

**Replay.** From repo root: `uv run --offline --locked python docs/research/autoresearch-delivery-package-r223/run.py tmp/r223-replay`
(Drive and Blender 5.1.2 required → replay host-limited). Receipt: `docs/research/autoresearch-delivery-package-r223/receipt.json`.
