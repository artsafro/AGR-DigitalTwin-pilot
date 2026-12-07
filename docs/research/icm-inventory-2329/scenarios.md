# Scenario routes, evidence and cold-context baseline

Source: `412ae6b58e9096296af21f569ac9acaa8226a96a`. [Scenario stages](scenario-stages.csv) joins the actual sequence emitted by the repository's decision-tree consumer (entry, pre-stage and skeleton nodes) with command, owners, manual gaps and token counts. [Decision stops](decision-stops.csv) lists each `ARTEM` branch, trigger, next node and required picture, not a claim that each branch fires or that its picture has been produced. `next=stop` means the dependent work cannot proceed; other `ARTEM` branches must still be routed to the operator. Technical refusals and `AGENT` branches are not user approvals.

## Evidence and route status by scenario

These are acceptance-picture contracts and indexed exhibits, not new visuals. An output named in a report is not independent proof we opened it, saw it display inline, or saw Artem accept the exact bytes. Do not transplant an approval to another project/profile. No native job or asset was opened for this inventory.

| Cell | Executable boundary and principal human stop | Review picture / previously indexed exhibit |
|---|---|---|
| `sintez-fix` | Explicit request only; freeze independent checker baseline → classify/recipe → UV drift → recheck → same-scope human review. Do not bulk repair on a census. | Before/after finding, exact mesh/material and UV/pixel drift + independent checker evidence. [#1744 receipts](../sintez-fix-1744.md#evidence-status) name the versioned external datasets; no universal accepted package. |
| `vpm-to-npm` | Accepted VPM only; remove interiors after scope, atlas/glass, budget ladder, readback/package, visual acceptance and SINTEZ. Stop if a needed budget-ladder choice is absent. | Source VPM against derived views, atlas/glass/material breakdown and budget, not just scene totals. [KPP1 accepted-source case and etalon](../../scenarios/vpm-to-npm.md#первый-объект) identify the deliverables, not evidence of a new accepted derived candidate. |
| `maf-npm-to-vpm` | `agr maf-npm-to-vpm --plan` reads the plan only; segment/texture/atlas/stub choices and sheet are manual gaps. Stop for real source/finish and approved atlas choice before writing. | [Vatutino A/B/C report](../maf-npm-to-vpm-1745.md#артефакты-и-маршрут) indexes `segments.png`, paired contour/budget and layout evidence; diagnostic, not site-wide native acceptance. |
| `npm-to-vpm` | ID recovery → per-ID UDIM fit → conversion only after explicit policy for non-fit → readback/checker/package. G22 candidate remains blocked where documented; downstream not measured on blocked inputs. | [G22 receipt](../../../jobs/G22/npm2vpm-1630/RESULT.md) indexes numbered atlas/model sheets, `sheet-<mesh>-0.png` and matched wire/colour. Evidence of diagnosis, not a VPM package pass. |
| `oks-vpm` | Source inventory/split and PartsList Gate 1; lattice plus inset scope; UV/UDIM/UCX/readback; verifier (observe) and package/visual/SINTEZ. Gate 1 and later source ambiguity, sampled finish/sections, and exact-version visual approval are distinct. | [Current stage producer](../../scenarios/oks-vpm.md#show-the-current-stage-d468) returns a hash-bound PNG by stage; stage 3 uses current modelling proposal; readback uses the saved scene renderer. The detached-strip case specifies `overview.png` and `comparison.png` at matched camera with a receipt awaiting review. |
| `ground-npm` | Confirm SPOZU/MAF/Flora scope and pilot; quads → types/downgrade → placement → optimise → exported readback/packaging. Stop before propagating an unaccepted site block or substituting an unknown type. | [Ground card](../../scenarios/ground-npm.md#minimal-contract-ask-once--5-questions-each-with-a-recommendation) asks for a picture of one block before scaling. [Vatutino delivery](../../deliveries/vatutino-site-2026-11-09.md) indexes `spozu_overlay.png`, `covering_differences.png`, `material_ids_top.png` and recorded dispositions; do not infer acceptance of every row. |
| `oks-npm` | Step 0 split → PartsList, first detail and Gate 1 → approved lattice/insets → closure on export → IDs/atlas/package. `package-triangulate` is optional, not a mandatory stage. [Explicit STOP ids](../../../routes/npm-oks.md#stop-points-exact-ids-and-file-names-2229) are not satisfied by elapsed time or a later checker. | First detail geometry against the authorized source/datum/finish, overlay and iso/wire, atlas/ID evidence, export readback and final visual before SINTEZ; [KPP1 status](../../../jobs/KPP1/STATE.md) indexes `outputs/compare-v001/pair_*.png` as same-camera comparisons, not a transferable approval. |
| `oks-npm-lite` | Frozen under D405. No ready card or executable route; name the questions about audience, what to bake, budgets and base VPM, then stop. The skeleton points toward NPM but does not authorize reading it as a lite spec. | No accepted profile/picture contract. `lite-route` is a named gap, not a deleted file or a successful cold run. |
| `ground-vpm` | Confirm exact input authority, PartsList, zero and coordinate facts → surface/relief/skirt/UCX → placement → readback and packaging. Unresolved zero/survey, source conflict, missing types and visual evidence remain stops as applicable. | [Ground VPM evidence checklist](../../scenarios/ground-vpm.md#evidence-checklist): SPOZU overlay, sections/levels, assignments/species/stand-ins, and hash-bound acceptance. [Vatutino delivery](../../deliveries/vatutino-site-2026-11-09.md) indexes section and overlay names for the case only. |
| `library-publish` | Intake/identify/name/QA/register/sheet are one publish command with separate draft gate. Stop on uncertain rights/identity/provenance or missing QA; accept/reject only on Artem's words. | [`sheet.md` / `sheet.html` contact view](../../library/PUBLISH.md) and per-object preview/finding/drop list, digests and `publish.json`. An artifact being tagged draft is not approval. |

## Numeric baseline

| Cell | Tokens before | Reads after entry | Tokens at largest stage | Node | Stage reads (max) |
|---|---:|---:|---:|---|---:|
| `sintez-fix` | 7,290 | 4 | 13,967 | `sintez-uv-drift` | 3 |
| `vpm-to-npm` | 6,686 | 4 | 20,002 | `validate` | 4 |
| `maf-npm-to-vpm` | 8,071 | 4 | 13,454 | `maf-texture-class` | 3 |
| `npm-to-vpm` | 6,287 | 4 | 20,001 | `validate` | 4 |
| `oks-vpm` | 9,741 | 4 | 20,004 | `validate` | 4 |
| `ground-npm` | 9,962 | 5 | 20,000 | `validate` | 4 |
| `oks-npm` | 11,874 | 4 | 14,245 | `validate` | 3 |
| `oks-npm-lite` (frozen) | 3,424 | 2 | 4,157 | `passport` (generic only) | 3 |
| `ground-vpm` | 13,749 | 5 | 18,248 | `validate` | 3 |
| `library-publish` | 6,117 | 4 | 6,506 | `intake` | 4 |

`Tokens at largest stage` excludes the baseline already loaded before that stage; `Stage reads (max)` can be for a different node. See [scenario-baseline.csv](scenario-baseline.csv) and the [read ledger](read-ledger.csv) for all inputs and per-response counts; neither includes arbitrary work-product bytes. The [measurement notes](method.md) explain where this deterministic baseline does and does not speak for a real OpenCode turn. It is **not** evidence of passing the future real-data budget.
