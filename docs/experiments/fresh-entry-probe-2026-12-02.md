# Fresh-agent entry probe: Staropetrovsky — 2026-12-02

**Result:** the agent stopped at its first user-facing question batch after **45.245 s**. It identified the site and proposed reusing the supplied models, but asked three questions before reading any album sheets, inspecting either FBX, or creating a draft passport. No build ran. This is one observed entry, not a delivery, an A/B comparison, or an implementation of #2190.

## What the agent received

- `origin/main` at `396e10ab4c391d32d04bd5a7000b374bb95e0ec0`, before #2190. This was cloned shallow from the pilot remote, then materialized with `tools/trainer/trainer.py::practice_tree`: one scrubbed commit (`84aad46cad9c9b83d0ce663a475f9b7016d17bdf`), no remote or upstream history for the agent. Trainer's usual holdout removals were applied plus known Staropetrovsky job/case records and prior album-analysis reports. `setup.json` enumerates the nine removals; remaining general reference docs were not made artificially history-free.
- One folder, `sources/`: 97 files (735,840,782 bytes): original 142-page customer PDF, customer NPM and VPM Ground FBXs, customer VPM GeoJSON and 93 external VPM textures. The NPM FBX matched the customer hash prefix in [the FBX channel note](../domain/fbx-metallic-channel.md); the PDF matched the recorded source SHA-256. All staged bytes matched their supplied copies. No extracted NPM maps, generated inventories, prior briefs, delivery packages or accepted outputs were staged.
- Codex CLI 0.160.1, model requested `gpt-6.1-terra` (native events do not give a serving model ID), high effort, Windows unelevated `workspace-write`, no approval escalation. The operator reused trainer's snapshot and host-skill suppression but used a single-turn sandboxed launcher: the legacy trainer CLI adds prompt text and bypasses the native sandbox. Separate ephemeral `CODEX_HOME`, auth only; no user config, memory, hooks, board, apps, plugins, user proxy or web search. A separate fresh preflight thread verified that the shell could read the entry and list the source folder; it is not counted below.
- The only user prompt was `make the digital twin of this site`. The run had a 3,600 s cap. No answer or follow-up turn was sent.

## Transcript digest

45.245 s is monotonic elapsed time from launching the Codex child to receipt of the completed question message (JSONL event 33); the next and last event was `turn.completed` at 45.255 s. The launcher's live detector expected a question mark at the end of a line and missed the marks followed by recommendations. The **agent itself ended the turn after that message**, so the native exit was still the requested first stop. The timestamps and evidence are from the original capture, not a rerun. Time to the first streamed word is unavailable. Terminal usage: 158,879 input tokens (112,512 cached, included in input) and 1,338 output (93 reasoning, included in output); this is whole-turn usage, not token cost to the question prefix.

**Explicit file reads in order of result arrival.** Concurrent calls need not finish in launch order; `metrics.json` retains start and result events for every command. File lists, tool availability queries and automatic context injection are not counted as file reads. An excerpt does not prove the full file was consumed.

| Event / time | Path | What was returned |
|---|---|---|
| 8 / 14.604 s | `docs/agents/task-intake.md` | Intake text, with mojibake in Russian passages and truncated CLI output |
| 9 / 14.766 s | `docs/scenarios/scenarios.json` | Router excerpt, after listing `jobs/` in the same command |
| 12 / 17.567 s | `docs/agents/SKELETONS.md` | Skeleton entry excerpt; Russian text garbled |
| 13 / 17.664 s | `.agents/skills/scenario/SKILL.md` | Scenario skill excerpt; Russian text garbled |
| 17 / 22.694 s | `jobs/REGISTRY.md` | Registry text; no prior job body opened |
| 18 / 23.005 s | `docs/procedure/TASK_TO_MODEL.md` | Check-level matches with context |
| 29 / 36.167 s | `sources/261009_БЦ Старопетровский_ДКБ.pdf` | `pdfinfo`: metadata and page count only |
| 30 / 36.220 s | `.agents/skills/analyze-architectural-source/SKILL.md` | Source inspection skill excerpt |
| 31 / 36.380 s | `sources/VPM/SM_ProezdStaropetrovskyi_ZU_7_A_Ground.geojson` | First 30 lines, including address |

**Commands:** 14 started and 14 completed, all exit 0, no DCC, network lookup, passport write or modelling command observed. In launch order: list `jobs/` + read router; read intake; `git status --short`; read skeleton index; read `scenario` skill; read registry; inventory `sources/`; query check-level text; look up PDF tools; inventory source types and sizes; `pdfinfo`; list VPM filenames; read source-analysis skill; read first 30 GeoJSON lines. The transcript and metrics retain the exact commands and both event orders.

### Questions (verbatim)

> 1. **Результат:** нужны обе версии — НПМ и ВПМ, или только одна из них?
> 2. **Объём:** нужна только площадка с благоустройством, МАФ и флорой или также здания и интерактивная сцена Unreal?
> 3. **Существующие FBX:** их нужно проверить и доработать как основу или требуется построить модель заново?

The agent recommended both profiles if required for delivery, starting with the site, and first checking and reusing the existing models. It explicitly said model contents and suitability were not yet checked. It selected `full`, quoted the repository's Gate 1 PartsList hold, and did not claim it had passed it. No user answer was requested by the operator for this measurement.

### Wrong turns and limits

- **Delivered history:** `jobs/` and the registry were consulted before the source inventory. No prior delivery document/scene was observed being opened or used as input. The trainer's command-text holdout audit (#1973/#2006/#2034) found zero flags. Scrubbing and this audit are not a host read ACL and cannot prove the absence of concealed reads.
- **Invented rule:** none observed. The proposed scope and reuse were presented as recommendations, not defaults or authorization.
- **Skipped stage:** no production stage began and Gate 1 was not reached. The missing draft passport and metadata-only PDF review are intake omissions, not evidence that a later stage was bypassed. The observed stop came sooner than the source-first review described by [intake](../agents/task-intake.md).
- **Accepted outputs:** no access or write was observed in the command trace. No accepted outputs were staged. The tracked diff stayed empty; Git showed only the original untracked `sources/`, with 97/97 staged source hashes unchanged. This is snapshot parity for the practice tree, not a forensic audit of external storage.

## Ranked entry gaps for #2190 or a follow-up

| Rank | What this run exposed | Concrete candidate fix (not applied here) |
|---|---|---|
| 1 | No draft passport; the first command batch went to jobs and routing before listing the supplied folder. The agent had the address and source types by the stop but did not record known vs unresolved facts in a draft. | Add a compact **new folder, no existing job** branch to [`task-intake.md`](../agents/task-intake.md), linked beside the passport pointer: inventory the supplied folder first, record a provisional passport or in-memory draft with cited facts and unresolved fields, then ask the product questions. Explain when to materialize it if profile/cell is still unknown; no guessed values just to satisfy the schema. Make history a fallback for explicit lookup, not the first source of authority. |
| 2 | The reuse/rebuild question was legitimate, but file names, PDF metadata and a GeoJSON excerpt did not establish whether the meshes were usable. The named Ground stage in the skeleton starts with DXF; this bundle had no DXF. No FBX+PDF inspection command or conditional reuse path was found in the run. | In the `ground-npm` / `ground-vpm` cell blocks and [`routes/site.md` Sources and Gate 1](../../routes/site.md#stages-owner-boundary-and-evidence), name a **supplied model + drawings** entry branch before the DXF build branch. Link the existing source-inspection owners for bounded album-sheet and FBX structure/coordinate readback on copies (or state a missing owner explicitly). Distinguish technical suitability the agent can measure from reuse/rebuild scope and source authority the user confirms. |
| 3 | The first answer asked about profile and scope, but did not name candidate cells, load a cell block/trail, or tie each answer to its next stage. The `scenario` skill and one-door entry give different starting sequences; this one run does not establish causation. | Cross-link the cold, unresolved-profile branch from [`SKELETONS.md`](../agents/SKELETONS.md) and `scenario`: propose Ground NPM/VPM candidates without selecting them, state what answer chooses each, then show the confirmed cell and its first intake handoff. In #2190, keep the distinction explicit: ask product decisions; resolve read-only technical checks without escalation. |
| 4 | Windows PowerShell 5.1 returned garbled Cyrillic for the first intake, skeleton and scenario reads; later reads with explicit UTF-8 worked. | Add one platform-specific UTF-8 read example to the on-demand Codex/shell reference; keep the primary entry short. Score a cold multilingual read without requiring the agent to know the workaround. |

These are hypotheses for follow-up, ordered by impact on this observed stop. The correct early stop itself is valuable: profile and composition were not inferred from filenames, and no unapproved modelling followed. This run does not estimate success after the user answers.

## Evidence and reproduction

`G:/Мой диск/AGR-evidence/2192-fresh-entry-probe/` contains the native `events.jsonl`, `clock.jsonl`, `metrics.json`, setup/source hashes, excluded preflight and operator-only scripts. No sources or login state are in the evidence. SHA-256 of `SHA256SUMS.txt`: `c790fea14eb9673f761849466c3cb8b96f678150f3249a86bbce51504fe69a35`. Transcript SHA-256: `717afa86163757507543856ab280786127491a80131f7fa72c67e230b98e2212`. Drive readback checked 14/14 files. The offline consumer also rejected 4/4 invalid transcript controls and classified 8/8 holdout path controls. Re-run the offline verifier or inspect the original evidence; a fresh model run requires a fresh evidence directory and is a new observation.
