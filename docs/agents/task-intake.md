# Task intake: ask before building (user order 2026-10-22) [D186]

> «Когда я ставлю задачу, агент запускает алгоритм, по которому он меня начинает спрашивать по задаче, перед тем как
> приступать, и потом перегенерировать промпт и этот промпт раздавать ... проанализировать, достаточно ли всего агенту
> для выполнения, и если нужны уточнения, уточнить это заранее, чтобы ускорить выполнение задачи» (Artem, 2026-10-22).

Why: the TEC26 texturing job (jobs/TEC26-OKS, #558–#566) lost ~4 h and many tokens. The inputs were complete (DWG,
facade album, KPP etalon), but nobody asked the production questions before building: agents assumed a geometry
rebuild, KPP cassette joints and solid panels; the real answers (colour only, vertical joints only, Artem's own panel
texture, KPP texel, «если не влезает — аккуратно резать loop/ring») came one by one after wrong renders, while eight
cards ran in parallel on the wrong assumption.

## Who does what

- **Agent that receives a task directly from Artem** (Claude Code / Codex session in this repo, the Hermes
  orchestrator): run the full intake below BEFORE writing code, issues or cards.
- **Card worker** (the task came as a card/issue): run the **preflight** below at the start of the card.

## Check level [D273]

Record `level: fast | standard | full` in the task/card and state the selected level in the first message.
The orchestrator/agent sets it at intake by the [check-level table](../procedure/TASK_TO_MODEL.md#check-levels);
Artem overrides with one word (`fast`, `standard` or `full`). An agent may go up a level with a one-line
reason, never down on its own. Check level is separate from the `level:simple|medium|hard` dispatch label.
A card worker checks the field during preflight; if absent, select it by the table and state why.
Read the worker policy there before choosing readback, review and image evidence [D273].

## Voice and delivery checklist

For substantial work, restate the goal, exact input path and application version, protected scope,
units and measurable tolerance, time budget and output location. Extract these from the request
and project evidence. Clarify only material ambiguities before expensive or irreversible work.
Flag unsupported operations early. Approval of a plan does not accept a result or authorize publication.

Before showing a version, independently reopen the actual artifact and compare it with the accepted
baseline. For FBX and ZIP use the [scoped comparison](../procedure/ACCEPTED_GEOMETRY.md#pinned-task).
List created objects and changed settings, restore temporary settings and check the result.
Give the absolute path, version, verification method, differences, unchecked items and Git state in
Russian. Keep visual acceptance separate. Preserve [accepted geometry](../procedure/ACCEPTED_GEOMETRY.md).

## Full intake (task from Artem)

**Passport first** [D397]: create or open `jobs/<ID>/passport.json` (K1, `schemas/ProjectPassport.schema.json`):
object, profile (VPM / NPM / both / lite), scenario cell, stages, sources, similar etalon, «Не трогать».

1. Read the sources yourself first (read only, 5–10 min): folders, the album/presentation slides that show the
   result, the etalon's maps and report. Ask about production choices, never about a path you were given.
2. Ask ONE batch of at most 5 questions, each with your recommendation first, only what the sources leave open.
   Quote what you already found («в презентации швы вертикальные, шаг ~0,6 м — так?»).
3. Write the task from his answers: his words verbatim under `## Requirement`; an explicit «Не трогать» list;
   numbers for every «как у X»; the source of every input; the acceptance picture; the fallback when something does
   not fit.
4. First piece, then the rest: one object / building / facade end to end (target 20–40 min), a picture to Artem, his
   «да» — only then the same script for the rest, in parallel. When Artem is online, use the opened scene
   and absolute path instead of the picture/render; apply the [check-level image limits](../procedure/TASK_TO_MODEL.md#check-levels) otherwise [D273].
   For the OKS NPM pilot, select the piece and its site-frame, datum and finish references at intake;
   attach the [first-detail comparison](../procedure/production-preflight.md#first-detail) before asking him to approve that piece [D460].

## Preflight (card worker)

Before production work, check that `jobs/<ID>/passport.json` exists [D397] (passport first), then check the card
against the checklist. If an item that changes the result is open and the
sources + `docs/decisions.md` + the card/issue comments do not answer it: block ONCE at the start with ALL such
questions in one list, each with your recommended answer — do not guess and do not discover them one per run.
Items listed under «Не трогать» are never changed «to make it work»; a conflict with them is a question.

For the decision-list shadow pilot [D463], see [STOP and needs_input replay](#stop-and-needs_input-replay).

## STOP and needs_input replay

Keep the existing escalation and Gate-1 approval rules. In the shadow copy, collect only choices Artem must make
(or a source only he can supply), after checking the card, domain rules and recorded answers. For each use one
stable, scope-bound decision key (job/object, subject, revision) across STOP, `needs_input` and the status push.
Record the choice, recommendation, why, first observation time and source ref for each report. Reuse an answer
only when its evidence covers that exact scope and revision; never transfer approvals across changed scope,
content, or a different mandatory gate. Do not combine different decisions just because their wording matches.

Rank decisions blocking the next required step and unable to wait for the normal push as `urgent`; record why,
and route them immediately through the existing channel. Batch other open decisions. The list puts urgent first,
oldest urgent observation first within that tier; otherwise oldest first, with the key as the stable tie-break.
The normal status push uses the same keyed list, not a second request for the same choice. Conflicting records
for a key require reconciliation, not a guessed answer or a suppressed urgent STOP. This is shadow-only until
measured and approved under [D432]; the replay contract is in [friction-log.md](friction-log.md#decision-replay).

## Checklist

Common:
- Passport [D397]: the task's `jobs/<ID>/passport.json` (K1, `schemas/ProjectPassport.schema.json`) exists or is
  created at intake, on every route, not only AGR Tools (supersedes the scope of [D247]).
- Scope: what changes, what must NOT be touched (geometry, topology, UV, UCX, material IDs, names, other objects).
- Etalon: «как у X» in numbers — which file, which parameters (texel, tile size, map types, naming, palette).
- Inputs: which sheet / slide / file is the authority per item; which one wins on conflict (e.g. DWG `_R1` vs PDF).
- Multi-building/part sheets: mark `finish_sheets[].multi_building: true`; record each part's `finish_refs: [{image, bbox, crop}]` (original-image pixel bbox `[left, top, right, bottom]`, top-left origin, right/bottom exclusive), save a crop beside the analysis in external evidence, record the finish read from it in `legend_item`, and give subagent briefs the crop path rather than the sheet name; verify crop content/existence and image bounds before Gate 1.
- Output: what is delivered (VPM / NPM / both, package names, where) and the picture it is accepted by.
- Fallback: what to do when it does not fit or the source is silent.
- Pilot: which piece goes first.

Texturing (VPM UDIM / NPM atlas):
- Colour only, or may faces be cut (only loop/ring at joints)? How is the below-ground perimeter drop textured?
- Panels: joint direction (vertical / horizontal / grid), step, width, phase origin (±0.000, panel corner).
- Texture source per finish: Artem's texture / etalon tile / flat RAL; same RAL = the etalon's colour.
- Texel px/m and tile size (VPM 2048/4096); NPM atlas size, joints ≥ 1.5 px.
- Mixed material IDs (roof + frame + plinth in one ID): split by region without changing geometry?

Harness / hygiene / tooling tasks (issues touching `docs/agents/`, hooks, guards, evals, procedures, `tools/`):
- Before/after metric: ONE measurable number the change must move, agreed at intake. Examples: cold-entry
  tokens (`tools/state/entry_budget.py --check`, as in #1015), subagent / skill / command calls
  (`tools/hooks/usage_log.py stats --days N`), turns or wall time on a reference card, failing tests. Guard
  prompts per session: hook denials are counted by `tools/hooks/agent_trace.py --transcript <session.jsonl>`
  (the `Hook denials` field, from `permissionDecision` deny/reject in the transcript); guard asks are not
  measured today. Say how and when it is measured (on `origin/main` before, on the branch after; which
  command, which card / seed).
- Reuse an existing measure where one exists — the readiness evaluator `kpi/readiness/…json` (hermes_kanban),
  `tools/hooks/usage_log.py stats` (subagent / skill / command counts), the context-diet test
  `tests/test_context_diet.py` — rather than adding tooling.

Other areas (Ground, MAF, Flora, buildings through the kernel): add the questions their grillings
(`docs/grill/`) showed were missing.
