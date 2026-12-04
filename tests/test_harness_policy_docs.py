"""Keep the retro's author/reviewer evidence contract discoverable in repository docs."""
import re
import shlex
import subprocess
import sys
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
COORDINATION = "docs/agents/COORDINATION.md"
FIRST_RUN = "docs/agents/first-run-oks.md"


def test_agents_oks_quickstart_is_scoped():
    entry = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert any(
        child.type == "link_open" and child.attrGet("href") == FIRST_RUN
        for token in MarkdownIt().parse(entry) for child in token.children or ()
    )
    line = next(line for line in entry.splitlines() if f"]({FIRST_RUN})" in line)
    assert "`oks-npm`" in line
    assert "One door" in entry and "docs/agents/SKELETONS.md" in entry


def _oks_command():
    card = (ROOT / FIRST_RUN).read_text(encoding="utf-8")
    blocks = [token.content.strip() for token in MarkdownIt().parse(card)
              if token.type == "fence" and token.info == "bash"]
    assert len(blocks) == 1, "The card needs one copyable command"
    args = shlex.split(blocks[0])
    assert args == ["uv", "run", "python", "tools/architecture/skeleton_guard.py", "--show", "oks-npm"]
    return [sys.executable, *args[3:]]


def _lookup(args):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=20)


def test_oks_quickstart_runs_canonical_lookup():
    result = _lookup(_oks_command())
    assert result.returncode == 0, result.stderr
    card = (ROOT / FIRST_RUN).read_text(encoding="utf-8")
    examples = [token.content for token in MarkdownIt().parse(card)
                if token.type == "fence" and token.info == "text"]
    assert len(examples) == 1
    expected_lines = examples[0].splitlines()
    assert len(expected_lines) >= 3
    lines = iter(result.stdout.splitlines())
    for expected in expected_lines:
        assert any(expected == actual for actual in lines), (expected, result.stdout)


def test_oks_quickstart_lookup_rejects_bad_cell_and_resets():
    args = _oks_command()
    original = _lookup(args)
    for cell in ("oks-npm-missing", ""):
        rejected = _lookup([*args[:-1], cell])
        assert rejected.returncode != 0
        assert "trail:" not in rejected.stdout
    reset = _lookup(args)
    assert original.returncode == reset.returncode == 0
    assert original.stdout == reset.stdout


def test_oks_quickstart_preserves_intake_stops():
    card = (ROOT / FIRST_RUN).read_text(encoding="utf-8")
    for clause in ("passport.json", "task-intake.md", "Gate 1", "confirmed PartsList", "read-only",
                   "stop the dependent step", "do not ask the same question again"):
        assert clause in card


def test_handoff_has_one_author_policy():
    checklist = (ROOT / "docs/agents/REVIEW_CHECKLIST.md").read_text(encoding="utf-8")
    anchor = "WORKFLOW.md#handoff-evidence-check-584"
    assert anchor in checklist
    assert "full suite runs once in the merge batch" not in checklist
    author = section("docs/agents/WORKFLOW.md", "Before requesting review (author)")
    assert "### Handoff evidence check (#584)" in author
    assert "full suite runs ONCE in the merge batch" in " ".join(author.split())
    assert "--require-acceptance-table" in author and "--sha <full HEAD sha>" in author


def test_decision_updates_keep_required_evidence():
    guide = (ROOT / COORDINATION).read_text(encoding="utf-8")
    rule = next(line for line in guide.splitlines() if line.startswith("- **Decision updates"))
    for clause in ("new or changed decision", "no repeat ping", "no extra picture",
                   "mandatory", "TASK_TO_MODEL.md#check-levels", "visual-evidence-beforeafter-d286"):
        assert clause in rule


def test_agents_links_to_worker_coordination():
    entry = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    links = {
        child.attrGet("href")
        for token in MarkdownIt().parse(entry)
        for child in token.children or ()
        if child.type == "link_open"
    }
    assert COORDINATION in links, "AGENTS.md must link directly to the worker guide"
    assert (ROOT / COORDINATION).is_file(), "The entry link must resolve to a file"


def test_worker_coordination_rules_are_short_and_cited():
    guide = ROOT / COORDINATION
    assert guide.is_file(), "The worker guide must exist"
    lines = guide.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 120
    rules = [line for line in lines if line.startswith("- ")]
    assert rules, "The worker guide must list its rules"
    for rule in rules:
        assert re.search(r" — \S.+", rule), rule
        assert re.search(r"\b(?:rules? \d+|D\d{3,}|issue #\d+|WORKFLOW\.md)\b", rule), rule


def section(path: str, heading: str) -> str:
    text = (ROOT / path).read_text(encoding="utf-8")
    marker = f"## {heading}\n"
    assert marker in text, f"{path} must expose {heading}"
    return text.split(marker, 1)[1].split("\n## ", 1)[0]


def test_papercut_date_filter_does_not_claim_cross_retro_deduplication():
    text = section("docs/papercuts/README.md", "Who reads them")
    assert "date filtering only" in text
    assert "overlapping or identical ranges can select the same lines again" in text
    assert "Issue deduplication does not deduplicate incident counts" in text
    assert "keeps a retro from counting a line twice" not in text


def test_author_probes_cover_guarantees_and_combined_review_fixes():
    text = section("docs/agents/WORKFLOW.md", "Before requesting review (author)")
    for required in ("invariant", "probe", "N/N", "generated", "brute-force", "synthetic",
                     "combination", "previous fixes", "acceptance", "Out of scope"):
        assert required in text


def test_author_receipts_are_discoverable():
    author = section("docs/agents/WORKFLOW.md", "Before requesting review (author)")
    for required in (
        "uv run dt evals --suite regression --output <worktree>/tmp/evals",
        "new-case", "module docstring", "PR body",
        "0 passed, 0 failed, N not measured", "exit 2",
        "no Claude transcript", "valid receipt",
        "--references", "n/a: <reason>",
    ):
        assert required in author
    checklist = (ROOT / "docs/agents/REVIEW_CHECKLIST.md").read_text(encoding="utf-8")
    assert "WORKFLOW.md#before-requesting-review-author" in checklist
    assert "uv run dt evals" not in checklist
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "author receipts" in agents.lower()
    assert "docs/agents/WORKFLOW.md#before-requesting-review-author" in agents
    assert "#before-requesting-review-author" in section("docs/agents/WORKFLOW.md", "Loop")


def test_red_recipe_isolated_from_shared_stash():
    text = section("docs/agents/WORKFLOW.md", "Git")
    for required in ("tests-first", "git worktree add --detach", "<pre-fix-sha>",
                     "git stash", "refs/stash", "same regression", "private", "RED", "GREEN"):
        assert required in text


def test_verification_boundary_distinguishes_author_and_reviewer():
    text = section("docs/agents/REVIEW_CHECKLIST.md", "Verification boundary")
    for required in ("Verification boundary:", "reviewer", "author", "not re-run", "not measured",
                     "command", "revision", "environment", "CI"):
        assert required in text


def test_pr_template_trace_generation_preserves_evidence_and_card_footer(tmp_path):
    template = ROOT / ".github/pull_request_template.md"
    assert template.is_file(), "Provide a repository PR evidence template"
    original = template.read_text(encoding="utf-8")
    for heading in ("Summary", "Evidence", "Verification boundary", "Merge Danger", "Agent trace"):
        assert f"## {heading}\n" in original
    for required in ("invariant", "probe", "N/N", "RED", "GREEN", "not measured", "card"):
        assert required in original
    before, after = original.split("## Agent trace\n", 1)
    assert "<generated by tools/hooks/agent_trace.py" in after
    dest = tmp_path / "pr.md"
    footer = "Refs example/synthetic#123\n"  # Synthetic closing line, not a real issue.
    dest.write_text(original + "\n" + footer, encoding="utf-8")
    command = [sys.executable, str(ROOT / "tools/hooks/agent_trace.py"),
               "--usage-log", str(tmp_path / "absent.jsonl"),
               "--writer", "synthetic test writer", "--into", str(dest)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    once = dest.read_text(encoding="utf-8")
    assert once.startswith(before)
    assert once.endswith("\n" + footer)
    trace = once.split("## Agent trace\n", 1)[1].split("\nRefs ", 1)[0]
    assert "<generated by" not in trace
    assert "- Sessions: not measured (no transcript)" in trace
    assert "- Hook denials: not measured (no transcript)" in trace
    fields = [line.split(":", 1)[0][2:] for line in trace.splitlines() if line.startswith("- ")]
    assert fields == ["Sessions", "Written by", "Subagents", "Skills", "Commands", "Hook denials",
                      "Retries", "Context at handover", "Duration", "Commits"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert dest.read_text(encoding="utf-8") == once
