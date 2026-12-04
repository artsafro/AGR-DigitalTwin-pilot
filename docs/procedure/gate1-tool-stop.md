# Gate 1 tool admission (#2276)

**Integration draft:** this contract is not a claim that every production writer is covered. The proposal checker (#2280) and stage decision producer (#2284) are separate owners. The reader refuses production when the checker is unavailable. Do not deploy this partial integration.

## Job and evidence

The AGR process launcher sets `AGR_JOB` to one exact job folder name (`jobs/<ID>` in the current checkout). Do not infer a job from the output folder, current directory, or latest project. In particular, writing under `C:/x` does not dispense with a job. The MCP server captures the binding at startup, not from a tool call. This is tool admission, not an OS sandbox; executing an arbitrary script outside AGR remains outside this boundary.

Freeze `jobs/<ID>/parts.json` and the independently captured user request in `jobs/<ID>/gate1/request.json`. The owner check runs #2280's `check_proposal` on the current bytes (plus `gate1/step3/` when the request pins a Step-3 plan). It compares both returned hashes with the checked inputs and refuses a copied or unavailable checker receipt. It validates the PartsList and its exact raw-byte SHA-256, not the embedded legacy `gate1` note or semantic hash.

## Adapter handoff

Keep `jobs/<ID>/gate1/confirmation.json` in [Gate1Confirmation](../../schemas/Gate1Confirmation.schema.json) format (`schema: agr-gate1-confirmation/1`). Keep the exact answer in `text`, its original source (`dsh`, `opencode`, `telegram`, `chat` or `board`), `who`, and the original timestamp with offset. An adapter-local answer is `status: local`, `project_ref: null`; do not relabel the origin when promoting it. Edits, rejection or deferred groups do not admit full-scene or delivery writes. This document does not authorize a DSH/OpenCode preset change.

For the project scope, attach the actual GitHub issue-comment URL in `project_ref`, with `status: project`. The integration currently expects stage `gate1`. The comment must be an explicit confirmation by `artsafro`, binding the job and the exact PartsList, review sheet and request hashes. The machine line (not the text of a quoted refusal) is:

```text
Gate 1 accept JOB_ID PARTS_LIST_SHA256 SHEET_SHA256 REQUEST_SHA256
```

The write gate reads the actual repository comment through authenticated `gh api` and checks its author, canonical URL and line. A locally asserted `who`, URL or `project` status is not sufficient. Missing access, malformed/linked evidence, an unavailable checker or changed evidence refuses the write. Make a new proposal when the PartsList changes; an earlier acceptance is not transferable. This recheck is not a filesystem transaction; freeze evidence for the duration of a run.

## Remaining integration

- Align stage token, request placement and sheet lifecycle with #2284; confirm production applicability outside #2280's currently supported OKS body/windows combinations.
- Finish the one-fragment-only preview, explicit isolated research and accepted-etalon trainer paths, and writer inventory (remaining CLI aliases, DCC entry points and live scene binding). Then replay the negative Sokolniki path and the positive trainer flow and rerun affected tests and repository guards before publication.
