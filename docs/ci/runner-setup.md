# Windows CI runners

Public repositories use a standard GitHub-hosted Windows runner [D122].
Only a private repository can select the AGR execution PC under [D222].
Keep the execution PC disconnected from public repositories. The workflow
guard alone cannot protect a registered runner from other workflows.

## Workflow

Both `.github/workflows/python-app.yml` and `.github/workflows/build-performance.yml`
check repository visibility from the event and skip pull requests from forks.
The public path selects `windows-latest`. The private path requires the labels
`self-hosted, windows, agr`. Both use read-only repository permissions.
The performance observer compares builds separately from the light test queue.
Performance regressions are warnings. Workflow and runner failures remain visible.
The full suite remains part of the local merge batch.

The light workflow runs on pull requests or manual dispatch. Two required
synthetic dry passes use Blender 4.4 even with the optional DCC markers excluded.
The hosted runner verifies the pinned x64 MSI and extracts it under RUNNER_TEMP.
Private runners need Blender 4.4 installed or AGR_SCENE_BLENDER set.

```
uv run pytest -q -n 3 --dist worksteal -m "not blender and not dcc and not acad and not perf and not job and not max and not panel_texture and not native_max"
```

The explicit `-m` replaces the `pyproject.toml` `addopts` `-m` (which lacks `not native_max`) and matches
the merge-gate exclusion. It excludes the DCC / Max / perf markers, serializes runs with `concurrency`
(one job at a time), and skips fork PRs via the job guard
`github.event.pull_request.head.repo.full_name == github.repository`, so untrusted fork code never runs on
the self-hosted runner.

## Private repositories only — runner registration

1. Get a registration token (requires a token with runner-management scope; the worker `gh` PAT does not
   have it and returns 403):

   ```bash
   gh api -X POST repos/artsafro/AGR-DigitalTwin-pilot/actions/runners/registration-token --jq .token
   ```

2. Download the runner for the PC OS/arch (win-x64) from https://github.com/actions/runner/releases and
   unpack it to e.g. `C:/actions-runner`.
3. Configure and register it:

   ```bash
   cd C:/actions-runner
   ./config.cmd --url https://github.com/artsafro/AGR-DigitalTwin-pilot --token <TOKEN> --name agr-exec-pc --labels self-hosted,windows,agr --runasservice
   ```

4. Install and start it as a service:

   ```bash
   ./svc.cmd install
   ./svc.cmd start
   ```

5. Verify: repo Settings → Actions → Runners shows the runner Idle; the next PR run goes green.
