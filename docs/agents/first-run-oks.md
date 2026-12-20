# First run: OKS NPM [D461]

For a task already identified as `oks-npm`. For another or an unknown profile use the
[scenario index](SKELETONS.md); don't guess the cell. The [NPM stage index](../scenarios/INDEX-npm.md) gives the inputs and checks for each handoff on this route.

1. From the repository root, locate the job's `jobs/<ID>/passport.json` and do the
   [task intake](task-intake.md#preflight-card-worker). If no job is assigned, use this card for read-only exploration.
2. Print the cell's stage owners and commands (no scene or job writes):

   ```bash
   uv run python tools/architecture/skeleton_guard.py --show oks-npm
   ```

   Example (excerpt):

   ```text
   cell oks-npm
   trail: routes/npm-oks.md
    1. inspect - agr inspect --manifest JOB.json (dt inspect)
   ```

3. Follow the printed [trail](../../routes/npm-oks.md#entry-narrow-context-explicit-contract), using the
   task's actual inputs and each step's checks. The excerpt is not a job command with a real manifest.
   If the passport, applicable source or required approval is missing or conflicts, stop the dependent step.
   Use intake to ask only unresolved decisions in one batch; do not ask the same question again.
   No construction before Gate 1 with the confirmed PartsList and required project approvals.
   Follow intake's first-piece approval before parallel repetition. A route lookup is not acceptance.