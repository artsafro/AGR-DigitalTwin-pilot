# ICM inventory — stage 0 of #2328 (#2329)

**Pinned `origin/main`: `412ae6b58e9096296af21f569ac9acaa8226a96a`.** Read-only study of the repository and installed consumers. Only the files in this report are new.

## Выжимка для Артёма

Опись охватывает **4 232 файла и 126 областей**, с последним изменением на линии `main` и входящими ссылками. Нашлись ссылки не только в документах: в тестах, хуках, картах владения, OpenCode, DSH и скриптах доски. У **426** файлов не найдено входящих ссылок в проверенном наборе; это не доказательство ненужности. **К удалению не предлагается ничего.** Два отчёта в `docs/research/` по-прежнему служат входами в рабочие сценарии.

Фактические числа обвязки отличаются от оценки в карточке: установленный OpenCode получает **23** инструмента `agrpilot`, сервер AGR Tools регистрирует **86** инструментов (OpenCode явно разрешает четыре), а `agr --help` показывает **34** строки, из них **29** разных доступных имён команд по справке. У OpenCode уже есть тонкие вызовы ядра для подготовки сцены и обмера FBX, но часть логики стен и приёмки фрагмента ещё живёт в обвязке. Переносить всё разом нельзя: одни и те же имена обслуживают разные договоры и клиентские разрешения.

Замер покрывает **10 сценариев и 169 узлов**, включая 80 веток с решением Артёма. У каждого из девяти готовых сценариев получается **4–5 чтений после `AGENTS.md`** до этапа при общепринятом холодном маршруте отчёта; замороженный NPM-lite доходит лишь до остановки. В **50 узлах** даже репозиторные материалы этапа превышают 8 000 токенов при чтении целых указанных файлов. В типовом `oks-vpm` до этапа — **9 741 токен и 4 чтения**; самый тяжёлый узел `validate` — **20 004 токена на этапе**. Это воспроизводимый замер контента репозитория, не расход модели: реальный сеанс дополнительно читает файлы объекта и может резать источники по страницам.

**Предлагаю согласовать один пилот:** `AGENTS.md` → индекс → договор конкретного этапа OKS VPM для типового этажа. В договоре: точные входы, что не читать, команда, выход и одна проверка либо остановка с картинкой. Источники правил, команды и текущие маршруты пока остаются на месте. Только после сравнения на одних входах решать, какие части OpenCode передать в существующее ядро, что оставить клиенту, и как повторить путь в DSH. На этом этапе требуется одобрение предложения, а не разрешение начать перенос.

## Report index

| Item | Artifact |
|---|---|
| Tree, role, change date, inbound witness | [Areas](areas.csv) · [one row for every tracked file](inventory.csv) |
| Consumers and evidence boundary | [Incoming references](references.csv) · [external source fingerprints](operations.md#external-sources) · [board cron consumers](operations.md#cron-consumers) |
| Operation, owner, overlap, OpenCode dispatch | [Operation map](operations.md) · [installed MCP catalog](operations.md#mcp-catalog) · [`agr` dispatch help](operations.md#agr-cli) |
| Every scenario, stage, stop, evidence and cost | [Routes and picture index](#scenario-routes-evidence-and-cold-context-baseline) · [per-cell summary](scenario-baseline.csv) · [all nodes](scenario-stages.csv) · [decision branches](decision-stops.csv) · [per-read measurements](read-ledger.csv) |
| Proposed agent path and migration map | [Proposal for approval](#proposed-agent-path-and-migration-map) |
| Pinned inputs, what the evidence means and replay instructions | [Method](method.md) |

The two large CSVs can be downloaded as raw files if GitHub suppresses its inline table preview. Filter `references.csv` by `target` to see the consumers of a path; filter by `consumer_kind` to separate tests, hooks, maps and outside consumers. Use the report to decide what to inspect, not as authority to remove an unreferenced file.

## Scenario routes, evidence and cold-context baseline

Source: `412ae6b58e9096296af21f569ac9acaa8226a96a`. [Scenario stages](scenario-stages.csv) joins the actual sequence emitted by the repository's decision-tree consumer (entry, pre-stage and skeleton nodes) with command, owners, manual gaps and token counts. [Decision stops](decision-stops.csv) lists each `ARTEM` branch, trigger, next node and required picture, not a claim that each branch fires or that its picture has been produced. `next=stop` means the dependent work cannot proceed; other `ARTEM` branches must still be routed to the operator. Technical refusals and `AGENT` branches are not user approvals.

### Evidence and route status by scenario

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

### Numeric baseline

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

## Proposed agent path and migration map

Pinned main: `412ae6b58e9096296af21f569ac9acaa8226a96a`. This is a proposal, not a move manifest or authorization to delete. Test the first pilot on OKS VPM before changing an entry point. No new parallel rules ledger.

The repeating unit is **one scenario stage on one versioned job input**. A job passport binds the stage; a stage selects its rule, existing command and output; the result is a receipt or a current, user-bound picture. `jobs/<ID>/job.yaml` and exact input/output evidence determine state, not a chat's last sentence. The system map's nouns are `cell`, `stage`, `decision`, `job/input`, `command/host`, `receipt`; its repeating verbs are route, bind, inspect/build-on-copy, validate, ask/record, package. Registry/skeleton/decision nodes are live; legacy material is a reference shelf; NPM-lite is a declared unwired stage, not proven-dead content.

```text
AGENTS.md                            entry and hard constraints; one scenario pointer
  docs/scenarios/INDEX.md            generated per-cell and per-stage index (proposed)
  docs/scenarios/<cell>/<step>/CONTEXT.md
                                      generated contract: inputs + rules, keep-out,
                                      exact command, output, one verification/STOP
  docs/{domain,decisions.md}         unchanged authoritative rules
  routes/                            current trails stay until consumers switch
  jobs/<ID>/{passport.json,job.yaml} current run state and immutable receipts by version
  src/ + tools/ + adapters/          existing implementations and stable command names
```

Two post-entry reads in the proposed path: a single index response yielding the exact stage path, then that stage contract. Its selected rule and run inputs count **at the stage**. There is no new folder hierarchy for model geometry or a blanket repo migration. A combined contract can point to a second executable rather than copy it; where an existing process has two independent checks, a stage split or one aggregate check requires approval, never removing a mandatory check.

| Old path or operation | Proposed new path or disposition | Role | Referrers / proof before any switch |
|---|---|---|---|
| `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` | Keep paths; after pilot, point to `docs/scenarios/INDEX.md` as the stage index rather than add another entry ladder | Route | Agent loaders, `tests/test_skeletons_1546.py`, `tests/test_one_door_1895.py`, `docs/agents/agents-reference.md`; preserve mandatory policy at entry. |
| `docs/scenarios/scenarios.json` | Keep path, propose making it the stable scenario/contract generator input; add exact stage links by ID, not duplicate rules | Route | `tools/hooks/scenario_router.py`, `tests/test_scenario_router.py`, `tools/state/entry_budget.py`, `opencode:tools/agr_workflow.py:412`. Verify trigger behavior, allowlisted `job_reads`, and schema compatibility. |
| `docs/agents/{SKELETONS.md,skeletons.json,SKELETONS-stages.md,decision-trees.json,decision-trees/}` | Keep authoritative machine paths; project an index and read-limited stage contracts into `docs/scenarios/` without copying rules or adding a second editable spec | Route / contract | `skeleton_guard.py`, `decision_trees.py`, `docs/architecture/*`, `jobs/*/skeleton.json`, `tests/test_decision_trees_2039.py`. Preserve stage IDs, order, skip/return, optional `package-triangulate`, and artifact contracts. |
| `routes/npm-oks.md`, `routes/site.md`, `docs/scenarios/oks-vpm.md` and Ground cards | Pilot a generated `docs/scenarios/oks-vpm/<step>/CONTEXT.md` first; no default redirect. Keep all source paths while contextual reads and Gate 1/STOP bindings are proven equivalent. | Route / contract | `docs/agents/skeletons.json`, scenario registry, `tools/state/entry_budget.py`, `tests/test_kpp1_route_retired_2020.py`, `tests/test_route_branches_1375.py`, OpenCode lookup. Ground keeps separate stage-skill routing. |
| `docs/research/{sintez-fix-1744,maf-npm-to-vpm-1745}.md` | Keep receipts; after proof, add a stage contract projection in `docs/scenarios/<cell>/<step>/CONTEXT.md` that cites them | Route + work product | Registry and skeleton `trail`; not ordinary old research. Neither plan nor precedent authorizes automatically running a repair. |
| `docs/domain/`, `docs/decisions*.md`, `standards/`, `schemas/` | Keep paths; cite exact sections/decision IDs and schema identifiers from each contract | Permanent rules / contract | Quotation verifier (`decision_trees.py`), standards validation (`src/twinqa/profiles.py`), context/route tests and installed readers. No decisions selected or conflicts resolved by this report. |
| `jobs/<ID>/*`, `docs/deliveries/`, case evidence and historical job scripts | Keep paths; project status from versioned receipts, not from relocated copies. Release cut or archival HOLD | Work product / contract | `docs/architecture/*contexts.yaml` `finished_jobs` / `entrypoints`, `tests/test_live_route_imports.py`, links in decisions and cases, cron guards, external Drive links. A result may be the only witness for a rule. |
| `opencode:tools/agr_workflow.py` scene prepare, registry, FBX index / selected measurement | Keep approved client identities and calls; do not move the shared repo readers a second time. Shrink wrapper after verifying cached/uncached/schema parity and same bytes. | Contract / permanent rules | `opencode:opencode.jsonc:12–25`, `.opencode/agents/agr-pilot.md`, `tools/verify_workflow.py`; CWD, interpreter, permissions and stable resource names are consumers too. |
| `opencode:tools/{wall_workflow,wall_planning,body_measure,body_readback,blender_pilot,parts_preview,window_workflow,decor_build,decor_projection,material_ids_review,brick_sample}.py` | Candidate destinations only: existing repo owners listed in [operations](operations.md). First compare scoped IO against `tools/methods/body/`, `src/dt_ai/parts/`, `src/dt_ai/intake/`, `tools/windows/`. Keep session/picture attachment at adapter. | Permanent rules / contract | Preserve `agrpilot_*` facade and `agr` CLI. OpenCode tool handlers, private runtime imports and DSH preset peer must be checked even if no repo path is referenced. No selected copy is authoritative by similarity alone. |
| `opencode:tools/opencode_decision.py`, `dsh:agr-preset/cordis.patch.yml`, `dsh:agr-workflow/SKILL.md` | Keep in client layer; migrate only portable rules into existing repo owners after separate approval, preserve user/session identity binding | Contract / route | OpenCode client actions and DSH runtime/preset loaders; verify current PNG is actually displayed and no stale response is accepted. |
| `src/agr_mcp/`, `adapters/max/agr_tools/`, `src/dt_ai/cli/agr.py` | Keep paths and names; decide per stage whether exposing the same core over MCP is needed | Contract / permanent rules | CLI entrypoint in `pyproject.toml`; installed `agrtools` server and DSH preset; Max runtime bridge and compatibility aliases. Off-trail is not abandoned. |
| `kanban:scripts/` and cron registry | Keep paths. Revisit script and policy links only if a route owner moves, never use a production cron fire as a link-check | Contract | [Cron references](operations.md#cron-consumers), board profiles/shells and [static incoming links](references.csv); scheduled config and runtime success are separate. |

**Approval gates after this report:** (1) endorse the generated, one-index/one-contract OKS VPM pilot or retain the current skeleton-only entry; (2) approve per-family adapter extraction only with same-input parity, exact artifact/session handoff, and an external consumer check; (3) no release split until a pilot and a second object are verified and the removal set is checked against installed consumers. At the later migration step, test case-folded path collisions and preserve old-path consumers until an explicit cutover. This report proposes no path for deletion.
