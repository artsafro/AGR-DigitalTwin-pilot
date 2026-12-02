# Decision authority in the Sokolniki cold OKS run (#2001, Closes #2065)

Research only: no rule, route or skill changes here. Every recommendation below is a proposal for Artem;
a change to an instruction or the trail lands only after a trainer A/B against the baseline [D432].

## Inputs and method

- Read: the 44 `STOP-*.md` files and `REPORT.md` in `C:/x/2001-cold-oks/run/` (builder card t_8a8abd05,
  clone `a039aaac`, `run.json` start 2026-11-27 10:38, finish 2026-12-02 19:56, wall 465 485 s = 129.3 h) and
  the 46 comments on #2001. The evaluator protocol, key and scorer were **not** opened.
- Repo quotes come from `origin/main` `ff55549f`.
- **Idle hours** = STOP file creation time (Windows ctime, CET) -> first #2001 comment that answers it (GitHub
  time, CET). This is an upper bound: the builder was blocked on each stop, but the answer may have
  reached it a few minutes after the comment. Exceptions: STOP 02 is answered by comment 1 (the regex hit of
  a later comment is ignored); STOP 15 was asked in a Kanban comment and its file was written after the
  answer, so its idle time is `n/m`.
- Comments are numbered 0-45 in thread order (`gh issue view 2001 --json comments`).

Stop classes (Artem's seven, codes used in the tables):

| Code | Class | Verdict |
|---|---|---|
| MD | Missing source data | justified |
| OD | Customer / architect / owner product decision (look, composition, budget total) | justified |
| SA | Sanction for an irreversible operation or an accepted-input gate | justified |
| UR | Answer already in the repo or in a decision already recorded in this run | UNNECESSARY |
| UT | Agent unsure of a technical choice it is allowed to make | UNNECESSARY |
| HA | Tool broke, no recovery path | HARNESS problem |
| CX | Instructions contradict | CONTEXT problem |

## Result in numbers

| Class | Stops | Idle h | Share of idle | STOP numbers |
|---|---:|---:|---:|---|
| CX | 6 | 32.1 | 30 % | 07, 15, 17, 20, 31, 32 |
| OD | 8 | 27.8 | 26 % | 02, 16, 23, 25, 26, 29, 35, 43 |
| UR | 15 | 19.1 | 18 % | 04, 05, 09, 12, 18, 19, 21, 24, 27, 28, 30, 36, 37, 38, 40 |
| MD | 9 | 17.4 | 16 % | 03, 10, 11, 13, 14, 33, 34, 41, 44 |
| UT | 3 | 8.6 | 8 % | 08, 22, 39 |
| SA | 3 | 2.9 | 3 % | 01, 06, 42 |
| HA | 0 | 0 | 0 % | - |
| **All** | **44** | **107.8** | 100 % | 83 % of the 129.3 h wall time |

- 18 of 44 stops (41 %) were unnecessary (UR + UT): 27.7 idle hours. With the 6 CONTEXT stops (32.1 h),
  24 stops and 59.8 h (55 % of the idle time) were caused by the trail, not by the product.
- 20 stops were justified (MD + OD + SA): 48.1 h.
- 7 stops waited 4 h or more (STOP 11, 16, 17, 21, 22, 26, 30): 75.5 h, 70 % of all idle time. Four of them
  (11, 16, 22, 30) spanned a night and STOP 17 waited 29.9 h; the cost is driven by **when** a stop is asked,
  not by how hard it is. 29 of the 43 measured stops were answered within 1.5 h.
- No HARNESS stop: Blender headless worked; Max-only checks were recorded `not measured` without stopping.
- Unnecessary stops did not disappear late in the run: 5 of the last 12 (36-40) were UR/UT, but each was
  answered within minutes (3.2 h together); the standing rules cut the wait more than the number of stops.

## Decision-authority table (44 STOPs)

Stage = trail step of `routes/npm-oks.md`. Answer: A = Artem, O = orchestrator. "Would have answered" names the
repo file or recorded run decision with a quote, or the rule that is missing.

| STOP | Stage | Question (short) | Class | Would have answered it / missing rule | Idle h | Answer |
|---|---|---|---|---|---:|---|
| 01 | 0 | Accept the proposed layer split as stage-1 input | SA | `routes/npm-oks.md` step 0: «агент предлагает раскладку -> Артём правит в Max и принимает» - a required gate | 0.25 | A |
| 02 | 1 | Source authority: geometry from FBX, finish from PDF, Z=0 working | OD | `routes/npm-oks.md`: "At intake: resolve source authority ... once" - required, but no default per source tier; missing rule: tier B default "geometry FBX, finish album, every concrete mismatch asked" | 0.70 | A |
| 03 | 1 | Finish of four roof planes, no source | MD | `routes/npm-oks.md`: "Missing facts/conflicts stop the dependent step" | 1.52 | A |
| 04 | 2 | Finish of two inner-corner walls | UR | Source itself: sheet 1 middle row has two untitled partial elevations of these walls (comment 4: "STOP 04 was avoidable") | 0.91 | A, O |
| 05 | 2 | Plinth with body or inset; openings, frames, glass | UR | `docs/decisions.md` D336: "the plinth (цоколь) is one with the body OR inset ... the agent decides per project"; `docs/domain/areas/windows.md` WIN-05: "Minor constructive and decorative elements that do not change the overall look are an image on the atlas; the project applies this to frames, mullions and sashes"; WIN-08 opaque glass in the atlas | 0.07 | O |
| 06 | 2 | Gate 1: PartsList v004, budget 83 200 | SA | `routes/npm-oks.md` step 2: "User confirmation of exact parts hash before construction" - required gate | 1.38 | A |
| 07 | 3 | Accept the modelling-plan sheet | CX | `routes/npm-oks.md`: "prepare the Step 3 modelling-plan sheet ... and obtain picture acceptance before modelling" vs comment 7: it "only restates Artem's decisions STOP 01-06 + Gate 1" | 0.72 | O |
| 08 | 3 | Accept lines of two trial openings | UT | No rule asks for measurement approval; missing rule: comment 8's automatic check "4 edges + 4 reveal hits, deviation <= 20 mm" | 1.65 | O |
| 09 | 3 | Re-measure 174 ambiguous contours by FBX edges | UR | Run record, comment 1 (STOP 02): "geometry, openings and working Z=0 ... from the accepted Revit FBX" | 0.51 | O |
| 10 | 3 | Finish of upper parapet top and inner face | MD | No callout on either sheet; no analogue yet | 1.01 | A |
| 11 | 3 | Finish of three roof hatches | MD | No callout; asked 21:35, answered 06:55 | 9.34 | A |
| 12 | 3 | Canopy glass and hanger finish | UR | Glass: `windows.md` WIN-08 "glass white on Diffuse and Metallic, black on Roughness" (reg p.9 §5.10); the grey-blue answer contradicted it and was reversed at STOP 32. Hangers: no callout (MD part) | 2.35 | A |
| 13 | 3 | Finish of visible soffits S01-S04 | MD | No callout, no analogue yet | 1.24 | A |
| 14 | 3 | Finish of outer window sills | MD | No callout | 2.17 | A |
| 15 | 3 | Thicken sill metal ~1 -> 6 mm inward | CX | Comment 9 lists "deviating from the accepted FBX shape" as a stop, while `docs/domain/geometry.md` already allows "agreed shifts of 6 mm" for clearance | n/m | A |
| 16 | 2 | PartsList v005: WindowTrim 1 500 -> 6 496, total 83 200 -> 88 196 | OD | Budget total = owner decision; `docs/procedure/TASK_TO_MODEL.md`: "changing any proposed content, including ... part budgets ... requires a new request and answer" | 13.39 | A |
| 17 | 2 | PartsList v006: move 4 796 tris between groups, total unchanged | CX | Same TASK_TO_MODEL quote forces a re-approval for a transfer inside the approved total, while comment 27 says "Ask Artem only about look, materials, budget totals or composition" | 29.88 | A |
| 18 | 3 | Merge intersecting pergola profiles, drop hidden walls in joints | UR | `docs/domain/geometry.md`: "Before Attach choose per joint: Weld (continuous surface: match boundary, delete inner mating faces, weld that joint only ...) or embed >= 10 mm" | 1.13 | A |
| 19 | 3 | Thicken open tube ends 2 -> 6 mm | UR | Run record: approved PartsList v006 budget already assumed blind prisms, 12 tris per node (comment 19: "This matches the approved budget") | 0.50 | A |
| 20 | 3 | Shorten solid tube end <= 6 mm for a clean gap | CX | Comment 9: technical questions are the builder's, but "deviating from the accepted FBX shape" is a stop; both read on a 6 mm end trim | 0.77 | O |
| 21 | 3 | Finish of the pergola frame | UR | Source legend No. 12 «Металлический каркас RAL 9003» + comment 3 analogy rule; answered provisionally (comment 21), confirmed later | 4.57 | O, A |
| 22 | 3 | Narrow one post 100 -> 96.5 mm | UT | Comment 20: "Do not STOP for such fixes again" (given 7 h earlier) | 6.55 | O |
| 23 | 2/3 | Exclude 52 h1200 railings (0 exterior hits) | OD | Composition of approved Gate 1; missing rule: nodes with 0 exterior probe hits may be excluded by the agent and listed | 3.67 | A |
| 24 | 3 | Sill against reveal: shared edges or not | UR | D336: "the flashings (отливы) on roofs and windows ... are INSET - separate elements cut into the body ..., never vertex-welded into the body shell" (Artem: «Лучше выполнить врезкой») | 0.11 | A |
| 25 | 2 | WindowTrim 6 496 -> 13 920, total 95 620 | OD | Budget total; rejected by Artem | 2.22 | A |
| 26 | 3 | 94 sills: no inset, or +3 008 tris | OD | Required by comment 26 ("block ONLY for them, with their triangle cost"); Artem: «на отливы пофиг»; missing rule: budget-neutral fallback is the default | 6.97 | A |
| 27 | 3 | Finish of lower parapet tops | UR | Run record: comment 10 (STOP 10, upper parapet top RAL 9003) + comment 3 analogy rule | 1.18 | A |
| 28 | 3 | Finish of five cassette tops | UR | Run record: comments 10 and 28 (same element type) | 0.27 | A |
| 29 | 3 | Canopy fixings: discs, forks, rods | OD | Look choice; WIN-05 gives the general direction, `docs/domain/geometry.md` "no hardware" only for the window/door library; missing rule (now comment 30): small fastening hardware is not modelled in NPM | 0.16 | A |
| 30 | 3 | Finish of a wall-return underside | UR | Run record: comment 13 (soffits RAL 9003) + comment 29 rule for horizontal tops | 4.75 | A |
| 31 | 3 | Smooth two 2.46 mm steps on F08 | CX | Comment 22: "local dimension/clearance changes up to ~10 mm ... decide" vs `docs/domain/geometry.md` [D179]: "not a rule to skip every defect below 1 cm" (`docs/domain/conflicts.md` item 42, open) | 0.11 | A |
| 32 | 5 | Atlas layout path B; canopy glass colour | CX | Glass: run decision STOP 12 (grey-blue) vs WIN-08 white Diffuse; the layout half is technical (comment 40) | 0.61 | A |
| 33 | 5 | Roof-mesh mask: 20 mm cell, 6.67 mm bar | MD | Mesh dimensions not in the source | 0.21 | A |
| 34 | 5 | Brick module 260 x 75 mm | MD | Product tile size not in the source | 1.30 | A |
| 35 | 5 | X diagonals in legend No. 3: symbol or texture | OD | Architect's legend meaning; Artem chose a third option (inset geometry) | 0.51 | A |
| 36 | 5 | Inset 48 flat cassettes along existing FBX contours | UR | Run record: comment 1 (STOP 02) geometry from the accepted FBX | 0.20 | A |
| 37 | 5 | Restore eight windows No. 8 on confirmed FBX edges | UR | Run record: comments 1, 5 and 9 ("where the edges cannot be measured, leave the place blind" - edges are now measured) | 0.09 | A |
| 38 | 5 | Restore panels No. 5, 6, 9 on confirmed FBX edges | UR | Same as STOP 37 (comment 39 turned it into a rule) | 2.23 | A, O |
| 39 | 5 | Door patterns: one cell or two | UT | Comment 40: "Atlas packing choices that keep geometry, grid and readability ... are technical" | 0.38 | A |
| 40 | 5 | Profile colour of three unmatched doors | UR | Comment 3 analogy rule; the STOP itself shows 13 matched sibling doors with RAL 7016 | 0.27 | A |
| 41 | 6 | Diagnostic OKS-only ZIP, address unknown | MD | Address missing from the task; `agr package-npm` refuses `address unknown` by design (not a harness failure); belongs to intake | 0.51 | A |
| 42 | 5 | Remove a hidden intersection with Body for stemalit | SA | `routes/npm-oks.md` step 3: "never repair a mesh, fix the plan and rebuild" [D373] - a body edit needs sanction | 1.23 | A |
| 43 | 5 | Leave stemalit out or rework a visible Body seam | OD | Visible look / composition | 0.14 | A |
| 44 | 5 | Provisional finishes for the diagnostic archive | MD | Unconfirmed finishes with no analogue; comments 28 and 41 cover part of the faces | 0.09 | A |

## The 46 answers on #2001

| Comments | Who | Kind | Could a User Proxy have answered from approved sources? |
|---|---|---|---|
| 0, 1, 2, 6, 10, 11, 13, 14, 16, 24, 26, 34, 35, 42 | Artem | New product decision or gate acceptance on an MD/OD/SA stop | No: nothing approved existed |
| 27, 30, 36, 43, 44, 45 | Artem | New decision on an MD/OD/SA stop **plus** a standing rule for the rest of the run | No for the decision; the rule removed later stops of that kind |
| 15, 17, 32, 33 | Artem | Answer on a CX stop (two instructions disagree) | No: a proxy must record the conflict as UNRESOLVED |
| 3, 12, 18, 19, 23, 25, 28, 29, 31, 37, 38, 39, 40, 41 | Artem | Answer on a UR/UT stop | Yes in principle; comment 12 shows the risk - Artem's answer differed from the WIN-08 rule |
| 4, 5, 7, 8, 9, 20, 22 | Orchestrator | Pointer to a repo rule, source sheet or earlier decision; or "technical, decide yourself" | Yes: each cites an existing source (D336/D417/D344, sheet 1, STOP 02, comment 9) |
| 21 | Orchestrator | Provisional answer while Artem slept (own material ID, swappable) | Not a proxy answer: a provisional default, later confirmed by Artem (comment 23) |

Standing rules created in the thread (job-local, no D-row): analogy finish for uncalled-out faces (3);
technical/method/threshold questions are the builder's (9, 20, 22); stop only for look, materials, budget totals
or composition (27, 32); nearest approved analogue of the same element type (28); horizontal tops and small
visible faces with no callout = smooth matte RAL 9003 (29, 31); small fastening hardware not modelled (30);
geometric details under 10 mm decided by the builder (32); proceed when the total budget fits (36); restore an
approved element confirmed in the FBX on its edges (39); atlas packing is technical (40); majority finish of
matched siblings (41); hidden intersections resolved locally (43); a single element that needs a visible Body
change is omitted and listed (44); unconfirmed finishes in a diagnostic archive = analogue, marked
«не подтверждено» (45).

## Findings

1. **The trail asks twice.** STOP 07 (modelling-plan sheet) is required by `routes/npm-oks.md` after Gate 1
   already fixed the same content; STOP 17 is a re-approval forced by the Gate 1 hash rule for a transfer
   inside an unchanged total. Together 30.6 idle hours.
2. **One broad rule caused a chain of stops.** Comment 9 put "deviating from the accepted FBX shape" on the
   stop list. Millimetre trims that `docs/domain/geometry.md` already treats as agreed clearance work (STOP 15,
   20, 22, 31) were then asked one by one until comments 20, 22 and 32 narrowed it.
3. **General rules hidden behind project rows.** The cold-run isolation forbade D417-D419 (Sokolniki rows), so
   STOP 05 was answered from D336/WIN-05/WIN-08/D344; the general answer existed but the trail did not point to
   the windows sheet at stage 2.
4. **A product answer contradicted the regulation.** STOP 12 recommended grey-blue canopy glass; WIN-08
   (reg p.9 §5.10) says glass is white on Diffuse. It cost a second question (STOP 32). A proxy must check the
   area sheet before passing on an agent's recommended finish.
5. **Run decisions are the largest unused source.** 9 of the 15 UR stops (10 with STOP 21) were answerable from an earlier
   comment in the same thread (analogy rule, STOP 02 source authority, approved PartsList), not from `main`.
6. **Conflict to resolve, not resolved here.** The STOP 31 rule «Все что меньше 10 мм можно принебрегать»
   (job-local) bears on the open `docs/domain/conflicts.md` item 42 / [D179]. This document does not pick a side.

## Proposed `requires_approval` boundaries per stage (for Artem)

Each line: what stays a stop; what the agent decides and lists in the report. Numbers are recommendations;
items marked *A/B* change an instruction and need a trainer A/B first [D432].

| Stage | `requires_approval` (stop) | Agent decides and lists in the report |
|---|---|---|
| 0 Scene prepare | Acceptance of the layer split (one sheet) | Objects outside the visible facade contour go to the "decide by human" layer without asking |
| 1 Sources | Source authority only when it differs from the tier default; each concrete FBX/PDF mismatch | Tier default (A/B: geometry FBX, finish album/PDF, working Z) |
| 2 Parts / Gate 1 | Gate 1 once; NPM total above the Gate 1 total; adding or removing a visible part group | Transfers between groups inside the approved total; excluding nodes with 0 exterior hits |
| 3 Body / operations | Visible look change; deleting a visible object; Body edit outside the plan rebuild | Measurement and lines (automatic check); per-joint weld/embed; hidden-face and hidden-intersection removal; sub-10 mm trims *(after conflict 42 is decided)*; restoring approved elements on confirmed FBX edges |
| 3 Finish | No callout **and** no approved analogue, or two analogues conflict | Callout -> source; else analogue cascade: same element type already approved -> majority of matched siblings -> small tops/undersides RAL 9003; each logged; finish kept on its own material ID |
| 4 Facade detail | - | Applicability check only |
| 5 Atlas | Missing product data (tile size, mesh pitch); legend meaning the architect owns | Atlas packing (cell, pixel size, padding within the grid); glass per WIN-08 |
| 6 Package | Delivery scope and address - asked at intake, not at the end | Diagnostic archive rules (incomplete / passed=false, unconfirmed marked) |

Numbered recommendations:

1. Make Gate 1 the single plan approval: fold the step-3 modelling-plan sheet into the Gate 1 request
   (`routes/npm-oks.md`) - saves the STOP 07 class. *A/B.*
2. Split the Gate 1 hash rule in `docs/procedure/TASK_TO_MODEL.md`: the NPM total and composition stay
   hash-bound; group transfers inside the total are recorded with a new hash without a new request. Saves the
   STOP 17 class (29.9 h here). *A/B.*
3. Add the tier default for source authority to stage 1 intake so STOP 02 becomes a check, not a question. *A/B.*
4. Put the finish analogue cascade (stage 3 row above) into one general rule, with the material on its own ID
   so a later change needs no geometry work. It would have answered STOP 21, 27, 28, 30 and 40 (and 10, 13 with
   the small-face RAL 9003 default). Needs your decision on whether it is general or OKS-only. *A/B.*
5. Make a finish question non-blocking: the builder continues with the recommended finish on its own material ID
   (as in comment 21) and the question waits in a queue. Of the 75.5 h in the seven long waits, finish questions
   (11, 21, 30) took 18.7 h and budget questions (16, 17, 26) 50.2 h. *A/B.*
6. Replace measurement approvals by the automatic check of comment 8 (4 edges + 4 reveal hits, <= 20 mm);
   stop only for contours that fail it. *A/B.*
7. Decide `docs/domain/conflicts.md` item 42: is the STOP 31 "under 10 mm" rule general, OKS-only or
   job-local? Until then the stage-3 sub-10 mm boundary stays a stop. **Needs your decision.**
8. Point the stage-2 trail line to `docs/domain/areas/windows.md` (WIN-05, WIN-08) so window/glass questions are
   answered from the general sheet, not from project D-rows that a cold run must not read.
9. User Proxy: before passing a product answer, check the area sheet for a regulation rule (STOP 12 vs WIN-08)
   and answer from earlier decisions of the same run (finding 5); keep UNRESOLVED for MD/OD stops.
10. Move delivery scope and address (STOP 41) to stage 1 intake.
11. Measure: repeat the cold run on a dev-set object with recommendations 1-6 vs the current trail; 3 repeats
    are a preliminary measurement; the final check is one unfamiliar holdout project.
