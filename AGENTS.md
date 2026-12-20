# AGR-DigitalTwin — agent instructions

Shared by every agent (Claude Code, Codex, Antigravity). Agent-specific notes:
`CLAUDE.md`, `docs/agents/codex.md`, `GEMINI.md`. Talk to the user in Russian [D088]; write code,
commands, identifiers and docs in English.

One door for production [D324-D327]: `docs/agents/SKELETONS.md` -> your cell's block
(`uv run python tools/architecture/skeleton_guard.py --show <cell>`) -> its trail -> rule + command at the step.
New to `oks-npm`? [First run: OKS NPM](docs/agents/first-run-oks.md) shows the same door with an example.
Passport first [D397]: `jobs/<ID>/passport.json` (`schemas/ProjectPassport.schema.json`).
Trails: OKS `routes/npm-oks.md`, site `routes/site.md`.
OKS VPM pilot: [ICM stage index](docs/scenarios/INDEX.md) (read-only).
For Revit-source tasks read `routes/revit-intake.md` (read-only intake first, [D237]).
Read `docs/domain/areas/<area>.md` and the card when linked. Run `agr --help` before any script.

## Goal

Produce delivery models from architectural sources — NPM and VPM per the Moscow
regulation, later IFC — for buildings (OKS), Ground, MAF (GroundEl), Flora and UCX
collisions, plus the interactive Unreal experience. Priorities, in order:
1. Architectural accuracy 2. Correct scale and transforms 3. Material correctness
4. Performance 5. Visual fidelity.
Eval-driven [D432]: a new or changed instruction, skill, tool, memory or architecture lands only after a trainer A/B vs the baseline (dev set, holdout before default); obvious bug fixes need only a regression test.

## Where things are

Read on demand. Read the domain file that matches the task before production work. Where sources
disagree (`docs/domain/conflicts.md`), ask the user; never pick a side silently.

- [Project index](docs/agents/agents-reference.md#project-index) for state, roles, tools, rules and cases. History in `docs/ARCHIVE.md`.
- Before PR run `scripts/hygiene.sh`. See author receipts in `docs/agents/REVIEW_CHECKLIST.md` and `docs/agents/WORKFLOW.md#before-requesting-review-author`.
- Customer sources outside git at `G:/Мой диск/AGR-assets/<object>/source/` + `SHA256SUMS.txt`, `jobs/<ID>/sources.json`.
- Locked standards in `standards/README.md`. Read-only AGR knowledge via `docs/agr/INDEX.md` only.
- Production only — name the cell in `docs/scenarios/scenarios.json`, follow `scenario` and the gates in `docs/procedure/TASK_TO_MODEL.md`. Node edits use [R1–R7](docs/procedure/NODE_RECIPES.md).
- Load [skills](docs/agents/agents-reference.md#skills) for the current step. For `implement` and `tdd`, test an established public contract without asking again. This AGR rule overrides generic test boundary prompts.

Rule lookup / new decisions: follow `docs/agents/agents-reference.md#rule-lookup`.

[Rules for every task](docs/agents/agents-reference.md#rules-for-every-task):
read the relevant rule before acting. Start with `docs/agents/task-intake.md` [D186];
for pilot issues, read [Worker coordination](docs/agents/COORDINATION.md) before starting.
Check the [Permission matrix](docs/agents/WORKFLOW.md#permission-matrix) before restricted actions.
AGR Tools and `agr-mcp` are off the trail [D393] [D394]; see `docs/agr-tools/OVERVIEW.md`.
