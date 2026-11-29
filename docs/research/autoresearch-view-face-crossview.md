# #193 — cross-view localisation: fragment -> full elevation of the same album (ELV, OBSERVE)

## Кратко для Артёма

(заполняется после замера)

## Frozen contract (committed before any scoring)

Card `t_bd7320e2`, branch `research/autoresearch-standing-193`, pilot base `e8faa2974b863921a51a4d1c7b0150ea005a16cf`.
Focus 0 (Artem 2026-11-27 ~15:05). #2001 is OPEN: Sokolniki is held out and is not opened.

**Why this target.** #145-#192 matched views to the *model* (mesh edges, finish types, ElementIds, boxes, datum).
Real fragments stayed the weak spot: #145 B answered 1/3 (p23 D-G), #192's datum gate lost even that. Never measured
(backlog grep): matching a fragment against the album's own FULL elevations in drawing space. In the operational
situation (Sokolniki STOP 04) the main elevations are already tied to faces by their titles/axes; an untitled
fragment drawn by the same author in the same line language may be found inside one of them and inherit its face.
The density attractor of #145 (Revit curtain-wall edge field) does not exist in drawing-vs-drawing space.
The danger is the inner-corner case: a fragment of a wall that appears in NO main elevation. So the main safety
control is **absent truth**: the same query with every reference of its true side removed must abstain.

**H193:** variant A below gives, on ELV, p23 D-G correct, zero wrong answers on all clean queries and on all
absent-truth controls, and at least 16/63 synthetic crops correct (#145 B frozen: 15/63 with 13 wrong).
Refuted if any bound is missed on a finished stable run.

- **Inputs (fresh read per pair):** ELV booklet PDF SHA-256 `49c105275ea56f16f9f281b3586876818215d99544d82644a5aab8e1cfba9545`
  (owner path in #145 fixture, or the byte-identical copy `G:/Мой диск/AGR-evidence/145-view-face-elv/run1/elv.pdf`
  via `--pdf`). #145 `run.py` and `fixture.json` are loaded from git object `7f175843008e83a54b2216b2fab47d734dd05656`
  (blob hashes printed in the receipt); its `segments`, `raster_view`, `scale_pt_per_m`, `cases` and the tall-span
  cut are reused verbatim. No FBX, no Blender, no model.
- **References:** the 7 full views (#145 boxes, label scale, tall-span raster at 0.1 m/px), each labelled with its
  #145 `gt_az` - a stand-in for the title/axis assignment of main elevations that the operational step already has.
- **Queries (clean):** 3 real fragments (p23 D-G az 0, p24 8-9 az 270, p20 9-10 az 270 top-cut 1:33) against all 7
  references; 63 synthetic crops (#145 scheme, 9 per full view) against the 6 OTHER full views (leave-one-view-out).
  Natural partner availability: p18/p21 I-A pair (az 0), p18 1-10/p21 1-12 pair (az 270), 10-1/6-1 (az 90, 6-1 is a
  sub-span); A-I (az 180) has no partner, so its 9 crops are natural absent-truth and must abstain.
- **Absent-truth controls (injected):** every clean query again with all references of its true side removed
  (3 + 63). Any answer is wrong. **Mirror** of the 3 real fragments: reported only (side-level answer of a mirrored
  fragment is undefined; changed-pixel count, `not_exercised` if 0).
- **Score (frozen):** Q = query mask, V = reference mask, dil = 5x5 square dilation (0.2 m). For every translation
  (full 2D FFT correlation, integer px, rounded): f = |Q and dil(V)| / |Q|, r = |dil(Q) and V| / |V inside Q's window|,
  s = 2fr/(f+r) (0 if either is 0 or the window holds < 20 reference px). Reference score = max over translations;
  side score S(az) = max over that side's references (0 when none). Decide = #140 frozen rule: best side if
  S >= 0.30 and S - (best other side) >= 0.10, else abstain.
- **Variant A:** query scale from #145 axis labels (as #145). **Variant B (label-free scale, reported separately,
  same bounds on real fragments + their absent-truth controls only):** the query segments are re-rasterised at each
  nominal scale pt/m = 2834.645669/N, N in {10,20,25,50,75,100,150,200,250,300,400,500}; per side keep the best
  scale; ties -> smaller N. Crops are not run in B (they inherit the reference scale by construction).
- **Witnesses / controls:** positive trigger witness = p23 D-G (must be correct); accepted control on which the rule
  fires = crops of p18 I-A finding p21 I-A; perturbations = absent-truth (expected: all abstain) and mirror
  (reported). Real negatives from rejected customer packages: none exist for this question - not measured.
- **Primary number:** correct / wrong / abstain per group (real fragments, crops, absent-truth fragments, absent-truth
  crops, mirror) and answered precision. Safety = wrong count.
- **Repeatability / budget:** 1 frozen candidate (A) + 1 reported diagnostic (B), 0 confirmation series beyond the
  3 fresh pairs (each a new PDF open/parse + scoring), pair outputs must be byte-identical (content SHA-256). Budget
  120 s per pair, 420 s total; after pair 1 continue only if elapsed + 2 x 1.5 x pair <= 420 s, otherwise stop as
  `inconclusive` with the replay command. Wall time and run status are reported separately.
- **Parity:** label scales (pt/m, 4 decimals), widths and segment counts of all 10 views must equal the #145 receipt
  rows; inputs re-hashed after the run.
- **Forbidden:** changing thresholds, dilation, boxes, scale set or the rule after the first score; tuning on the
  result; editing deliveries, #145 files or other cards' files; opening Sokolniki outputs (#2001 OPEN); deselecting
  tests; presenting synthetic crops or absent-truth injections as real views.
- **Not measured by design:** within-face localisation as a scored quantity (best offset is recorded only), raster
  PDFs, DWG, other albums, finish-callout transfer, STOP 04.

Replay (pilot worktree):

```bash
uv run --offline --extra pdf-review python docs/research/autoresearch-view-face-crossview/run.py tmp/ar193-fresh [--pdf <copy>]
```

## Round log

(after the measured run)

Full suite: deferred to merge batch (rule 68)
