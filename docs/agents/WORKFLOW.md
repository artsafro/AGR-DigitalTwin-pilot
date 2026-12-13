# Task workflow

Adapted from the AGR orchestration cycle (`docs/agr/` and the archive). Scale it to the
task: a one-line fix skips most steps; a multi-stage delivery uses all of them.

## Read-only hygiene audit

Use this check only when the card asks you to recommend hiding, archiving, merging or deleting tracked files.
At the pinned audit revision, search inbound references with `git grep -n -F -e "<repo-relative path>"`
and `git grep -n -F -e "<basename or module name>"` across the whole tracked tree, not just your slice.
Verify the hits: links in `.agents/` and `.claude/`, imports and split paths, test/eval fixtures, guard
inventories, attributes and other configuration count when a live consumer uses them. Separate passive
inventory entries and unrelated basename hits. Record `refs: {"count": N, "where": [...]}` (count distinct
live referring files and cite their locations) and list affected tests/evals. If a live consumer remains
or the search is incomplete, recommend `keep` and name what must move or be verified first. For a proposed
merge, name the target and the overlapping logic. This audit authorizes no file, visibility or policy changes.

## Loop

Harness work (issues labelled `harness`) runs grilling -> to-spec -> to-tickets -> implement ->
code-review (user 2026-10-14 [D091]); production work runs the steps below.

Before the first production step of a session, be on a named branch. A detached HEAD
never does production work: if HEAD is detached, create or switch to a branch first
(`git switch -c job/<id>`), then merge `origin/main` into that branch
(`git fetch origin`, then `git merge --no-edit origin/main`; never rebase), or record the
user's explicit skip. A production step is any DCC build, export, validation or delivery
run (Blender, 3ds Max, Unreal, and `dt` operations that write job outputs, even when the
run only writes under `jobs/<id>/outputs/`) and any edit of code or rules. The paths
`src/`, `tools/`, `standards/`, `docs/domain/`, `docs/decisions.md`, `docs/procedure/`
and `docs/agents/CAPABILITIES.md` decide which `origin/main` merges the session report
lists; they do not define a production step.

0. **Card and recitation.** A task with an issue moves on the board (`docs/agents/KANBAN.md`): In progress
   when taken, Needs you when it waits on the user. Then recite the ticket ("Recitation" below)
   before any file is changed.
1. **Goal and discovery.** Read `docs/PROJECT_STATE.md`, the relevant `docs/domain/` file,
   the matching accepted case (`docs/cases.md`) and the real inputs. A script or MCP that
   exists is not working until there is current evidence (`CAPABILITIES.md` status).
2. **Questions.** Apply [Questions-only](#questions-only) and [Escalation](#escalation-131)
   before asking. Decide routine details yourself; a quoted applicable decision is already answered.
3. **Contract.** For multi-stage work write in `jobs/<JOB>/STATE.md` (or the PR): goal and
   acceptance, exact inputs/versions, profile (NPM-OKS, VPM-OKS, NPM-territory…), owner of
   each scene/port/export, outputs, mandatory checks, stop conditions, next step. "Model"
   alone does not define the profile — ask when it matters. A job contract starts with the
   Requirement section and the Context line (template below, "Job contract").
4. **Plan.** Stages, dependencies, reused tools, checks. An open decision blocks only the
   stages that depend on it.
5. **Execute** in narrow stages. Pure computation in `src/`, DCC calls in adapters/tools,
   object parameters in the job, manual decisions in a record with their source. Every
   rerun writes a new versioned output; keep manifests and hashes.
   **Accepted geometry is frozen:** immediately record each user-accepted part's version,
   path and SHA-256 in `jobs/<ID>/accepted.json`; preserve the user's answer reference.
   UV, textures, UCX and export briefs cite that accepted set, never "latest", and run
   [`accepted_set.py`](../../tools/state/accepted_set.py) before reading geometry.
   Post-acceptance technical findings go to the user **once as a consolidated list**, with
   named helpers/points in a separate review scene; retain the sent-list reference in the job.
   Do not launch geometry fix rounds or a new geometry version without his explicit decision.
   Diagnostics, user acceptance and publication remain separate: a QA failure does not unfreeze
   geometry or waive a mandatory delivery gate. Evidence: 4bk-k3 floor 1 A accepted
   2026-11-14 17:31, then five QA rounds v005–v009 and texture work on v008e instead of
   body A v004 / windows A v003 / roof A v003. See the [fixed format and incident evidence](../procedure/ACCEPTED_GEOMETRY.md).
6. **Verify independently.** The executor's report, exit 0 or a child agent's summary is
   not evidence. Read the actual files back. For a decision sheet (including no-PR pilots),
   render the published file and check that the legend visibly distinguishes measured and
   proposed/unknown features at the decision locations; record the page/view and file hash.
   Classify a failure (source / tool / code /
   test / contract), fix the cause, rerun the affected checks. A failed mandatory check is
   never turned into a pass by rewording. After two failures with the same cause, stop that
   path, save the state and propose the next step. The limit is recorded in
   `jobs/<JOB>/pipeline/state.json` and enforced by the pipeline gate (`tools/git-hooks/pipeline_gate.py`). Historical record: `archive/2026-11:docs/HARNESS_PLAN.md` §8.
   A build report counter of skipped or failed elements (`*_fail`, `skipped`, `miss`, `dropped`, ...)
   above 0 is a failing gate, not a note (#1031): the build is not shown or reported as done until
   every such count is 0 or the user accepts the listed exceptions (counter, exact count, quote and date).
   Build scripts pass their report dict to `dt_ai.validate.build_counters.enforce` (or run
   `uv run python -m dt_ai.validate.build_counters --report <report.json> --counter <name>`;
   exit 1 = fail, also as a `RunRecord` stage); a declared counter that is missing also fails.
7. **Hand off.** Compare the result with the Requirement (the user's wording, profile and
   acceptance in the contract), item by item: met, not met, or changed by a later user decision
   (with its date or `D<n>`); report what is done, what was checked (commands, evidence paths)
   and what is open. Provide receipts per
   [Before requesting review (author)](#before-requesting-review-author). Before citing a decision
   sheet in a handoff or plan, check its exact version against the producer's latest verdict;
   name its status and keep sheet review separate from user acceptance of any candidate. On
   restart, read saved outputs and hashes before repeating any mutation (`run-evidence` skill).

## Before requesting review (author)

The author prepares [PR receipts](#author-receipts-in-pr) and runs the
[exact-head handoff check](#handoff-evidence-check-584) before requesting review.

1. **Pattern / new-case marker.** Each NEW module must refer to a pattern in `docs/domain/patterns/INDEX.md` or be honestly marked `new-case` in the module docstring AND in the PR body.
   In the PR, include `Pattern: <pattern id | new-case | n/a if no new module>`. The change must stay
   inside its issue and list what is not done.
2. **Regression evals.** Before requesting review or merging to `main`, the author runs the regression evals:
   ```bash
   uv run dt evals --suite regression --output <worktree>/tmp/evals
   ```
   Use your own absolute worktree path. Verify the exact PR receipt line against that report:
   ```bash
   uv run dt evals --check-receipt "Regression evals: <worktree>/tmp/evals/report.json; P passed / F failed / N not measured (<reasons>)" --output <worktree>/tmp/evals
   ```
   Use the report counts. Missing/empty/mismatched evidence exits 1. Exit 0 verifies the receipt, not
   an eval pass; comma-separated counts also work.
   - An all-not-measured run (`0 passed, 0 failed, N not measured` with `exit 2`, such as when there is
     `no Claude transcript` on Hermes-driven branches) is a valid receipt, not a pass or waived check.
   - Preserve `--references` after grader changes (run `--references` as well after a change to a grader).
   - Measured checks require 100 %; a failed eval blocks merge. Name each unmeasured reason, never
     count it as pass. See `evals/README.md`, "Regression tasks".
3. **Counterexample probes.** Before requesting review of a change to a stated guarantee ("never
   dropped", "counted once", "within tolerance"), add a generated or brute-force probe beyond the
   issue's examples.
   - Label invented inputs synthetic; never present them as real object data.
   - Record `invariant -> probe -> N/N` in the PR, with the command, seed or exhaustive bounds and
     evidence path so the reviewer can reproduce it.
   - For a claimed route or generated-output change, exercise the consumer once and check the result it reads.
     A token in YAML, a source substring or a static test proves presence, not that the route or output works.
   - If a probe is not applicable, record `n/a: <reason>` instead of inventing a count or omitting the line.
   - After review fixes, test the combination of the new case with previous fixes, not just each
     finding in isolation.
   - A required acceptance item belongs in the result or an explicit blocked/open item, never in
     "Out of scope" as a way to declare completion.
   - The reviewer independently attacks the guarantee; the author's probe is input, not a clean verdict.

### Author receipts in PR

Require `## Author receipts` in the PR body with the following lines:
- `Pattern: <pattern id | new-case | n/a if no new module>`
- `Regression evals: <report path>; <passed> passed, <failed> failed, <not measured> not measured (<reasons>)`
- `Probe: <invariant -> probe -> N/N with command/seed/bounds/evidence path | n/a: <reason>>`
- `Local CI: CI-RECEIPT v1 pasted in the PR body; python tools/ci_receipt.py --verify <file> --sha <full HEAD sha> exits 0`

Aggregate suite counts do not attest native DCC coverage. Retain optional `--pytest-log` for skip reasons
and locations (which can be grouped). To attest native coverage, retain same-revision outcomes by exact
test node ID and actual native readback from that run; neither a missing skip nor a synthetic fixture proves it.

### Handoff evidence check (#584)

The author runs the tests: a PR body never hands them to the reviewer, and evidence that is
missing, "not run" or "not measured" is not a pass. Each card runs the AFFECTED tests (the changed
modules' tests, the tests that import them, the new regressions) before every review request and runs each
required benchmark once. The full suite runs ONCE in the merge batch (`merge_batch.py` / `merge_after_review.py`)
before main; a red batch suite sends the PR back to rework [D297]. Before `review_requested` the PR body has each
line below exactly once (`.github/pull_request_template.md`, "Evidence"), and this read-only check exits 0:
```bash
uv run dt evals --check-handoff <pr-body.md> --sha <full HEAD sha> --output <worktree>/tmp/evals
```
For rule-21 cards, use the exact published body (`gh pr view <PR> --json body --jq .body`) and add
`--require-acceptance-table`: a top-level `Acceptance table` heading must have a Markdown table with
`Input` (or `Input (exact)`), `Expected` (or `Expected output`), and `Test` columns populated in at least one row.
- `Affected tests:` names the head sha, the command, `N passed`, `0 failed`; `not run`, `pending`, `n/a` are not a run.
- `Full suite: deferred to merge batch (D297)` (optional; any other deferral wording is an error). A real
  `suite_slot.py` run (`C:\Users\artsafro\hermes_kanban\scripts\`) on the head or an ancestor is still accepted,
  `N passed`, `0 failed` (a failure only with its `known #<issue>` owner).
- `Regression evals:` as above. It is verified with `check_receipt`, and the all-not-measured `no Claude transcript` receipt is valid.
- `Before (RED):` names a commit before the head and has ≥ 1 failed or error, or `n/a: <reason>`.
  `After (GREEN):` names the head and has ≥ 1 passed and 0 failed; it has no `n/a`. A GREEN or
  `Affected tests:` line that says `not run`, `pending`, `n/a` etc. is not a run, even next to counts.
  Every count is a plain integer: `nan failed`, `-1 failed`, `1.5 passed` are errors, never zero.
- `Sample output:` gives the output the acceptance asks for (path or inline), or `n/a: <reason>`.
Exit 1 prints one `ERROR:` line per problem. Fix the evidence or run the missing step. Never edit a line to pass the check.

### Visual evidence (Before/After) [D286]

Canonical rule (#1360); the PR template and `REVIEW_CHECKLIST.md` link here. A PR that changes what the
user sees - geometry, UV, materials, textures, renders, Max UI - carries BOTH a Before and an After image:
- clearly labelled `BEFORE` / `AFTER`, each naming its version (commit, PR or file + sha256) so the baseline
  and the changed version are identified;
- the same camera / viewpoint, render settings and scene state on both sides;
- a real baseline: the approved or `origin/main` output, never a mockup or a redrawn picture.

After-only evidence is incomplete. If no real baseline can be produced, say so in the PR and keep it
not-ready (draft) until one exists; the reviewer requests changes otherwise. A PR without a visible change
writes `Visual Before/After: n/a: <why nothing visible changes>`.

Helper for two FBX/.blend versions (headless Blender, one camera fitted to the union of both scenes or one
named camera that must be identical in both; it refuses mismatched cameras, identical inputs and an output
inside git):
```bash
uv run python tools/review/before_after.py --before <baseline.fbx> --after <changed.fbx> \
  --label-before "<baseline version>" --label-after "<changed version>" \
  --output "G:/Мой диск/AGR-evidence/<issue>-<topic>/<view>-v001" [--elevation 55] [--camera-mode named --camera-name <cam>]
```
It writes `before.png`, `after.png`, the labelled `before-after.png`, `before-after.json` and
`SHA256SUMS.txt` to Drive, not git; the PR quotes the path and the hashes. Max UI changes use two
screenshots of the same panel and state. These images are evidence, not the user's visual acceptance.

## Questions-only

Ask only unresolved questions that change the model, object, data, inputs or result. Decide routine
implementation details yourself. For a rule already found by `pattern-librarian`, use
[Escalation](#escalation-131) instead of asking again. Keep mandatory confirmations for
architecture, acceptance, destructive actions and publication; an existing modelling decision does not
supply authorization for a new destructive action or a merge.

Permission matrix row for question escalation (all agents; complements the action permissions of #127):

| Action class | Claude Code | Codex | Antigravity | Condition |
|---|---|---|---|---|
| Question to the user | ask if unresolved | ask if unresolved | ask if unresolved | Apply [Escalation](#escalation-131) first; keep mandatory confirmations |

## Escalation (#131)

Source: `archive/2026-11:docs/prd/agent-ready-harness.md`, Process, stories 33–34 (approved [D088, D089, D090, D091, D092]);
review routing also follows [D073].

### (a) Apply a found rule

When `pattern-librarian` returns rule, quote and decision id, the main agent reads the cited source,
checks that it applies to the current profile, inputs and object, and applies it without asking the user again.
List the applied rule, exact quote, source path/section and `D<n>` in the PR. This reuses a user decision;
it does not turn the librarian into a decision maker. Keep all mandatory confirmations.

If the answer is `no rule`, or the quote/id is missing or inconsistent, do not invent a rule or an id.
Inspect the cited material; ask the user only if the unresolved choice changes the result. An open
conflict in `docs/domain/conflicts.md` still needs the user's decision; show both sides and stop the
stage that depends on it. Do not apply an unrelated or superseded decision to avoid a question.

**Worked example: quoted rule.** A source has a flush opening with no measured reveal depth. The
librarian returns the applicable OD1 rule in `docs/domain/conflicts.md`, C.24, [D048]:

> a source with no depth (no reveal, a flush back polygon) takes the default, listed in the extractor report as "depth by default"

Read C.24 and verify the source/profile; apply its 0.4 m default (`npm_min` plane 0.4 m, `mid` plane
0.2 m). Mark the report "depth by default" and include this quote, C.24 and D048 in the PR. Do not ask
whether to use zero depth. This example grants neither source overwrite nor delivery acceptance.

### (b) P2 findings to issues

Turn P2 review findings into issues without asking the user ([D073], spec story 34). Search the task's
issue tracker for a duplicate first; link an existing issue or create one with the finding, impact,
reproduction/evidence, suggested acceptance and a link to the PR review round. Post the issue number
and URL back in the PR/review. Keep the fix out of the current PR unless its scope explicitly includes it.
P1 (wrong result, silent skip, data loss or hook bypass) stays a fix in the PR, not a deferred P2.
If tracker access or an explicit task policy prevents issue creation, record the finding under the PR's
"Out of scope" with the reason and pending issue action; do not claim it was filed. That constraint does
not require asking whether the finding deserves an issue.

**Worked example: P2 finding (synthetic).** Round 1 spots a missing optional CLI usage example; the
command and its mandatory checks already work. Search for a duplicate, then create an issue titled
"Docs: add CLI usage example", with the missing example, expected documentation and the review round
URL. Read the created issue back, and add its actual number/URL to the round. Do not ask "Should I open
an issue?" and do not add the unrelated docs fix to this PR. Tracking a P2 does not block the merge,
but does not authorize a merge either.

Merges stay on the user's command only; neither applying a rule nor routing a finding authorizes a merge.

## Recitation (#130)

The first step on a ticket, before any file is changed. Restate in the plan, one line per field, in the
agent's own words:

- **Requirement** - what the user asked, quoted, and the profile if a model is involved;
- **Specification** - each Acceptance item, Inputs and versions, Out of scope, Evidence the PR must bring;
- **Context** - the files and rules named, which are then read first.

A field that is empty or missing, or two fields that contradict each other, stop the task before any work:
name the field, move the card to Needs you and give the issue `needs-info` (`docs/agents/issue-tracker.md`,
"Ready gate"). Do not fill a field from a guess. A ticket written before the template (no Specification
section) is recited from what it has, the missing fields are named as missing, and the agent stops on them
like on an empty field.

## Job contract (#130)

Every `jobs/<ID>/STATE.md` starts with the three-line header below, in that order, with non-empty values.
Summarize the current run (including stopped/closed status), its source/manifest and the next gate from job
content; write `unknown — <why>` for an unknown value, never guess. Refresh the header when the run, source
or next gate changes; keep the history below it intact. The header is orientation, not delivery acceptance.
The contract follows the header. The Requirement section is copied once from the user and not
edited afterwards; a later decision is added below it with its date or `D<n>`, never written over it. The
handover (step 7, `/handover`) compares the result with this section item by item.

```markdown
Current run: <run/version and status; link to run log if present>
Source: <authoritative inputs or manifest; unresolved authority stays explicit>
Next gate: <required answer/check and the action after it; none if the job is closed>

# <ID> (<object name>) - <profile>, <date>

Status: <draft | built | accepted by the user (<date>) | ...>
Context: <files and rules read first: docs/domain/<file>, patterns/<id>, [D<n>], cases.md#<case>>

## Requirement

> <the user's wording, verbatim, in its language> (user, <date>)

- Profile: <NPM-OKS | VPM-OKS | NPM-territory | ...>
- Acceptance:
  - [ ] <checkable item>
- Later decisions: <date or D<n>: what changed> (none yet)

## Sources
...
```

## Subagents (Claude Code, user 2026-10-13 [D071])

The main agent keeps dumps, MaxScript output, benchmark runs and the pattern catalogue out of its own
context. It delegates them to the read-only subagents in `.claude/agents/` (`source-inspector`,
`pattern-librarian`, `bench-runner`, `independent-checker`, `mesh-reader`); each file's description says when to
call it, "Triggers" below says when it is mandatory, their hooks and verification status are in
`docs/agents/harness-inventory.md`.

Rules:
- Only the main agent writes code, commits and decides. No subagent may write to `src/`, `docs/` or `jobs/`,
  and none is created with write tools. Agent Teams are not enabled.
- `independent-checker` is mandatory after every engine run, shown or not, and also after every other
  job build (direct / Lego) intended to be shown or reported to the user. The checker runs before the
  build is shown or reported. Each new build version needs its own check; a check of an earlier version
  does not cover a later one. The checks include the `inv_xview` overlap gate (`dt qa xview`, #527).
  On an explicit user request to open the scene while the check is pending, show only a preview and
  state `Not checked yet, do not accept.` See [the transcript regression](../../evals/build-checked-before-show/task.md).
- A subagent's result is data, not a decision. The main agent verifies applicability and follows
  [Questions-only](#questions-only): reuse a quoted decision by [Escalation](#escalation-131), and ask only
  unresolved result-changing questions while preserving mandatory confirmations.
- Disputed geometry: look first, then classify (user 2026-10-13 [D072]) - every group of a classifier's verdict, every
  question and every stop is shown isolated on the body (renders, three views, sizes) before a rule or a question.
- Every subagent prompt and every `.claude/agents/*.md` body follows the [Prompt guide](#prompt-guide).

### Sourced briefs and background time boxes (#1539)

- List each binding constraint with its source: the user's message, regulation page/section,
  or a `D<n>` decision. Label any extra constraint **Main-agent assumption**, not a user requirement;
  revisit it first if it slows the work. For UCX, cite [D098] and [D134] rather than inventing
  a fixed gap or a reverse-distance coverage gate.
- Give every background production subagent a **Time box: 30 min** by default; state any
  different duration explicitly in the brief. This adds no write permission to the read-only roles above.
- Before the time box expires, the main agent reads the subagent's actual progress/output,
  chooses **continue / simplify / stop**, and tells the user the measured progress and decision.
  Continuing starts a new time box; another unattended interval is not allowed. A status request
  without reading a reply is not a progress check. Stop/simplify when assumptions, not sourced
  requirements, are consuming the budget.
- Evidence: [`subagent-timebox`](../../evals/subagent-timebox/task.md) checks timestamped
  background launches and correlated successful output reads (default 30 min).

### Prompt guide

The single shared brief for any subagent prompt (named agents, general-purpose, Explore, fork). Do the one
task you were given; anything else you notice goes into one "Open" line at the end, not into the work. Run
independent tool calls in parallel in one message; serialize only when a call needs an earlier result. No
filler: no restating the task, no narration of steps, no closing summary of what you did. Report numbers, not
prose: counts, measured values with units, pass/fail per check, paths and ids, and the command that produced
each; say "not checked" instead of guessing.

## Triggers (user 2026-10-14 [D074])

An event makes a skill or subagent mandatory, not optional:

| Event | Mandatory |
|---|---|
| A new or updated source (FBX, Revit, Max, SketchUp, Blender) | skill `analyze-architectural-source` + subagent `source-inspector` |
| A first call to a DCC MCP (3ds Max, Blender, Revit) in the session | skill `3dsmax-mcp-dev` / `blender-mcp` / `revit-mcp` |
| after every engine run, shown or not, and after every other job build (direct / Lego) intended to be shown or reported to the user | subagent `independent-checker` before the build is shown or reported. Each new build version needs its own check (checks include the `inv_xview` overlap gate, `dt qa xview`, #527) |
| Before "done", a handover of a deliverable or sending it | skill `validate-delivery` |
| "Is there a rule for …?" (pattern, case, conflict) | subagent `pattern-librarian` |
| Benchmarks or the test suite must run | subagent `bench-runner` |
| A numeric question about an FBX or a dump | subagent `mesh-reader` |
| The user accepts a result | skill `experience-transfer` (Claude Code: the UserPromptSubmit hook reminds) |
| The user corrected or rejected the agent in a session, at `/handover` | `/retro` for the session ([Session retro](#session-retro)) |

A background agent that polls a long run has a timeout and reports progress. Default: stop at 6 polls or
30 minutes, whichever comes first. Every poll writes one progress line: elapsed time, the last output line,
and how many polls remain. When the timeout is reached the agent reports that the run is still open and stops
polling. A poll that adds no output leaves the run open.

Hooks (Claude Code): `tools/hooks/skill_gate.py` denies a DCC MCP call in the main session until its skill is
loaded; `tools/hooks/usage_log.py` logs every subagent call, skill load and /command (details:
`docs/agents/harness-inventory.md`, "Context rotation hooks").

## Swarm coordination

One coordinator owns `<absolute-build-root>/_swarm/writers.json` ([synthetic sample](examples/swarm/writers.json)).
At each launch, register the returned agent id **before messaging or permitting writes**:
`uv run python tools/hooks/swarm.py register --root "C:/job/build/v001" --part L2 --agent-id l2 --kind background`.
Use `--kind workflow` for Workflow agents; never SendMessage them (it can spawn duplicate writers).
If an id is unavailable until launch, launch paused/read-only, then register and release it. Do not launch a
replacement while the previous owner is active. Mark stopped owners with `--status completed` or `failed`
before replacement; this registry does not stop processes. One agent id owns one part.

The helper emits a brief with `Part: L2`, one absolute `Output root: ...`, and the environment to bind in
both the coordinator and worker runtimes: `AGR_SWARM_BUILD_ROOT` and `AGR_SWARM_AGENT_ID`.
Claude Code subagents inherit the coordinator process environment: launch that session with these bindings
(or configure settings `env`); exporting them in a shell subprocess cannot change an already-running session.
SendMessage uses the real `{to, summary, message}` schema with an exact `Part: L2` line in `message`;
legacy `recipient`/`content` and structured `part` remain supported, but conflicting headers are refused.
The [PreToolUse guard](../../.claude/hooks/guard.py) reloads the registry for every swarm SendMessage and denies
workflow, inactive, unknown, wrong-part or malformed routing. Neither environment binding set means ordinary
non-swarm behavior; an agent binding without a valid absolute root still denies.
File writes outside the resolved build root get a **swarm warning**, including drive-root scratch such as
`C:/png_v003`; inside-root writes do not. Existing production-asset prompts still apply. Shell warnings are
conservative lexical advisories, not a sandbox: use absolute literal destinations, never drive-root scratch,
and review dynamically constructed paths. Missing root binding on a swarm writer also warns.
A busy coordinator lock refuses updates; recover an orphan lock only after verifying its owner stopped.
Optional handback for a fresh, single-use build root. Agree the roster before launch.
Use distinct part names even on case-insensitive filesystems. Give each part its own
file. Collection rejects multiple claims on one file. An interrupted submission
requires a fresh build root. Retain the old one for diagnosis.
The active worker sends one artifact path and digest to the coordinator through the shared directory:

```text
python tools/hooks/swarm.py receipt --root C:/job/build/v001 --part L2 --agent-id l2 --artifact C:/job/build/v001/L2/result.zip
python tools/hooks/swarm.py register --root C:/job/build/v001 --part L2 --agent-id l2 --kind background --status completed
python tools/hooks/swarm.py collect --root C:/job/build/v001
```

The coordinator runs the last two commands after the worker stops. Compare the returned roster
with the intended owners. Exit 1 means pending, failed, missing or inconsistent results. Exit 2
indicates an invalid invocation or registry. Exit 0 covers delivery and byte identity of registered
outputs only. Check the artifacts independently before showing them. Preserve the receipts and
use a new root for a retry. This local exchange neither authenticates workers nor sends messages.

Memory `workflow-agent-sendmessage-duplicates` should point to this section, not duplicate the procedure.

## Rule of three (user 2026-10-14 [D075])

A procedure repeated across a session or jobs becomes a reusable thing; what it becomes depends on its kind:

| Repeated | Becomes | When |
|---|---|---|
| Deterministic steps (same commands, same computation) | code: a `src/` module or a `tools/` CLI command | after the second repeat |
| A procedure that needs judgement | a skill (`.agents/skills/`) | after the second repeat |
| A user decision on a modelling question | a pattern (`docs/domain/patterns/`) | at the first decision that recurs |
| One-off work for one object | stays in `jobs/<ID>/` | - |

The agent only proposes: `/handover` writes repeats of the session to `docs/backlog.md` "Reuse proposals";
`/reuse-scan` (weekly) lists cross-job repeats with an effort estimate. Creating the code, skill or pattern is a
task of its own.

## Context rotation (Claude Code, user 2026-10-14 [D076])

A long session loses detail when it is compacted. Rotate instead, in the same worktree:

1. **When:** at a task boundary (PR opened, stage accepted), or when the context reaches about 40-50 % (the
   status line shows `ctx N%`), whichever comes first. Do not wait for auto-compaction. The UserPromptSubmit
   hook `tools/hooks/context_watch.py` measures it (the last response's `usage` in the transcript) and tells the
   agent once per session at 45 % to suggest `/handover` in one sentence, and at 65 % to urge it.
2. **`/handover`** (`.claude/commands/handover.md`): local task commit, publication only at a task boundary with
   explicit user authorization under the [permission matrix](#permission-matrix), the transcript kept in `logs/transcripts/` (`tools/hooks/save_transcript.py`, its path in the
   handoff), `docs/HANDOFF.md` from `docs/HANDOFF.template.md`, `jobs/<ID>/STATE.md` for a job;
   `PROJECT_STATE.md` only on `main` after a merge. It ends with «Чекпоинт готов, можно /clear».
3. **`/clear`** in the same worktree. The SessionStart hook (`tools/hooks/session_context.py`) puts the branch,
   `git status --short`, the last 5 commits, open PRs and the handoff into the new context, with a warning when
   the handoff is behind HEAD, belongs to another branch or has the old format.
4. **«продолжай»** - with a verified current handoff the agent names the branch, commit and next step,
   then does it. Reconcile stale checkpoints and interrupted writes before resuming. **`/takeover`**
   (`.claude/commands/takeover.md`) - the full reconciliation of handoff, git and GitHub, a list of open items and
   a proposal; it waits for «да». The names avoid the built-ins `/checkpoint` (alias of `/rewind`) and
   `/resume` (session picker), and the `handoff` skills.

`/handover` also writes the generated `## Agent trace` block (#124; never by hand). Hooks behind these steps:
`docs/agents/harness-inventory.md`, "Context rotation hooks".

Compaction: a manual `/compact` with a stale handoff is blocked (`/compact force` passes). An automatic one is
never blocked (that can fail the request); after it the hook tells the agent to run the handover procedure
first. Each compaction is logged to `<git dir>/agr-compactions.log`.

Worktrees and chats: a new worktree only for a new task, from fresh `main`. A second chat in the same repo only
reads, or writes files that do not overlap with the first one's. `docs/HANDOFF.md` describes its own branch: at
a merge to `main` keep `main`'s handoff unless the merged branch's handoff is the one the next session needs.

## Memory map (#120)

Each kind of fact lives in one place; the others point to it.
Before adding documentation, check the [topic owner](../architecture/README.md#documentation-ownership) [D386].

**Live trail in the same PR [D386].** The entry chain is `AGENTS.md` -> scenario cell (`docs/agents/SKELETONS.md`,
`skeleton_guard.py --show <cell>`) -> trail (`routes/*.md` or the cell card) -> rule + command at the step. Each
decision lives in one place and the rest link to it. A PR that changes a working command, a file location or the
recommended entry into a task updates the ACTIVE route/scenario section in the same PR and smoke-checks that command
on a safe entry (`<cmd> --help`; `tests/test_trail_commands_1895.py`). Superseded decisions stay in
`docs/decisions.md` with the reason; the entry indexes only the live ones.

| Fact | File |
|---|---|
| A dated user decision | `docs/decisions.md` (one line, `D<n>`), the full text where it applies |
| A modelling rule | `docs/domain/patterns/<id>.md` (index `docs/domain/patterns/INDEX.md`); regulation rules `docs/domain/*.md`, `standards/` |
| An accepted result or a lesson | `docs/cases.md` |
| Project state (goal, in production, harness, next step) | `docs/PROJECT_STATE.md` |
| An open question to the user | `jobs/<ID>/questions.md` (object); `docs/domain/conflicts.md` (source conflict); `docs/backlog.md` "Decisions for the user" |
| Run evidence | `jobs/<ID>/runs/` RunRecord (local), `jobs/<ID>/pipeline/` reports, `docs/deliveries/` |
| Object state | `jobs/<ID>/STATE.md` |
| Session state (branch, next step, what waits) | `docs/HANDOFF.md` of the branch |
| Session transcript | `logs/transcripts/` of the main checkout (local), named in the handoff |
| Unsolved work | `docs/backlog.md`, GitHub issues |
| A snag worked around (papercut) | `docs/papercuts/<branch>.md`, collected by `/retro` |

A rule question is looked up in the order of `AGENTS.md` ("Where things are"): decision log first.

### Decision ids on parallel branches (#1037)

A new `D<n>` is the output of `python tools/git-hooks/decision_ids.py next --all-branches --fetch --reservations FILE`:
one above the highest ID across `origin/main`, this branch, every open pilot PR head and fetched `origin` branch
heads. Orchestrator preflight: export active reservation comments read-only as a fresh UTF-8 JSON array of
`{"id", "card", "reserved_at"}` records (string fields; `[]` means a confirmed empty snapshot), then pass it as
`FILE`. Omitting the export does not check the board. Under rule 42,
reserve the concrete ID on the owning card; refresh sources and recheck that ID against other cards' reservations
and pilot branch/PR heads immediately before writing and before every push. Stop if a source cannot be checked
or a competing claim is found; the printed next ID is not a lock. If the export is not available yet, check the
active reservation comments manually. The pre-commit hook runs `check --staged
--fetch` whenever `docs/decisions.md` is staged and blocks a commit whose new id (absent at the merge-base with
`origin/main`) is already used by `origin/main` or by an open PR with a different row, or appears twice; exit 2
(no base, no `gh`, unreadable PR head) blocks too. Offline, `git config twin.decisionIds main-only` skips the
open-PR comparison but still runs `--fetch`, so with no network the check exits 2 and blocks (as
`pre-commit:42-43` does). Two branches that allocate before either PR is open are caught by the later one's next
commit or check: the later branch renumbers (`next`, then every `[D<n>]` reference), never the merged one. Run
`check` once more after merging `origin/main` and before asking for review.

### Merging PRs: generated maps and decision rows (#1558)

The route/context maps in `docs/architecture/` (`*.excalidraw`, `*.svg`, `*-owners.md`) are generated and carry
a hash of all YAML inputs, so every pair of PRs that regenerates them conflicts. `.gitattributes` marks them
`merge=ours` (keep HEAD); the merged YAML is the only source and `route_map.py --check` is the guard. A rework
(GitHub shows the PR CONFLICTING; GitHub ignores merge drivers) or an integration branch runs
`python tools/architecture/regen_after_merge.py --merge origin/main` (or `--merge <pr branch>`): it installs the
driver (`--install`, once per clone), merges, takes the HEAD maps, resolves `docs/decisions.md` with
`python tools/decisions_merge.py` (union of D-rows, HEAD wins on the same id, id order), regenerates, runs
`--check` and commits; after merges done by hand run it without `--merge`. Exit 1 leaves the merge for you:
another file conflicts, or `decisions_merge.py` reported a same-id collision - the incoming row gets a new id
(follow the decision ID procedure above, then update its `[D<n>]` references). Never resolve a map by hand.

## Harness inventory (#129)

Every hook, permission list, guard rule set, command, subagent and git hook, the evidence for it and the rules
for re-examining the inventory (at a model change; a new component's row lands in its PR; removal only on the
user's word): `docs/agents/harness-inventory.md`.

## Project state (#119)

`docs/PROJECT_STATE.md` is generated state, not history. Regenerate it with
`python tools/state/project_state.py` from `git log --merges` and open pull requests (`gh pr list`).
The header names that command. Regeneration is idempotent; do not edit the file by hand. At most 80 lines,
and a file of exactly 80 lines is refused. Exactly the sections Goal, In production, Harness, Next step, Links
(`tests/test_project_state.py`). Regenerate it only on `main` after a merge. Per-object gates stay in
`jobs/<ID>/STATE.md`. In a task branch state changes go into the handoff.
After every merge the state is regenerated by `python tools/state/after_merge.py --pr <N>`: it checks that #N is
MERGED, fast-forwards the `main` checkout (refused when dirty), runs the generator and commits the file on local
`main` without pushing (`git push origin main` stays an approval). Claude Code runs it automatically through the
PostToolUse hook on `gh pr merge <N>`; other agents run it right after their merge command. `after_merge.py check`
fails when a PR listed as open is merged or closed (`--states-json` injects states offline,
`tests/test_state_after_merge.py`). An optional hand-written next step
lives in `docs/PROJECT_STATE.next.md` when present (plain lines, no headings); the generator refuses to write its output
onto that file, onto `.git`, or onto any other input.

## Reports

Keep full arrays, scenes and logs in files. In a report give counts, statuses, up to five
errors and paths to full evidence. `AdapterReport` describes one operation, not readiness
of the whole object.

## Experience capture

When the user accepts a result ("принято", "круто получилось", …) capture it before the
stage ends with the `experience-transfer` skill: exact acceptance scope, inputs/versions and
hashes, code used, checks actually run, failures and fixes, reuse candidates. Add it to
`docs/cases.md`. Praise does not replace QA. A procedure becomes a general tool or skill
only after it works on a second representative object.

Small snags an agent works around are logged as one-line papercuts in `docs/papercuts/<branch>.md` (format and
rules: `docs/papercuts/README.md`); `/retro` collects them.

## Session retro

Acceptance teaches what worked; the user's corrections teach what to stop doing. A session in which the user
corrected the agent, rejected a result or interrupted it ends with a retro (`.claude/commands/retro.md`; step 7a of
`/handover`); `/retro --since <date>` reviews several sessions at once. The loop:

1. `tools/retro/condense_transcript.py` reduces transcripts to the conversation (user `!` correction / `+`
   acceptance signals, tool errors, interrupts).
2. Each incident gets one cause and is checked against the rules; the result is `docs/retros/<date>-<slug>.md`.
3. Actionable items become deduplicated issues labelled `needs-triage` + `retro` (template `task.md`), never
   `ready-for-agent`; triage or the user makes them ready, then the Kanban worker takes them like any issue.
4. A retro issue whose mistake is visible in a transcript or an output closes only with a regression check that
   reproduces it: an `evals/` grader (run before every merge) or a pytest. Evals only re-check known mistakes;
   the retro is how new ones reach them.
5. A preference or a rule only the user can set goes into one triage issue; the agent never writes the D-line.

## Permission matrix

Single permission policy for all three agents (#127). `free` means read/inspect or local code
work within the task's own worktree; `versioned write` requires task authorization and a new
versioned output; `ask` requires the user's explicit authorization (a task may grant the exact
operation); `never` prohibits the action as described, even if a hook offers an override.
Roles in `ROLES.md` assign work, not extra permissions. More restrictive task policies win.

| Action class | Claude Code | Codex | Antigravity | Enforcement |
|---|---|---|---|---|
| Read files, inspect DCC, local tests, gh pr view / gh issue list | free | free | free | Read-only tools; confirm application/document before DCC calls |
| Edit task code/docs and commit in own worktree | free | free | free | Task scope and NAMING.md; pre-commit checks |
| Authorized DCC saves/exports to new versioned paths | versioned write | versioned write | versioned write | CAPABILITIES.md risk classes; DCC skill and output readback |
| Open or publish a PR | ask | ask | ask | gate: [Publication review](WORKFLOW.md#gate-publication-review) |
| Publish branch (git push) | ask | ask | ask | guard: `git push origin task/example` |
| Merge after review on the user's explicit command | ask | ask | ask | guard: `gh pr merge 127` (allow once with a one-shot token for a command naming #127 [D234]); gate: [Merge authorization](WORKFLOW.md#gate-merge-authorization) |
| gh delete operations (issue, release, etc.) | ask | ask | ask | guard: `gh issue delete 127`; guard: `gh release delete v1` |
| All gh repo operations (including reads) | ask | ask | ask | guard: `gh repo view owner/repo`; guard: `gh repo delete owner/repo` |
| Destructive DCC tools or arbitrary DCC code | ask | ask | ask | gate: [DCC authorization](WORKFLOW.md#gate-dcc-authorization) |
| Install software or change machine settings | ask | ask | ask | guard: `winget install example`; guard: `setx EXAMPLE value` |
| Discard local work / recursive cleanup / rewrite history | ask | ask | ask | guard: `git reset --hard`; guard: `git clean -fd`; guard: `git rebase main` |
| Delete sources or accepted versions | never | never | never | gate: [Asset preservation](WORKFLOW.md#gate-asset-preservation) |
| Write over data/sources | never | never | never | gate: [Asset preservation](WORKFLOW.md#gate-asset-preservation) |
| Merge without the user's command (git or gh) | never | never | never | gate: [Merge authorization](WORKFLOW.md#gate-merge-authorization) |
| Change standards/ outside its procedure | never | never | never | gate: [Standards procedure](WORKFLOW.md#gate-standards-procedure) |
| Force push | never | never | never | guard: `git push --force origin task/example`; gate: [Publication review](WORKFLOW.md#gate-publication-review) |
| Write into another agent's worktree | never | never | never | gate: [Worktree ownership](WORKFLOW.md#gate-worktree-ownership) |
| Manual /compact over a stale handoff without force | never | never | never | gate: [PreCompact](../../tools/hooks/session_context.py#precompact) |
| Retry after the failure limit (two failures with the same cause, or three of one item) without a stop record (#128) | never | never | never | gate: [pipeline gate](../../.claude/hooks/pipeline_gate.py#main) (deny: writes, and Bash/PowerShell runner commands on a locked job); also `tools/git-hooks/pipeline_gate.py` (pre-commit, `--job`) and `dt build/validate/from-source/spec extract` (exit 2 before the run; run interception is partial, gaps tracked in #144) |

The guard (`.claude/hooks/guard.py`) asks; it is not a deny sandbox or an authorization
ledger. Its lexical shell rules can over-ask and do not interpret aliases, `gh api`, embedded
scripts or arbitrary MCP code. A guard confirmation cannot waive a `never` row. Named manual
gates below cover these semantic cases before execution and at review; do not claim they are
automatic enforcement. Claude Code hooks are working; Codex/Antigravity runtime enforcement
remains unvalidated (backlog H1; `docs/agents/harness-inventory.md`, "Guard hook status"). The same policy applies even without hooks.
The PreCompact gate is Claude Code only; elsewhere follow the context-rotation procedure.
Automatic compaction and `/compact force` retain the exceptions in Context rotation.
`tests/test_guard_permissions.py` parses this table, exercises named shell probes and checks
that every restricted row resolves to a guard rule or an existing gate.

### Gate asset preservation

Manual pre-write gate, owned by the executing agent and checked by the reviewer: resolve
all target paths and sidecars; compare them with sources and user-accepted versions in the
job state. Reject deletion of either, and any write into `data/sources/`. Work from copies
and choose a new versioned destination; a save permission does not authorize an overwrite.
The guard's production-extension/delete checks only supplement this gate.

### Gate merge authorization

Manual pre-execution gate: require review and the user's command naming the merge. A task
approval to code, push or open a PR is not a merge command. Applies equally to `git merge`,
`gh pr merge`, UI and API routes. Without it stop; the gh guard prompt is not evidence that
the command was granted. Record the command in the handoff/PR when a merge is authorized.
When the user's chat command names the PR number («Мерджи #N»), quote it into a one-shot token
first, from the checkout whose `origin` is the PR's repository: `py -3 .claude/hooks/guard.py merge-token N
"<the user's literal command>"`; the guard then
allows exactly one plain `gh pr merge N` within 10 minutes without a second prompt [D234]. Never
write a token for a command without the number («вперед», «мержи»): ask which PR, or let the guard
prompt be the confirmation. The token covers no other PR, no `--delete-branch`/`--admin` and no
chained command, and no other repository (the `-R`/`--repo` value, else `GH_REPO`, else the
`gh repo set-default` remote, else every remote of the hook's cwd must name the token's repository;
otherwise the guard asks and keeps the token). In the pilot clone (`origin` = pilot, `upstream` =
AGR-DigitalTwin) run `gh pr merge N -R <owner>/<repo>`.

### Gate standards procedure

Manual review gate: apply `standards/README.md`, "Changing a rule" (rule and traceability,
domain rationale/user conflict decision, updated hash lock). The profiles loader verifies
hashes, but a new hash alone does not prove that the procedure was followed. Reject a PR
that changes standards without this evidence.

### Gate publication review

Opening a PR requires explicit publication authorization for the task. Enforce this manually
even if the shell guard allows the command. A recommendation, handoff or coordinator message
cannot grant publication rights. Merge requires separate authorization.

Manual pre-push gate: inspect the exact destination/refspec and flags. Reject force pushes
(including `-f`, `--force-with-lease` and `+refspec`) regardless of the guard's confirmation.
For allowed publication record the user's task authorization and use a normal branch push.

### Gate worktree ownership

Manual pre-write gate: inspect `git worktree list`, current branch/status, resolved targets
and task ownership. Only the task's owner writes its worktree. Another agent may inspect it
read-only; never edit there via an absolute path, shell, script, MCP or symlink. The guard's
file boundary check is a supplementary ask, not proof of ownership.

### Gate DCC authorization

Before any mutation name the exact tool/operation and its risk class from
`CAPABILITIES.md#dcc-tool-risk-classes`. Require the user's task authorization for a
`versioned-write`; for `destructive` require explicit authorization for that exact mutation,
confirmed document/units/version and a preserved source copy. Apply Asset preservation and
Worktree ownership first; reject prohibited operations even with authorization. Save/export
to new versioned paths and read back geometry, UV, materials and transforms. Unknown or
arbitrary-code operations are destructive until their behavior is inspected. This is a
manual DCC skill/reviewer gate, not a generic MCP sandbox.

## Git

- Start independent work from fresh `main` in a new worktree; continue a task in its own
  worktree. Check existing worktrees, branch, base/head and dirty state before choosing.
- Commit successes and useful failed attempts with an honest status message.
- **RED before fix (authors and reviewers).** Prefer a tests-first run/commit: run the same regression
  on the pre-fix code (RED, an assertion failure for the expected cause), then on the fix (GREEN).
  Record both commands, revisions, counts and environment in the PR. For a later replay use a private
  per-card scratch path: `git worktree add --detach <private-dir>/prev <pre-fix-sha>`; copy only the
  regression there and run it against that revision, without modifying another card's worktree.
  Keep useful evidence before removing only your throwaway worktree. Never use `git stash` for this:
  `refs/stash` is shared by worktrees, so a pop can apply another card's changes. An import/setup error
  is not RED evidence. This recipe isolates source revisions; it does not replace independent review.
- Permissions for publication, merge, deletion and history are defined only in the
  [Permission matrix](#permission-matrix); apply its named gates before executing.
- Remove a worktree only after its ignored outputs that matter are saved.

## Optional planning and VPM validation experiments

Run these commands from the checkout. Forecasts are local advisory output. A coordinator
still verifies evidence, ownership, Gate 1 and all required reads and checks.

* Run `uv run --no-project --with tiktoken python tools/state/entry_budget.py --plan context.json`
  for the existing entry path plus task-specific required files. Include every mandatory
  reference in `required` unless already on that path. Use repository-relative paths.
  The budget limits pinned tokens. Reserve space separately for work and on-demand reads.
  Example input

  ```json
  {"cell":"ground-vpm","stage":"ground","turns":8,"budget":40000,"cached_pct":25,
   "load_overhead":150,"required":["docs/scenarios/ground-vpm.md"],
   "uses":{"docs/domain/areas/textures.md":5,"docs/domain/areas/uv-atlas.md":4}}
  ```

  For a document of T tokens, compare the cost of independent loads
  `uses * (T + load_overhead)` with `T * (1 + (turns - 1) * cached_pct / 100)`.
  The latter assumes one fresh read followed by cached reads at the stated percentage
  of fresh cost. Exact 0/1 knapsack maximizes positive forecast savings in fresh-token
  equivalents. Recalculate when context persists between requests or forecasts change.
* Run `python tools/hooks/swarm.py plan plan.json` between batches. Example input

  ```json
  {"tasks":{"inventory":[2,30,[]],"maps":[8,5,["inventory"]],"scene":[200,10,["inventory"]]},
   "completed":[],"workers":2,"policy":"screen","best":6,
   "trials":{"alternate":{"samples":[0,10],"cost":2}}}
  ```

  Each task gives positive integer seconds, failure percentage and prerequisites.
  List only verified successes as completed. Stop dependent work on failure.
  `screen` ranks ready work by failure probability per second for early rejection.
  `throughput` prioritizes longest remaining dependency paths. Both are heuristics
  for constrained schedules. No workers are launched. Optional independent searches
  use nonnegative integer sample rewards, positive integer costs and best observed
  reward in the same units. A reservation z solves mean(max(reward - z, 0)) = cost.
  When the largest z is at most best, optional.next is null. Remove opened trials
  before replanning. Required tasks stay separate.
* For VPM ZIPs, use `agr validate file.zip --profile vpm --scene --strategy scheduled --json`
  to overlap the main FBX readback with texture analysis. Scalar measurements are reused
  only for identical bytes and operations within the archive. Allow memory for both
  branches. Use `--strategy first-failure` for triage. A blocking inventory, header or
  naming error can end the run before textures and Blender. A partial failure requires
  a full rerun for complete diagnostics. Omitting the strategy keeps serial execution.
  Compare the full reports and holdout timings before changing defaults.

For VPM geometry comparisons, run the same ZIP with `--scene --strategy scheduled`
and `--scene --strategy indexed`. The latter batches face normals and tests small
triangle cell pairs directly. Dense cells still use STRtree. Compare all clearance
pairs including areas, distances and IDs. Ground V008 additionally records
`diffuse_alpha` on the mirrored polygon finding. This groups measured mirrors
by the bound Diffuse PNG alpha channel, with unresolved bindings kept separate.
It does not infer actual opacity usage or change the acceptance rule. Compare
with SINTEZ 2.5.2.1.4 and 2.5.2.1.4б separately before editing UVs.
The indexed Ground readback also records mesh-local coordinates for UV comparison.
When complete, `local_mirrors` reports the split in mesh space plus `local_only`
and `world_only` counts and sample polygon indices (zero-based). A thin face may
collapse after Blender applies a float32 transform. World-space measurements and
the original verdict remain authoritative for AGR. Missing observations do not
establish parity with the external checker.

In this indexed Ground path, Blender evaluates topology in batches of up to
8192 candidate pairs for all-triangle meshes. The general fan path remains
the reference for mixed polygons and the default for other readbacks.
Keep both on-plane directions even after a pierce, since that test may report
a neighbouring polygon. Compare the complete counts on the same input before
assessing any repair. A lower intersection count alone cannot prove a repair.
