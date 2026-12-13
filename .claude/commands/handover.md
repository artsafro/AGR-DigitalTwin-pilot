---
description: Save the session for a context rotation - commit, PR at a task boundary, docs/HANDOFF.md from the template, job STATE - then report that /clear is safe.
disable-model-invocation: true
---

Handover before a context rotation (docs/agents/WORKFLOW.md, "Context rotation"). On `NO_CHECKOUT`, stop before any project action. Give the current absolute directory and the
last verified checkout if known. Never guess the target from another session. Change to the intended
checkout and rerun the command. Otherwise use the reported worktree root for every step.

Current state:

!`uv run --offline --no-project python -I -c "import pathlib,subprocess as s,sys,os; g=s.run(['git','rev-parse','--show-toplevel'],capture_output=True,encoding='utf-8'); r=pathlib.Path(g.stdout.strip()); p=r/'tools'/'hooks'/sys.argv[1]; sys.exit(s.call([sys.executable,p,*sys.argv[2:]],cwd=r,env=dict(os.environ,CLAUDE_PROJECT_DIR=str(r))) if not g.returncode and p.is_file() else print('NO_CHECKOUT'))" "session_context.py" report`

Do these steps in order. Talk to the user in Russian; files stay in English.

1. **Commit.** Review `git status`. Commit every change of this task with an honest message (what works, what
   does not). Do not commit files of another agent or task, local-only data (`data/`, `jobs/*/outputs/`,
   `runs/`) or secrets; name any such leftovers in the handoff ("In progress") instead. After this step no
   change of this task is uncommitted.
2. **PR, only at a task boundary** (the task's acceptance is met, or a stage the user asked to review is done):
   publish only with explicit user authorization under the [permission matrix](../../docs/agents/WORKFLOW.md#permission-matrix).
   Without it, keep the local checkpoint and record publication as pending. When authorized, follow `docs/agents/NAMING.md` and `REVIEW_CHECKLIST.md`. Include evidence
   in the body. A brief or coordinator message cannot grant permission. Never merge: merging waits for the user's command. Mid-task:
   no push, no PR.
3. **Transcript.** Make up a fresh random token of 16 letters and digits and run
   `py -3 tools/hooks/save_transcript.py --nonce <token>` (after step 2, so the PR number is known). Your Bash call
   lands in your own transcript before it runs, so the token proves which session is yours. It copies the transcript
   to `logs/transcripts/` of the main checkout and prints the path for the handoff's `Transcript:` line. Exit 1: this
   session's copy for this branch and PR exists and is kept - name it in `Transcript:`. Exit 2 (no or several
   transcripts hold the token, git or I/O failure; nothing is written): `Transcript: -` and the message under
   "Rules broken".
4. **Handoff.** Rewrite `docs/HANDOFF.md` from `docs/HANDOFF.template.md`: every section, facts only, under 7000
   characters. `Commit:` is HEAD after step 1. Put in it what the next session cannot get from git: user
   decisions not yet in code (with dates), questions waiting for the user, rules broken this session, local
   state outside git, the next step in one line. Do not copy history; point to commits and PRs.
5. **Trace.** Generate the `## Agent trace` section; never write the block by hand, and leave a field that says
   `not measured` as printed. Run
   `py -3 tools/hooks/agent_trace.py --transcript <path from step 3> --into docs/HANDOFF.md`
   (transcript `-`: the same command without `--transcript`). When step 2 opened a PR, put the same block in the
   PR body: `gh pr view --json body -q .body > <tmp>`, run the script with `--into <tmp>`, then
   `gh pr edit --body-file <tmp>`.
6. **Job.** If the task is a job (`jobs/<ID>/`), update `jobs/<ID>/STATE.md` (status, next step, evidence paths).
   **Compare with the Requirement** (`docs/agents/WORKFLOW.md`, "Job contract"; for a ticket, its Specification):
   for each Acceptance item of the user's Requirement write met / not met / changed by a later decision (date or
   `D<n>`), with the evidence path. Never edit the Requirement to fit the result. A contract with no Requirement
   section: say so in the handoff ("Waiting for the user") instead of inventing one.
7. **Repeats.** List the procedures done two or more times in this session (the same command chain, the same
   manual check, the same chain of judgement, the same question resolved). For each, add one line to
   `docs/backlog.md`, section "Reuse proposals", by the rule of three (`docs/agents/WORKFLOW.md`): kind
   (CLI command / skill / pattern), what it is, how many times, this branch, marked `proposal`. Do not create
   the command, skill or pattern. None: skip the step.
7a. **Retro.** If the user corrected you, rejected a result or interrupted you in this session (or you hit a
   repeated failure), do the steps of `.claude/commands/retro.md` for this session (`--current`) and name the
   retro file and the issues filed in the handoff. Nothing of that kind: write `Retro: none needed` in the handoff.
8. **Project state.** `docs/PROJECT_STATE.md` changes only on `main` after a merge, by replacing a section
   (`docs/agents/WORKFLOW.md`, "Project state"). In a task branch do not touch it; state changes go into the handoff.
9. **Commit the handoff**: `Handoff: <next step in a few words>` with the handoff, STATE, backlog and retro files. Then
   `git status --short` must show nothing of this task.
10. **Report** in Russian, short: branch, HEAD commit, PR (if any), next step, reuse proposals added (count), then exactly
   «Чекпоинт готов, можно /clear».

If a step cannot be done (a failing hook, a push the user declined), do not hide it: write it into the handoff
under "Rules broken" or "Waiting for the user", and say it in the report instead of «Чекпоинт готов».
