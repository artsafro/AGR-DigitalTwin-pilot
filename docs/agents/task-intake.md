# Task intake: ask before building (user order 2026-10-22) [D186]

## Who does what

Before code, issues or cards, check sources, decisions and acceptance criteria. For repository work
use the relevant checklist. Resolve technical details independently. Batch up to five material
questions with recommendations.
Keep all mandatory approvals, including user confirmation of Gate 1 before a model build.

For production, run [full intake](#full-intake-task-from-artem). Card workers run [preflight](#preflight-card-worker).
For mixed work apply both sets of requirements.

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
object, profile (VPM / NPM / both / lite), scenario cell, stages, sources, similar etalon (`etalons[]` with stage, path, named_by, date), «Не трогать».

1. Read the sources yourself first, read-only. Check the album, etalon maps and report against the checklist.
2. If production decisions remain open, ask one batch of at most 5 questions, each with the recommendation first and supporting evidence.
3. Record his words verbatim under `## Requirement`, «Не трогать», numeric references, sources per input, acceptance
   picture and fallback.
4. First piece, then the rest: one object, building or facade end to end (target 20–40 min). Get Artem's
   «да» on the picture before repeating the script in parallel. When online, use the opened scene
   and absolute path instead. Apply the [image limits](../procedure/TASK_TO_MODEL.md#check-levels) [D273].
   For OKS NPM, select the piece, site frame, datum and finish references at intake and attach the
   [first-detail comparison](../procedure/production-preflight.md#first-detail) before approval [D460].

## Preflight (card worker)

Verify `jobs/<ID>/passport.json` exists [D397]. Check sources, decisions and card comments. Batch all unresolved
result-changing questions with recommendations before dependent work. Never alter «Не трогать».

## STOP and needs_input replay

For the [D463] shadow pilot only, follow [decision replay](friction-log.md#decision-replay).
Keep urgent escalation and Gate 1. Reuse answers only for identical scope, content, revision and gate.

## Checklist

### Production [D397]

All routes, including AGR Tools (supersedes [D247]).

- Define editable and protected geometry, topology, UV, UCX, IDs, names and objects.
- Identify the reference file, measured parameters and authoritative source per item. Resolve conflicts first.
- Multi-building/part sheets: mark `finish_sheets[].multi_building: true`; record each part's `finish_refs: [{image, bbox, crop}]` (original-image pixel bbox `[left, top, right, bottom]`, top-left origin, right/bottom exclusive), save a crop beside the analysis in external evidence, record the finish read from it in `legend_item`, and give subagent briefs the crop path rather than the sheet name; verify crop content/existence and image bounds before Gate 1.
- Specify profile, package names, destination, acceptance picture, fallback and first piece.

For materials, check [texture method, joints, scale and IDs](agents-reference.md#texturing-intake).

For Ground, MAF, Flora and kernel builds use the matching questions in `docs/grill/`.

### Harness, hygiene and tooling

- Compare one agreed before/after metric on the same task and seed on
  `origin/main` and the candidate. Reuse `tools/state/entry_budget.py --check`, context-diet tests,
  `kpi/readiness`, or `tools/hooks/usage_log.py stats` for command and skill counts.
- For guard prompts per session, `tools/hooks/agent_trace.py --transcript <session.jsonl>` reports
  `Hook denials` from permissionDecision deny/reject. Guard asks are not measured today.

Report the metric. Say how and when it is measured.
