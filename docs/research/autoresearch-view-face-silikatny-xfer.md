# #195 — Cross-view transfer to a second album: Silikatny UVK (OBSERVE)

## Кратко для Артёма

_(заполняется после замера; контракт ниже заморожен до подсчёта)_

## Frozen contract

`research/autoresearch-standing-195`, card `t_c99e7f50`, base `e8faa2974b863921a51a4d1c7b0150ea005a16cf`. #2001 is OPEN: no Sokolniki data or accepted outputs are opened. Continues #194 next (2) ("unchanged transfer to a second album with real untitled fragments"). Not #2075's wall exercise, not the atlas fallback, not closed form research, not the parked trainer. Readiness checkpoint `2026-11-29_0842` (newest). Operator note 2026-11-29: finish this view-face round; the next round moves to package official checks.

**Fixture (never scored by a cross-view method before).** Silikatny UVK AGR album, `Альбом АГР_Силикатный_ корр. Гранель 08.04.25 (2).pdf`, SHA-256 `785e4015993482945b704de3ab2fdbfe40307300d222abded319808e3a069131` (same file as #161–#166). Five titled full schemes (p14 `1-4'`, `4'-1`; p15 `K-A`, `A-G`, `A'-K`) are the references; two real untitled-in-the-box 1:20 fragments are the queries: p16 fragment 1 (box bay) → parent `p15 A'-K`; p17 fragment 2 (stair, red truss, vertical screens) → parent `p14 1-4'`. Parents are identified by drawing content (same as #161 `gt_az`), independent of any score. Boxes, level-mark bands and parents: `autoresearch-view-face-silikatny-xfer/fixture.json` (hash recorded in the receipt). Side identity = reference VIEW (only 3 of 5 schemes have an azimuth), so `correct` = the parent view wins; any other view = `wrong`.

**Pre-scoring finding (coverage).** The fragment sheets carry no text scale: their level marks and dimension chains are outlined paths (p16/p17 `get_text` has no `0.000`/`11.000`/dimension words). The #193/#194 protocol needs a text-derived scale per view, so on this album the unchanged method can score **0/2 real fragments** — recorded as `not_measured`, not as abstain.

**H195 (new candidate, one only, no retuning):** keep the frozen #194 scorer (#193 `pair_score`/`decide`, dilation ±1 px = 0.1 m, floor 0.30, margin 0.10, `tall_cut` 2.0 m, res 0.1 m) and replace only the missing query scale with a **height fit per reference**: query scale = query drawn height (pt) / reference height (m), re-extracted per reference (protocol `H`). Bounds (all required, on the #194 arm): ≥1/2 real fragments correct; 0 wrong on the 2 real fragments; 0 wrong with the parent removed (absent-truth, 2 cases); 0 wrong on the 45 synthetic crops of the 5 full views under `H` and under the unchanged text-scale protocol `T`. Any failed bound on a finished, stable series refutes H195. Primary number: real-fragment correct / 2 (abstentions in the denominator), with abstain rate and answered precision separately.

- **Controls.** Synthetic crops (fractions 0.25/0.4/0.6 × positions 0/0.5/1, inherited `cases`) are scored with their own view excluded; Silikatny has no second scheme of the same side, so every crop is a **natural no-partner control** (any answer = wrong). Absent-truth on real fragments = injected (parent reference dropped). Mirror (left-right flip of the height-fitted fragment) = injected, diagnostic only (per-reference changed pixels and picks reported, not scored as accuracy). Positive trigger witness: p16 fragment 1 (expected correct). Paired arm: #193 radius ±2 px (0.2 m) on the identical protocol, report only; per-query changed score counts between arms, untouched queries `not_exercised`.
- **Pinned inputs.** #193 scorer blob `6eb056443925b5ef064575faf558143303530be2:docs/research/autoresearch-view-face-crossview/run.py` SHA-256 `047e48bf9e1dbc35ed8da088aee52620244ce9b5a033aa45e73dec1a11c40dbc` (runner refuses drift); #145 `word_center`/`segments`/`raster_view`/`cases` at `7f175843008e83a54b2216b2fab47d734dd05656`; PDF hash checked before and after; `uv.lock` hash in receipt.
- **Budget.** Three fresh pairs (each pair = both arms, both protocols, fresh PDF read); stop on a pair over 120 s or forecast `elapsed + 2 × 1.5 × pair > 420 s`. Incomplete series = inconclusive. Stability = byte-identical pair payloads + identical extraction parity across arms and pairs.
- **Forbidden.** Changing the floor/margin/radius after seeing scores, tuning boxes or bands after scoring, using titles as score features (titles only define the reference identity), reading scale from the fragment title «М 1:20», editing deliveries or predecessor paths, touching Sokolniki, promoting a 2D side to a physical wall.
- **Not measured.** 3D model / per-wall identity (this is view→reference-view only; A'-K/1-4' azimuths are #161's), ELV re-run of the height fit, DWG, customer-rejected packages, Sokolniki STOP 04.

```bash
git fetch origin research/autoresearch-standing-193
uv run --offline --locked --extra pdf-review python docs/research/autoresearch-view-face-silikatny-xfer/run.py tmp/ar195-fresh
```

## Round log and recommendation

_(after measurement)_
