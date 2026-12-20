---
description: Reconcile docs/HANDOFF.md with git and GitHub after a rotation, list what is open and propose what to take first - without starting it.
disable-model-invocation: true
---

Take over after a context rotation (docs/agents/WORKFLOW.md, "Context rotation"). On `NO_CHECKOUT`, stop before any project action. Give the current absolute directory and the
last verified checkout if known. Never guess the target from another session. Change to the intended
checkout and rerun the command. Otherwise use the reported worktree root for every step.

Current state:

!`uv run --offline --no-project python -I -c "import pathlib,subprocess as s,sys,os; g=s.run(['git','rev-parse','--show-toplevel'],capture_output=True,encoding='utf-8'); r=pathlib.Path(g.stdout.strip()); p=r/'tools'/'hooks'/sys.argv[1]; sys.exit(s.call([sys.executable,p,*sys.argv[2:]],cwd=r,env=dict(os.environ,CLAUDE_PROJECT_DIR=str(r))) if not g.returncode and p.is_file() else print('NO_CHECKOUT'))" "session_context.py" report`

This command only reads and reports. Change no file, run no DCC call, push nothing.

1. **Read** `docs/HANDOFF.md` in full (the state above may cut it, or name only the file when its `Branch:` is another
   branch), then the parts of `docs/PROJECT_STATE.md` and `docs/backlog.md` that name this branch, task, job or the issues in the handoff. For a job also
   `jobs/<ID>/STATE.md`.
2. **Reconcile** the handoff with reality and list every discrepancy:
   - branch and worktree vs the handoff's `Branch:` line;
   - the handoff's `Commit:` vs HEAD (commits since: `git log --oneline <commit>..HEAD`);
   - uncommitted changes (`git status --short`) the handoff does not mention;
   - each PR and issue in the handoff vs its real state (`gh pr view <N> --json state,mergedAt,reviewDecision`,
     `gh issue view <N> --json state`), and open PRs of this branch the handoff does not list;
   - `main` moved since the handoff (`git fetch` then `git log --oneline HEAD..origin/main`), if relevant;
   - HEAD detached (the report names the commit);
   - the branch behind `origin/main` by N relevant merges. The report counts first-parent
     integrations on `origin/main` (merge commits and plain commits) whose diff against the
     first parent touches `src/`, `tools/`, `standards/`, `docs/domain/`, `docs/decisions.md`,
     `docs/procedure/` or `docs/agents/CAPABILITIES.md`, and it gives that count and those
     titles. Docs-only or job-only merges are not this discrepancy. Those paths only choose
     which merges are reported.
   No discrepancy: say so in one line.
3. **List what is open**, from the handoff: "In progress", "Waiting for the user", "Next step", open PRs and
   issues, "Rules broken" still unresolved. One line each.
4. **Propose** what to take first and why, in one or two lines. A question waiting for the user goes first.
   A production step is any DCC build, export, validation or delivery run (Blender, 3ds Max, Unreal,
   and `dt` operations that write job outputs, even when the run only writes under `jobs/<id>/outputs/`)
   and any edit of code or rules. Before the first production step, when HEAD is detached or the branch
   is behind `origin/main` by relevant merges: if HEAD is detached, create or switch to a named branch
   first (`git switch -c job/<id>`), then merge `origin/main` (`git fetch origin`, then
   `git merge --no-edit origin/main`; never rebase), or record the user's explicit skip. This command
   does not merge.
5. **Usage.** End the answer with the usage counts of the last 7 days below, as is, and one line naming what was
   never called although its trigger (`docs/agents/WORKFLOW.md`, "Triggers") occurred in that time, if you can
   tell.
6. **Stop.** Do not start the work. Wait for the user's «да» (or another choice).

Answer in Russian, short: discrepancies, open items, proposal, usage.

Usage of subagents, skills and commands:

!`uv run --offline --no-project python -I -c "import pathlib,subprocess as s,sys,os; g=s.run(['git','rev-parse','--show-toplevel'],capture_output=True,encoding='utf-8'); r=pathlib.Path(g.stdout.strip()); p=r/'tools'/'hooks'/sys.argv[1]; sys.exit(s.call([sys.executable,p,*sys.argv[2:]],cwd=r,env=dict(os.environ,CLAUDE_PROJECT_DIR=str(r))) if not g.returncode and p.is_file() else print('NO_CHECKOUT'))" "usage_log.py" stats --days 7`
