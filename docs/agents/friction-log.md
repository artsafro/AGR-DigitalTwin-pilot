# Pilot friction log [D463]

Log a cause only after at least two evidenced occurrences. Record the cause once, not one row per STOP,
card, symptom, or chat message. Follow [experience capture](WORKFLOW.md) for accepted modelling lessons;
this log tracks process defects, not production rules or approvals. One-offs stay in their source card.

For any proposed fix, freeze the affected population, the counting rule and a control that must not disappear.
Run the same probe before and after, record counts and evidence, and keep the row `open` if there is no after
measurement or if the control fails. A replay win means `replay improved`, not `resolved in production`.
Record the next live cohort and its counts after an approved rollout. Keep repeated failures visible; don't change
eligibility or remove controls to turn a result green. [D432] applies before changing the default process.

| Recurring cause | Independent observations and counting rule | Fix and owner | Same-input check before / after | Status / next check |
|---|---|---|---|---|
| Prior in-run source authority was not carried forward into later requests. | [#2001 audit](../research/decision-authority-2001.md#decision-authority-table-44-stops): STOP 09 (re-measure contours) and STOP 36 (inset on FBX contours) ask about work already governed by STOP 02 / comment 1. Count subsequent requests for that exact source authority, not every stop about geometry. | Intake / orchestrator: carry the keyed answer into the shared decision list. Do not infer a new approval; keep missing roof finish (03) and higher total budget (16) as positive controls. | Frozen retrospective replay `test_held_out_recurring_authority_friction`: repeated 2/2 → 0/2; genuine 2/2 → 2/2. Baseline is the observed requests; mapping to keys is manual and ordinal times are test stand-ins. | Replay improved. On an unfamiliar project after authorized rollout, compare repeated unanswered-by-new-data requests to all comparable opportunities and verify that no required approval is bypassed. Live count and minutes saved: not measured. |

## Decision replay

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
for a key require reconciliation, not a guessed answer or a suppressed urgent STOP. This remains shadow-only under [D432].

Run `uv run python tools/state/aie_observations.py decisions <snapshot.json>`. The read-only snapshot is supplied
by the orchestrator for replay, not discovered from unstructured chats. One UTF-8 JSON object:

```json
{
  "schema": "aie-decisions/1", "as_of": 1760001000,
  "requests": [
    {"key": "JOB/a/finish-v1", "source": "STOP:01", "opened_at": 1760000900,
     "priority": "urgent", "choice": "A or B?", "recommendation": "A", "why": "Keeps the approved frame"}
  ],
  "answers": {}
}
```

Times are UTC epoch seconds. Supply only current unresolved requests or echoes to check against an independently
verified `answers` map of exact keys to answer refs. Issuers agree on canonical wording and key per decision;
changed decision scope/options require a new revision. Set `source` to a traceable STOP or `card:<task-id>`;
several sources can refer to the same key. Empty `requests` clears the queue; malformed/conflicting input yields
exit 2, diagnostic on stderr, no JSON. On success stdout lists ranked `decisions`, answered `suppressed` rows
with refs, and `unmatched_answers`. The file hash identifies the read snapshot, not the current board or an approval.

For the dev/holdout A/B before deployment, on the same windows record raw questions, unique decisions, active
minutes Artem spent answering, and urgent latency from first urgent observation to first delivered notice. Keep
real required approvals as controls. Do not claim a latency improvement from sort order alone. The existing
immediate urgent path must stay available whether the report can be produced or not.

## Accepted-object cost [D463]

Run `uv run python tools/state/aie_observations.py costs <snapshot.json>`. Use a frozen, curated delivery cohort
from actual job records and authoritative Artem messages. Do not use PR merges, machine pass, card status,
partial approval, thumbs-up without a delivery identity, or reviewer approval as acceptance. The source owner
verifies the message author/action, exact object and artifact digest against the original records. The tool checks
structure and computes measurements; it does not authenticate messages or grant acceptance.

Synthetic input for one object (`JOB/OKS-01`) and one complete capture window:

```json
{
  "schema": "aie-acceptance-events/1", "as_of": 1760006000,
  "objects": [{"object_id": "JOB/OKS-01", "events": [
    {"kind": "start", "at": 1760000000, "ref": "job:event/1"},
    {"kind": "intervention", "at": 1760000300, "ref": "chat:123", "actor": "Artem"},
    {"kind": "ACCEPTED", "at": 1760005400, "ref": "chat:145", "actor": "Artem",
     "artifact_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "coverage_ref": "job:cohort-log#OKS-01"}
  ]}]
}
```

- `object_id` is the stable delivery object within the cohort, not a PR, card, run, attempt, or geometry part.
  Use one first work start through the explicit acceptance of the scoped delivery, including waiting/rework.
  Never restart the clock on handover. Keep independently accepted later delivery cohorts separate.
- Count each distinct evidenced action by Artem which decides/changes work, plus the final explicit acceptance
  itself once. Do not duplicate one source message within an object or count echoes, prompts, bot updates or
  pass statuses. If one message actually decides several objects, it can count once for each object it covers.
  `coverage_ref` identifies the curated record attesting complete capture through acceptance, including cases
  with no earlier decisions. Missing capture is unknown, not zero; do not create placeholder attestations.
- Wall minutes are elapsed seconds / 60 per object, not staff time or summed card minutes. Totals sum the
  per-object costs (including overlapping wall intervals); ratios divide by the number of accepted objects.
  No accepted objects means explicit `no_accepted_objects`, null ratios and excluded IDs. Invalid or incomplete
  evidence for an asserted acceptance rejects the report (exit 2). A valid started but unaccepted object stays
  excluded with a reason. No event may be after `as_of`.
- Use captured stdout with the input SHA and `as_of`; run on the current approved snapshot before each report.
  The CLI accepts no destination/scratch path and writes no files. Do not redirect stdout to a source path.
  Output is an observational KPI, not a readiness score or delivery-gate input. Historical jobs with missing
  timestamps, actor records, artifact identity or capture coverage remain unmeasured.
