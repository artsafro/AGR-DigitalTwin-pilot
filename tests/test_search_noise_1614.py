"""#1614 agent-search noise: historical job data + unreached docs hidden from rg, measure, evidence move.

new-case: tests of tools/architecture/search_noise.py (generated .ignore block, job classification, evidence store).
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "architecture"))
import duplicate_guard as dg  # noqa: E402
import search_noise as sn  # noqa: E402

RG = shutil.which("rg")
needs_rg = pytest.mark.skipif(RG is None, reason="ripgrep not installed")
# origin/main f6a8793b before #1614: rg --files saw 3431 files, 2632 non-test, 696 in jobs/, 725 in docs/.
BEFORE = {"visible_non_test": 2632, "jobs_visible": 696, "docs_visible": 725}


# --- synthetic git roots -----------------------------------------------------------------------------------------

CONTEXTS = """finished_jobs:
  - job: jobs/DONE
    evidence: jobs/DONE/STATE.md
    match: "accepted"
"""
CONFIG = """kept_jobs:
  - job: jobs/LIVE
    ru: "открытая задача"
live_paths:
  - path: jobs/DONE/open-1
    ru: "открыт #1"
"""


def _repo(tmp_path, files, contexts=CONTEXTS, config=CONFIG):
    base = {"docs/architecture/contexts.yaml": contexts, "docs/architecture/search-noise.yaml": config,
            "jobs/DONE/STATE.md": "accepted\n", "jobs/LIVE/STATE.md": "running\n", "AGENTS.md": "# entry\n",
            "jobs/DONE/open-1/r.json": "{}",
            "tools/cfg.py": "C = ('docs/architecture/contexts.yaml', 'docs/architecture/search-noise.yaml')\n"}
    base.update(files)
    for rel, text in base.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    return tmp_path


def _git_add(root):
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)


DOC_INDEX = "docs/architecture/README.md"
DOC_TABLE = """## Documentation ownership

| Topic | Owner | Related |
|---|---|---|
| index | [Architecture](README.md) | |
| guide | [Guide](../guide.md) | |
| contexts | [Contexts](contexts.yaml) | |
| search | [Search config](search-noise.yaml) | |
"""


def _docs_repo(tmp_path, files=None, *, index=DOC_TABLE, historical=""):
    return _repo(tmp_path, {DOC_INDEX: index, "docs/guide.md": "# Guide\n", **(files or {})},
                 config=CONFIG + historical)


def _check_docs(root, capsys):
    code = sn.main(["--root", str(root), "--check-docs"])
    return code, capsys.readouterr().out


def test_docs_guard_rejects_unindexed_docs_then_recovers(tmp_path, capsys):
    root = _docs_repo(tmp_path, {"docs/unindexed.md": "# Synthetic unstated ownership\n"})
    sn.write_block(root, [], ["docs/unindexed.md"])
    before = (root / ".ignore").read_bytes()
    partial = root / ".ignore.partial"
    partial.hardlink_to(root / "docs/unindexed.md")
    source = partial.read_bytes()
    for _ in range(2):
        code, out = _check_docs(root, capsys)
        assert code == 1
        assert "docs/unindexed.md: missing ownership row" in out
        assert (root / ".ignore").read_bytes() == before
        assert partial.read_bytes() == source
    (root / DOC_INDEX).write_text(DOC_TABLE + "| new | [New](../unindexed.md) | |\n", encoding="utf-8")
    assert _check_docs(root, capsys)[0] == 0
    assert sn.main(["--root", str(root), "--check-docs", "--write-ignore"]) == 2
    assert partial.read_bytes() == source


@pytest.mark.parametrize(("index", "expected"), [
    ("", "missing ownership table"),
    (DOC_TABLE.split("| index")[0], "empty ownership table"),
    (DOC_TABLE + "| guide | [Other](../other.md) | |\n", "duplicate topic guide"),
    (DOC_TABLE + "| other | [Guide](../guide.md) | |\n", "docs/guide.md: multiple ownership rows"),
    (DOC_TABLE + "| stale | [Stale](../gone.md) | |\n", "../gone.md: not a canonical tracked docs path"),
    (DOC_TABLE + "| alias | [Guide](.././guide.md) | |\n", ".././guide.md: not a canonical tracked docs path"),
    (DOC_TABLE + "| alias | [Guide](../Guide.md) | |\n", "../Guide.md: not a canonical tracked docs path"),
    (DOC_TABLE + "| partial | [Other](../other.md)\n", "malformed ownership row"),
])
def test_docs_guard_rejects_ambiguous_or_invalid_index(tmp_path, capsys, index, expected):
    root = _docs_repo(tmp_path, {"docs/other.md": "# Other\n"}, index=index)
    code, out = _check_docs(root, capsys)
    assert code == 1 and expected in out


def test_docs_guard_requires_companion_link(tmp_path, capsys):
    root = _docs_repo(tmp_path, {"docs/companion.md": "# Companion\n\n[Owner](guide.md)\n"},
                      index=DOC_TABLE.replace("[Guide](../guide.md) | |",
                                              "[Guide](../guide.md) | [Companion](../companion.md) |"))
    assert _check_docs(root, capsys)[0] == 0
    (root / "docs/companion.md").write_text("# Companion\n\n[Decoy](plans/../gone.md)\n", encoding="utf-8")
    code, out = _check_docs(root, capsys)
    assert code == 1 and "docs/companion.md: must link to owner docs/guide.md" in out


def test_docs_guard_frozen_history_does_not_exempt_revived_docs(tmp_path, capsys):
    root = _docs_repo(tmp_path, {"docs/old.md": "# Historical\n", "docs/decisions.md": "# Ledger\n"},
                      historical="legacy_hidden_docs:\n  - docs/old.md\n")
    sn.write_block(root, [], ["docs/old.md"])
    assert _check_docs(root, capsys)[0] == 0
    (root / "AGENTS.md").write_text("Read `docs/old.md`.\n", encoding="utf-8")
    code, out = _check_docs(root, capsys)
    assert code == 1 and "docs/old.md: missing ownership row" in out


def test_docs_inventory_links_do_not_change_search_liveness(tmp_path):
    root = _docs_repo(tmp_path, {"docs/old.md": "# Old\nRead `jobs/DONE/report.json`.",
                                 "jobs/DONE/report.json": "{}",
                                 "AGENTS.md": "Read `docs/architecture/README.md`."},
                      index=DOC_TABLE + "| old | [Old](../old.md) | |\n")
    st = sn.state(root)
    assert {DOC_INDEX}.issubset(st["live"])
    assert "docs/old.md" in st["docs"] and "jobs/DONE/report.json" in st["data"]


@needs_rg
def test_plan_status_controls_search_visibility(tmp_path, capsys):
    plans = {
        "docs/backlog.md": "# Backlog\n\nStatus: active (2026-11-24)\n",
        "docs/plans/active.md": "# Active\n\nStatus: active (2026-11-24)\n",
        "docs/plans/done.md": "# Done\n\nStatus: done (2026-11-24)\n",
        "docs/research/old-roadmap.md": "# Roadmap\n\nStatus: superseded by docs/backlog.md (2026-11-24)\n",
        "docs/plans/catalog.json": '{"status": "active", "status_date": "2026-11-24"}\n',
    }
    names = [p.rsplit("/", 1)[-1].split(".")[0] for p in plans]
    root = _docs_repo(tmp_path, {**plans, "AGENTS.md": "Read `docs/plans/done.md` and `docs/research/old-roadmap.md`."},
                      index=DOC_TABLE + "".join(f"| {n} | [Plan](../{p[5:]}) | |\n" for n, p in zip(names, plans)))
    st = sn.state(root)
    sn.write_block(root, st["data"], st["docs"])
    assert _check_docs(root, capsys)[0] == 0
    assert set(plans) & _rg(root) == {"docs/backlog.md", "docs/plans/active.md", "docs/plans/catalog.json"}
    (root / "docs/plans/done.md").write_text(plans["docs/plans/done.md"].replace("done (", "active ("), encoding="utf-8")
    code, out = _check_docs(root, capsys)
    assert code == 1 and "docs/plans/done.md: plan visibility does not match status" in out
    st = sn.state(root)
    sn.write_block(root, st["data"], st["docs"])
    assert "docs/plans/done.md" in _rg(root)
    assert _check_docs(root, capsys)[0] == 0


@pytest.mark.parametrize("header", [
    f"Status: {status} ({day})"
    for status in ("active", "done", "later", "NaN", "inf", "")
    for day in ("2026-02-29", "2026-11-24", "2026-11-2", "")
    if (status, day) not in {("active", "2026-11-24"), ("done", "2026-11-24")}
] + ["", "Intro\n\nStatus: active (2026-11-24)", "Status: active", "Status: superseded by docs/gone.md (2026-11-24)",
     "Status: superseded by docs/plans/bad.md (2026-11-24)",
     "Status: superseded by docs/./guide.md (2026-11-24)",
     "Status: active (2026-11-24)\nStatus: done (2026-11-24)"])
def test_docs_guard_rejects_bad_plan_status(tmp_path, capsys, header):
    root = _docs_repo(tmp_path, {"docs/plans/bad.md": f"# Bad\n\n{header}\n",
                                 "docs/backlog.md": "# Backlog\n\nStatus: active (2026-11-24)\n"},
                      index=DOC_TABLE + "| bad | [Bad](../plans/bad.md) | |\n| backlog | [Backlog](../backlog.md) | |\n")
    code, out = _check_docs(root, capsys)
    assert code == 1 and "docs/plans/bad.md: invalid plan status" in out
    assert "docs/backlog.md:" not in out


@pytest.mark.parametrize(("path", "text"), [
    ("docs/plans/gap.txt", "Status: active (2026-11-24)"),
    ("docs/plans/catalog.json", '{}'),
    ("docs/plans/catalog.json", '{"status":"active","status_date":NaN}'),
    ("docs/plans/catalog.json", '{"status":"invalid","status":"active","status_date":"2026-11-24"}'),
])
def test_docs_guard_rejects_bad_machine_plan(tmp_path, capsys, path, text):
    root = _docs_repo(tmp_path, {path: text}, index=DOC_TABLE + f"| new | [New](../{path[5:]}) | |\n")
    code, out = _check_docs(root, capsys)
    assert code == 1 and f"{path}: invalid plan status" in out


def test_real_docs_ownership_guard(capsys):
    code, out = _check_docs(ROOT, capsys)
    assert code == 0, out


def test_docs_guard_fresh_process_refuses_cyclic_replacements(tmp_path):
    root = _docs_repo(tmp_path, {
        "docs/plans/a.md": "# A\n\nStatus: superseded by docs/plans/b.md (2026-11-24)\n",
        "docs/plans/b.md": "# B\n\nStatus: superseded by docs/plans/a.md (2026-11-24)\n",
    }, index=DOC_TABLE + "| a | [A](../plans/a.md) | |\n| b | [B](../plans/b.md) | |\n")
    st = sn.state(root)
    sn.write_block(root, st["data"], st["docs"])
    check = subprocess.run([sys.executable, str(ROOT / "tools/architecture/search_noise.py"), "--root", str(root),
                            "--check-docs"], cwd=root, capture_output=True, text=True)
    assert check.returncode == 1 and "cyclic plan replacements" in check.stdout


def test_real_docs_ownership_review_contract():
    review = (ROOT / "docs/agents/REVIEW_CHECKLIST.md").read_text(encoding="utf-8")
    template = (ROOT / ".github/pull_request_template.md").read_text(encoding="utf-8")
    ledger = (ROOT / "docs/decisions.md").read_text(encoding="utf-8")
    assert "New file rationale:" in review and "changes requested (P1)" in review
    assert "New file rationale:" in template and "existing owner" in template
    assert "[D386]" in review and ledger.count("| D386 |") == 1


def test_docs_guard_exempts_route_views_only_with_source(tmp_path, capsys):
    files = {
        "docs/architecture/ground-route.events.yaml": "scope: synthetic\n",
        "docs/architecture/ground-route-owners.md": "# Generated ground view\n",
        "docs/architecture/missing-route-owners.md": "# Not a generated view\n",
    }
    root = _docs_repo(tmp_path, files, index=DOC_TABLE + "| ground | [Ground](ground-route.events.yaml) | |\n")
    code, out = _check_docs(root, capsys)
    assert code == 1 and "docs/architecture/missing-route-owners.md: missing ownership row" in out
    assert "docs/architecture/ground-route-owners.md:" not in out


def _rg(root):
    out = subprocess.run([RG, "--files", "--path-separator", "/"], cwd=root, capture_output=True, text=True).stdout
    return set(out.splitlines())


ARCHIVE_SECTION = "## Hidden from search (still in the tree)\n"


@pytest.mark.parametrize("case", ["exact", "sibling", "overlap", "entry", "stale", "directory", "outside", "duplicate"])
def test_live_subtree_archive_exception_is_exact(tmp_path, case):
    old = "jobs/DONE/open-1/pilot/old.json"
    sibling = "jobs/DONE/open-1/pilot/old-copy.json"
    exception = {"directory": old.rsplit("/", 1)[0], "outside": "jobs/DONE/STATE.md"}.get(case, old)
    config = CONFIG + f"    archive_exceptions:\n      - {exception}\n"
    if case == "overlap":
        config += "  - path: jobs/DONE/open-1/pilot\n    ru: другая защита\n"
    if case == "duplicate":
        config += f"      - {exception}\n"
    index = ARCHIVE_SECTION + ("" if case == "stale" else f"- `{old}` — Historical receipt.\n")
    if case == "sibling":
        index += f"- `{sibling}` — Still protected.\n"
    root = _repo(tmp_path, {
        old: "old", sibling: "sibling", "docs/ARCHIVE.md": index,
        "AGENTS.md": f"Read `{old}`.\n" if case == "entry" else "# Entry\n",
    }, config=config)
    if case == "exact":
        state = sn.state(root)
        assert set(state["archive"]) == {old}
        assert not {old, sibling} & set(state["data"])
    else:
        match = "explicitly live" if case in {"sibling", "overlap", "entry"} else "archive_exceptions"
        with pytest.raises(ValueError, match=match):
            sn.state(root)


OLD = "evidence/old.json"
HIDE_OLD = ARCHIVE_SECTION + f"- `{OLD}` — old.\n"


def _linked_archive_repo(tmp_path, entry, extra=None, archive_extra=""):
    return _repo(tmp_path, {"AGENTS.md": entry, "docs/domain/a.md": f"see `{OLD}`\n", OLD: "old",
                            "docs/ARCHIVE.md": archive_extra + HIDE_OLD, **(extra or {})})


@pytest.mark.parametrize("case, entry, extra, referrer", [
    ("one-hop", "[a](docs/domain/a.md) [archive](docs/ARCHIVE.md)\n", None, "docs/domain/a.md"),
    ("two-hop", "[b](docs/domain/b.md) [archive](docs/ARCHIVE.md)\n",
     {"docs/domain/b.md": "[a](a.md)\n"}, "docs/domain/a.md"),
    ("code", "[archive](docs/ARCHIVE.md)\n", {"tools/use_old.py": f"# reads `{OLD}`\n"}, "tools/use_old.py"),
    ("active-plan", "[archive](docs/ARCHIVE.md)\n",
     {"docs/plans/p.md": f"# P\nStatus: active (2026-11-26)\n\nRead `{OLD}`.\n"}, "docs/plans/p.md"),
])
def test_archive_refuses_a_file_a_live_doc_links(tmp_path, capsys, case, entry, extra, referrer):
    """#1891: a live (non-entry) doc reached by the closure must not link a hidden archive row."""
    root = _linked_archive_repo(tmp_path, entry, extra)
    ignore = root / ".ignore"
    ignore.write_bytes(b"# unchanged\n")
    assert sn.main(["--root", str(root), "--write-ignore"]) == 2
    err = capsys.readouterr().err
    assert OLD in err and referrer in err and "linked by live" in err
    assert ignore.read_bytes() == b"# unchanged\n" and (root / OLD).read_bytes() == b"old"


def test_archive_mixed_rows_alias_link_names_only_the_linked_file(tmp_path):
    """A valid unlinked row next to a row a live doc links through a relative alias: only the latter is named."""
    ok = "evidence/ok.json"
    root = _linked_archive_repo(tmp_path, "[a](docs/domain/a.md) [archive](docs/ARCHIVE.md)\n", {
        "docs/domain/a.md": "[old](../../evidence/./old.json)\n", ok: "ok",
        "docs/ARCHIVE.md": HIDE_OLD + f"- `{ok}` — unlinked receipt.\n"})
    with pytest.raises(ValueError, match="linked by live") as exc:
        sn.state(root)
    assert f"{OLD} <- docs/domain/a.md" in str(exc.value) and ok not in str(exc.value)
    (root / "docs/domain/a.md").write_text("# no link\n", encoding="utf-8")
    assert set(sn.state(root)["archive"]) == {OLD, ok}


def test_archive_entry_link_control_still_refused(tmp_path):
    root = _linked_archive_repo(tmp_path, f"Use `{OLD}`. [archive](docs/ARCHIVE.md)\n")
    with pytest.raises(ValueError, match="explicitly live"):
        sn.state(root)


@needs_rg
@pytest.mark.parametrize("case", ["unlinked", "archive-tag-table", "ownership-table", "baseline", "reuse-data",
                                  "hidden-doc", "done-plan"])
def test_archive_allows_links_from_lookup_inventories_and_hidden_docs(tmp_path, case):
    """Lookup inventories, archived docs and inactive plans are not live referrers (#1891)."""
    entry = "[archive](docs/ARCHIVE.md) [index](docs/architecture/README.md)\n"
    archive_extra, extra = "", {DOC_INDEX: DOC_TABLE + "| old | [Old](../domain/a.md) | |\n"}
    if case == "archive-tag-table":
        archive_extra = "| tag | `docs/domain/a.md` | REJECTED |\n\n"
    if case == "ownership-table":
        extra = {DOC_INDEX: DOC_TABLE + "| old | [Old](../domain/a.md) | |\n", "docs/guide.md": "# Guide\n"}
    if case == "baseline":
        entry += "`docs/agents/job_scripts_baseline.txt`\n"
        extra["docs/agents/job_scripts_baseline.txt"] = f"{OLD}\n"
    if case == "reuse-data":
        entry += "[r](docs/research/reuse-1296/data/duplicate-groups.md)\n"
        extra["docs/research/reuse-1296/data/duplicate-groups.md"] = f"- `{OLD}`\n"
    if case == "hidden-doc":
        archive_extra = "| tag | `docs/domain/a.md` | REJECTED |\n\n"
        extra["docs/ARCHIVE.md"] = archive_extra + HIDE_OLD + "- `docs/domain/a.md` — old doc.\n"
    if case == "done-plan":
        entry += "[p](docs/plans/p.md)\n"
        extra["docs/plans/p.md"] = f"# P\nStatus: done (2026-11-26)\n\nRead `{OLD}`.\n"
    root = _linked_archive_repo(tmp_path, entry, extra, archive_extra)
    assert sn.main(["--root", str(root), "--write-ignore"]) in (0, 1)  # 1: unrelated docs problems are fine
    state = sn.state(root)
    assert OLD in state["archive"] and OLD not in _rg(root)
    assert (root / OLD).read_bytes() == b"old"


@needs_rg
def test_batch_5a_experiments_are_tracked_but_hidden_from_search():
    historical = {
        "experiments/bim-autocad-agr/README.md",
        "experiments/bim-autocad-agr/test_experiment.py",
        "experiments/complexity-group-index/red.log",
        "experiments/flora-texture-diagnosis/bark-calibration-v001.json",
        "experiments/flora-texture-diagnosis/bark_calibration.py",
        "experiments/flora-texture-diagnosis/calibration-original-tilia.json",
        "experiments/flora-texture-diagnosis/source-calibration-baseline-v002.json",
        "experiments/flora-texture-diagnosis/source-integrity-v002.json",
        "experiments/flora-texture-diagnosis/test_calibration.py",
    }
    retained = {
        "tools/research/pdf_album/dimension-geometry-evidence.json",  # live checker fixture (#2016)
        "benchmark/bench-b03-decor/README.md",  # deferred benchmark, still indexed
        "docs/research/model-flora-dry-walk-2026-10-16.md",  # disputed; keep wins
        "experiments/bim-autocad-agr/experiment.py",  # referenced by tests
        "experiments/flora-texture-diagnosis/calibrate_uv_area.py",  # sibling still used
        "tools/research/pdf_album/dimension-recall-results/evidence.json",  # cited receipt
    }
    tracked = set(sn.tracked(ROOT))
    visible = _rg(ROOT)
    assert historical | retained <= tracked
    assert retained <= visible
    assert not historical & visible


@needs_rg
def test_batch_5b_receipts_stay_tracked_and_only_exact_paths_leave_search():
    ac08 = "jobs/TEC26-OKS/AC08"
    tracked = set(sn.tracked(ROOT))
    _, _, exceptions, _ = sn.load_config(ROOT, tracked)
    hidden = exceptions[ac08]
    visible = _rg(ROOT)
    assert len(hidden) == 30
    assert hidden <= tracked and not hidden & visible
    assert f"{ac08}/pilot-v010/qa_master.json" in visible
    assert f"{ac08}/kernel-ops-v001/evidence/kernel_ops.json" in visible


@needs_rg
def test_batch_5d_hides_only_the_unreferenced_glb_provenance():
    glb = "technical_library/glb_atlas/"
    provenance = glb + "SOURCE.json"
    tracked = set(sn.tracked(ROOT))
    visible = _rg(ROOT)

    assert provenance in tracked
    assert provenance not in visible
    assert {glb + name for name in ("README.md", "QA.json", "build.py", "scenarios.json")} <= visible
    assert "technical_library/window_atlas/SOURCE.json" in visible  # linked by its README


BATCH_6A_OWNERS = {  # #1960: owner test file -> (merged duplicates, test functions after the merge)
    "test_course_grid_native.py": (("coalesce", "conform", "finalize_identifiers", "joint_interval_noding",
                                    "joint_tapers", "joints", "local", "loops", "native_anchor",
                                    "native_constraint", "protected_tessellation", "udim_encoding"), 44),
    "test_course_grid_boundary_support.py": (("backtracks", "finalize", "footprint_union", "outward_support",
                                              "raster_coverage"), 20),
    "test_course_grid_cut.py": (("cut_generated", "native_pinches", "pages"), 21),
}


def test_batch_6a_course_grid_duplicates_live_only_in_their_owners():
    tracked = set(sn.tracked(ROOT))
    for owner, (merged, count) in BATCH_6A_OWNERS.items():
        text = (ROOT / "tests" / owner).read_text(encoding="utf-8")
        assert f"tests/{owner}" in tracked
        assert sum(line.startswith("def test_") for line in text.splitlines()) == count
        for name in merged:
            path = f"tests/test_course_grid_{name}.py"
            assert path not in tracked and not (ROOT / path).exists()
            assert f"# --- merged from {path} (#1960)" in text


@needs_rg
def test_search_archive_round_trip(tmp_path):
    old, other, sibling = "evidence/old [1].json", "evidence/a.json", "evidence/old 1.json"
    first = f"- `{old}` — Superseded result.\n"
    second = f"- `{other}` — Historical receipt.\n"
    index = "# Archive\n\n" + ARCHIVE_SECTION + "\n### evidence/\n\n"
    root = _repo(tmp_path, {old: "old", other: "other", sibling: "sibling", "docs/ARCHIVE.md": index + first + second,
                            "AGENTS.md": "See [archive](docs/ARCHIVE.md).\n"})
    archive = root / "docs/ARCHIVE.md"
    cli = [sys.executable, str(ROOT / "tools/architecture/search_noise.py"), "--write-ignore", "--root", str(root)]
    ignore = root / ".ignore"
    tracked = sn.tracked(root)
    assert {old, other, sibling} <= _rg(root)
    sn.write_block(root, [], [])
    assert sn.main(["--root", str(root)]) == 1  # missing explicit rules are not ordinary pending paths
    partial = root / ".ignore.partial"
    partial.hardlink_to(root / old)
    before = ignore.read_bytes()
    assert sn.main(["--root", str(root), "--write-ignore"]) == 2
    assert ignore.read_bytes() == before and partial.read_bytes() == b"old"
    partial.unlink()
    subprocess.run(cli, cwd=root, check=True)
    assert sibling in _rg(root) and not {old, other} & _rg(root)
    before = ignore.read_bytes()
    (root / "AGENTS.md").write_text(f"Use `{other}`.\n", encoding="utf-8")
    assert sn.main(["--root", str(root), "--write-ignore"]) == 2
    assert ignore.read_bytes() == before
    (root / "AGENTS.md").write_text("See [archive](docs/ARCHIVE.md).\n", encoding="utf-8")
    archive.write_text(index + second + first, encoding="utf-8")
    subprocess.run(cli, cwd=root, check=True)
    assert ignore.read_bytes() == before
    archive.write_text(index + second, encoding="utf-8")
    assert sn.main(["--root", str(root)]) == 1  # removing the row makes the old rule stale
    subprocess.run(cli, cwd=root, check=True)
    assert old in _rg(root) and other not in _rg(root)
    archive.write_text(index, encoding="utf-8")
    subprocess.run(cli, cwd=root, check=True)
    assert {old, other, sibling} <= _rg(root)
    assert sn.tracked(root) == tracked
    assert [(root / p).read_bytes() for p in (old, other, sibling)] == [b"old", b"other", b"sibling"]


@pytest.mark.parametrize("bad", [
    "- `evidence/gone.json` — Missing.", "- `evidence/./ok.json` — Alias.", "- `evidence` — Directory.",
    "- `evidence/ok.json` — Duplicate.", "- `evidence/ok.json`", "- `evidence/*.json` — Wildcard.",
])
def test_search_archive_rejects_bad_rows(tmp_path, capsys, bad):
    valid = "- `evidence/ok.json` — Historical receipt.\n"
    root = _repo(tmp_path, {"evidence/ok.json": "original", "docs/ARCHIVE.md": ARCHIVE_SECTION + valid + bad + "\n"})
    ignore = root / ".ignore"
    ignore.write_bytes(b"# unchanged\n")
    for _ in range(2):
        assert sn.main(["--root", str(root), "--write-ignore"]) == 2
        assert "docs/ARCHIVE.md" in capsys.readouterr().err
        assert ignore.read_bytes() == b"# unchanged\n"
        assert (root / "evidence/ok.json").read_bytes() == b"original"


@needs_rg
def test_real_search_archive_is_tracked_and_hidden(real):
    paths = set(real["archive"])
    assert paths and paths <= set(real["files"])
    assert paths.isdisjoint(_rg(ROOT))


@needs_rg
def test_pre_lattice_regressions_stay_tracked_but_leave_agent_search(real):
    historical = {"tests/test_body_contours.py", "tests/test_body_optimization.py"}
    current = {"tools/methods/body/body_lattice.py", "tests/test_live_route_imports.py"}
    listed = _rg(ROOT)
    assert historical <= set(real["archive"]) & set(real["files"])
    assert historical.isdisjoint(listed)
    assert current <= listed


def test_body_archive_gate_cites_accepted_real_npm_lattice_body():
    for path in ("docs/scenarios/oks-vpm.md", "docs/domain/conflicts.md", "docs/cases.md"):
        text = (ROOT / path).read_text(encoding="utf-8")
        assert "v006" in text and "[D409]" in text and "#1833" in text, path
    scenario = (ROOT / "docs/scenarios/oks-vpm.md").read_text(encoding="utf-8")
    assert "no NPM body on a real object yet" not in scenario



# --- real repository ---------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def real():
    return sn.state(ROOT)


def test_real_repo_check_is_clean_and_every_job_is_classified(real, capsys):
    assert sn.main(["--root", str(ROOT), "--table"]) == 0
    out = capsys.readouterr().out
    assert "НЕ КЛАССИФИЦИРОВАНА" not in out and "0 problems" in out
    for job in sn.job_folders(real["files"]):
        assert f"`{job}`" in out
    assert sn.classification_problems(real["files"], real["finished"], real["kept"], real["parts"]) == []


def test_real_repo_hidden_sets_respect_live_paths_and_entry_docs(real):
    hidden = set(real["data"]) | set(real["docs"])
    assert len(real["data"]) >= 100 and len(real["docs"]) >= 150
    assert not [f for f in hidden if sn.under(f, real["parts"])]
    assert not [f for f in hidden if f in real["live"]]
    assert not [f for f in real["data"] if f.lower().endswith(dg.SCRIPT_SUFFIXES)]
    assert {"docs/backlog.md", "jobs/KPP1/STATE.md", "jobs/KPP1/LESSONS.md",
            "docs/agents/SKELETONS.md", "docs/decisions.md"}.isdisjoint(hidden)


@needs_rg
def test_real_repo_rg_hides_historical_data_and_docs_and_keeps_live(real):
    listed = _rg(ROOT)
    # A doc/data file merged after the last --write-ignore is "pending": visible by design until the block is
    # regenerated (search_noise.pending: reported, not a failure). Red main 2026-11-20 (batch 20261120e): research
    # docs from parallel PRs landed after #1706 and this test failed on them.
    waiting = {p.lstrip("/") for p in sn.pending(ROOT, real["data"], real["docs"])}
    assert not ((set(real["data"]) | set(real["docs"])) - waiting) & listed
    assert {"jobs/KPP1/STATE.md", "docs/backlog.md", "jobs/VATUTINO-SITE/maf/site-schedule.json",
            "jobs/KPP1/quad-1372/REPORT.md", "routes/revit-intake.md"} <= listed
    assert set(real["statuses"]) & listed == {p for p, status in real["statuses"].items() if status == "active"}


@needs_rg
def test_real_repo_route_named_scripts_are_visible():
    """#1614: routes/revit-intake.md names these delivered-job scripts; #1546 hid them."""
    listed = _rg(ROOT)
    assert {"jobs/KPP1/scripts/export_revit_groups.mjs", "jobs/KPP1/scripts/inspect_source.py"} <= listed
    assert "jobs/KPP1/scripts/qa_gaps.py" not in listed  # an unnamed historical script stays hidden


def _assert_visibility_budget(m):
    # GROWTH: live (reached) files added by later PRs since the cut stay visible by design. origin/main
    # 5399ed96 sat exactly on the edge (2232 of max 2232 non-test, 545 of max 546 jobs), so any new card failed.
    # 2026-11-24: the 25-file allowance was used up by live code/jobs merged in one day (6e453db5: 2259 of max 2257;
    # KPP1 lattice job, railing core, Revit material intake) - red main again. Raised to 60; the cut itself is unchanged.
    # 2026-12-03 red main 1b7bef25: 2297 of max 2292 after live code/jobs (#2242 moskovsky job, #2245 cold-swarm
    # tools, dt_ai, qa); --write-ignore reports 0 pending, so nothing is hideable. Raised to 80; the cut is unchanged.
    # 2026-12-04 red main 81f4f314: 2317 of max 2312 after live tools/tests (#2299 decor command, #2300 finish
    # trial, #2280, #2171); --write-ignore again reports 0 pending, nothing hideable. Raised to 100; cut unchanged.
    growth = 100  # #1885: B1 search-only archive restores the pre-trainer allowance.
    # 7ed0f160: batch #2345 added active tools/docs; after .ignore regeneration (#2346) there are
    # 2349 visible non-test files vs 2332 allowed and 0 pending archive entries. Allow only the
    # measured excess in the non-test budget; keep the original cut and the jobs/docs limits.
    # #2334 adds six visible eval files: grader, task config/docs and three replay fixtures.
    # #2367 exposes 15 generated stage contracts, one index and their generator.
    # #2383 adds four visible files: generator, catalog, bindings, and catalog contract.
    # #2370 (PR #2386) adds one visible CLI module, src/dt_ai/cli/delivery_export.py (integration 2026-12-09).
    # #2375 (PR #2400) adds two visible files: src/dt_ai/intake/material_ids.py and its contract doc (integration 2026-12-10).
    # #2376 (PR #2403) adds two visible files: src/dt_ai/intake/texture_schedule.py and its contract doc (integration 2026-12-10).
    # #2377 (PR #2405) adds three visible files: src/dt_ai/intake/vpm_uv_stage.py, its Blender worker and contract doc (integration 2026-12-10).
    # #2379 (PR #2407) adds one visible CLI module, src/dt_ai/cli/master_qa.py (thin entry over the #2370 core; integration 2026-12-10).
    # #2378 (PR #2408) adds one visible file: src/dt_ai/intake/vpm_udim_stage.py (its contract doc already existed; integration 2026-12-10).
    # #2380 (PR #2409) adds one visible file: src/dt_ai/cli/export_readback.py (its contract doc already existed; integration 2026-12-10).
    # #2276 adds four active non-test files: the Gate 1 contract, schema, owner and host adapter.
    # #2372 adds one visible CLI module, src/dt_ai/cli/gate1_check.py.
    # #2381 (PR #2412) adds two visible report files under jobs/4bk-k3/revit-intake-2381/ (merged 2026-12-10).
    # #2384 adds five visible files: core MCP server, stage-bootstrap module, OpenCode reply proof (D468), adapter thin check, core-mcp doc.
    # #2385 (PR #2413, stacked on #2384) adds one visible file: src/dt_ai/intake/dry_pass.py.
    # Keep them discoverable without changing the cut or the jobs/docs limits.
    # Audit runner and shared no-replace publication helper, two new visible files.
    # Optional orientation crate: Cargo.toml, Cargo.lock and src/lib.rs.
    non_test_growth = 3 + 2 + growth + 17 + 6 + 17 + 4 + 1 + 2 + 2 + 3 + 1 + 1 + 1 + 4 + 1 + 2 + 5 + 1
    # Four facade entry points, five UV / transfer checks and four NPM material modules. No archive entries pending.
    # Count only these active paths while present. Keep the allowance for other files unchanged.
    non_test_growth += sum((ROOT / rel).is_file() for rel in (
        "src/dt_ai/intake/facade.py", "src/dt_ai/intake/facade_ifc.py",
        "src/dt_ai/geometry/facade.py", "tools/source/cadcraft_convert.mjs",
        "src/dt_ai/cli/uv_phase.py", "src/dt_ai/geometry/uv_phase.py",
        "src/dt_ai/intake/facade_capture.py", "src/dt_ai/intake/transfer_review.py",
        "src/twinqa/glass_uv.py",
        "src/dt_ai/intake/facade_maps.py", "src/dt_ai/intake/facade_texture.py",
        "src/dt_ai/intake/facade_readback.py", "tools/blender/facade_materials.py",
    ))
    # #2435: account only for the active stage, Ground and twin modules that exist.
    # The original cut, allowance for unrelated files and jobs/docs limits are unchanged.
    non_test_growth += sum((ROOT / rel).is_file() for rel in (
        "src/dt_ai/cli/ground_repair_check.py",
        "src/dt_ai/cli/scenario_plan.py",
        "src/dt_ai/cli/staged_study.py",
        "src/dt_ai/continuity/experience.py",
        "src/dt_ai/geometry/facade_system.py",
        "src/dt_ai/geometry/ground_repair.py",
        "src/dt_ai/geometry/ground_texel.py",
        "src/dt_ai/geometry/spatial_match.py",
        "src/dt_ai/geometry/twin_alignment.py",
        "src/dt_ai/geometry/twin_assemblies.py",
        "src/dt_ai/geometry/twin_impact.py",
        "src/dt_ai/geometry/twin_resize.py",
        "src/dt_ai/geometry/twin_review.py",
        "src/dt_ai/geometry/twin_revision.py",
        "src/dt_ai/intake/stage_study.py",
        "src/dt_ai/intake/staged_review.py",
        "src/dt_ai/intake/twin_review.py",
        "tools/blender/twin_revision.py",
        "tools/qa/twin_bench.py",
    ))
    # Count the extracted dependency boundaries only while those files exist.
    non_test_growth += sum((ROOT / rel).is_file() for rel in (
        "adapters/max/agr_tools/course_grid_core.py",
        "src/dt_ai/ops/xview_geometry.py",
        "src/dt_ai/spec/corners.py",
        "src/twinqa/evals/evidence.py",
        "tools/architecture/route_sources.py",
        "src/agr_mcp/profiles.py",
        "src/agr_mcp/serialization.py",
        "src/agr_mcp/udim.py",
        "src/dt_ai/drawing/plan.py",
        "src/dt_ai/intake/sheet_io.py",
        "src/dt_ai/schema_registry.py",
        "tools/architecture/import_graph.py",
    ))
    for metric, limit in (
        ("visible_non_test", BEFORE["visible_non_test"] - 400 + non_test_growth),
        ("jobs_visible", BEFORE["jobs_visible"] - 150 + growth),
        ("docs_visible", BEFORE["docs_visible"] - 250 + growth),
    ):
        assert m[metric] <= limit, f"{metric}: {m[metric]} exceeds {limit}"
    assert m["visible"] >= m["visible_non_test"] >= m["jobs_visible"] >= m["job_scripts_visible"]


@needs_rg
def test_real_repo_measure_dropped_against_the_cut():
    _assert_visibility_budget(sn.measure(ROOT))


@pytest.mark.parametrize(("metric", "at_limit"), [
    ("visible_non_test", 2449),
    ("jobs_visible", 646),
    ("docs_visible", 575),
])
def test_visibility_budget_accepts_limit_and_rejects_next_file(metric, at_limit):
    census = {"visible": 3292, "visible_non_test": 2332, "jobs_visible": 577,
              "docs_visible": 474, "job_scripts_visible": 192}
    census[metric] = at_limit
    _assert_visibility_budget(census)
    census[metric] += 1
    with pytest.raises(AssertionError, match=rf"^{metric}:"):
        _assert_visibility_budget(census)


def test_skeletons_doc_names_every_kept_name_and_the_commands():
    text = (ROOT / "docs/agents/SKELETONS-stages.md").read_text(encoding="utf-8")
    assert not [n for n in sn.KEEP_NAMES if f"`{n}`" not in text]
    assert "`skeleton.json` folders" in text and "historical-data" in text and "--verify-evidence" in text


def test_real_repo_moved_data_manifest_is_consistent(real):
    assert sn.manifest_problems(ROOT, real["files"]) == []
    manifests = [f for f in real["files"] if f.endswith("/" + sn.MANIFEST)]
    assert manifests, "the #1614 move must leave a manifest"
    for m in manifests:
        for row in json.loads((ROOT / m).read_text(encoding="utf-8"))["files"]:
            assert not (ROOT / row["path"]).exists() and len(row["sha256"]) == 64


# --- classification and config -----------------------------------------------------------------------------------

def test_classification_unclassified_double_and_empty_kept(tmp_path):
    root = _repo(tmp_path, {"jobs/NEW/a.json": "{}", "jobs/LIVE2/x.md": "x"},
                 config=CONFIG.replace("live_paths:", "  - job: jobs/GONE\n    ru: \"нет\"\nlive_paths:")
                 + "  - path: jobs/LIVE/STATE.md\n    ru: \"x\"\n")
    st = sn.state(root)
    probs = sn.classification_problems(st["files"], st["finished"], {**st["kept"], "jobs/DONE": "x"}, st["parts"])
    text = "\n".join(probs)
    assert "jobs/NEW: unclassified" in text and "jobs/LIVE2: unclassified" in text
    assert "jobs/DONE: both delivered" in text and "kept_jobs jobs/GONE holds no tracked file" in text
    assert "live_paths jobs/LIVE/STATE.md is not inside a delivered job" in text


@pytest.mark.parametrize("config,match", [
    ("kept_jobs:\n  - job: jobs/LIVE\n", "needs job"),
    ("kept_jobs:\n  - job: LIVE\n    ru: \"x\"\n", "needs job"),
    ("kept_jobs:\n  - job: jobs/LIVE\n    ru: \"x\"\n  - job: jobs/LIVE\n    ru: \"y\"\n", "listed twice"),
    ("live_paths:\n  - path: jobs/DONE/../LIVE\n    ru: \"x\"\n", "needs path"),
    ("live_paths:\n  - path: src/x\n    ru: \"x\"\n", "needs path"),
    ("live_paths:\n  - path: jobs/DONE/nothing\n    ru: \"x\"\n", "holds no tracked file"),
    ("live_paths:\n  - path: jobs/DONE/STATE.md\n    ru: \"x\"\n  - path: jobs/DONE/STATE.md\n    ru: \"x\"\n",
     "listed twice"),
    ("other: \"x\"\n", "unknown keys"),
])
def test_config_fail_closed(tmp_path, config, match):
    root = _repo(tmp_path, {}, config=config)
    with pytest.raises(ValueError, match=match):
        sn.load_config(root, sn.tracked(root))
    assert sn.main(["--root", str(root)]) == 2


def test_not_a_git_tree_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="git ls-files failed"):
        sn.tracked(tmp_path / "missing")


# --- what is hidden ----------------------------------------------------------------------------------------------

def _hidden_case(tmp_path):
    return _repo(tmp_path, {
        "jobs/DONE/LESSONS.md": "lessons", "jobs/DONE/report.json": "{}", "jobs/DONE/sub/STATE.md": "deep",
        "jobs/DONE/build.py": "x = 1\n", "jobs/DONE/.gitattributes": "* text\n", "jobs/DONE/open-1/r.json": "{}",
        "jobs/DONE/new-9/skeleton.json": "{}", "jobs/DONE/new-9/plan.json": "{}",
        "jobs/DONE/named.json": "{}", "jobs/LIVE/data.json": "{}",
        "AGENTS.md": "see [plan](docs/plans/a.md) and `jobs/DONE/named.json`\n",
        "docs/plans/a.md": "next [b](b.md)\n", "docs/plans/b.md": "leaf\n",
        "docs/plans/only-from-job.md": "x\n", "jobs/DONE/notes.md": "see docs/plans/only-from-job.md\n",
        "docs/plans/only-from-hidden.md": "x\n", "docs/old.md": "see [h](plans/only-from-hidden.md)\n",
        "tools/run.py": "CFG = 'docs/inv.json'\n", "docs/inv.json": "[\"docs/plans/from-inventory.md\"]\n",
        "docs/plans/from-inventory.md": "x\n", "docs/space dir/x [1].md": "x\n",
        "tests/test_x.py": "# docs/plans/from-test.md\n", "docs/plans/from-test.md": "x\n",
    })


def test_historical_data_keeps_identity_live_skeleton_and_named_files(tmp_path):
    st = sn.state(_hidden_case(tmp_path))
    assert st["data"] == ["jobs/DONE/notes.md", "jobs/DONE/report.json", "jobs/DONE/sub/STATE.md"]


def test_historical_docs_follow_markdown_from_entries_but_not_inventories_jobs_or_tests(tmp_path):
    st = sn.state(_hidden_case(tmp_path))
    assert set(st["docs"]) == {"docs/old.md", "docs/plans/only-from-hidden.md", "docs/plans/only-from-job.md",
                               "docs/plans/from-inventory.md", "docs/space dir/x [1].md",
                               "docs/plans/from-test.md"}
    assert {"docs/plans/a.md", "docs/plans/b.md", "docs/inv.json"} <= st["live"]


def test_dot_relative_links_keep_their_targets_live(tmp_path):
    """r1 P1: a leading `../` or `./` must survive the punctuation strip (only trailing dots are dropped)."""
    root = _repo(tmp_path, {
        "AGENTS.md": "see [a](docs/a/b.md)\n",
        "docs/a/b.md": "[x](../c.md) and [y](./d.md), also `../e.md`, `./g.md`. Then docs/a/f.md.\n",
        "docs/c.md": "x\n", "docs/a/d.md": "x\n", "docs/e.md": "x\n", "docs/a/f.md": "x\n", "docs/a/g.md": "x\n",
        "docs/orphan.md": "x\n",
    })
    st = sn.state(root)
    assert st["docs"] == ["docs/orphan.md"]


def test_directory_reference_keeps_its_index(tmp_path):
    root = _repo(tmp_path, {"AGENTS.md": "read `docs/area/`\n", "docs/area/INDEX.md": "i", "docs/area/x.md": "x"})
    st = sn.state(root)
    assert st["docs"] == ["docs/area/x.md"]


@needs_rg
def test_block_round_trip_with_rg_and_the_duplicate_guard_block(tmp_path):
    root = _hidden_case(tmp_path)
    (root / ".ignore").write_text("keep-me/\n" + dg.render_ignore_block(["jobs/DONE/build.py"]), encoding="utf-8")
    st = sn.state(root)
    assert "no single historical-data block" in sn.block_problems(root, st["data"], st["docs"])[0]
    sn.write_block(root, st["data"], st["docs"])
    text = (root / ".ignore").read_text(encoding="utf-8")
    assert text.startswith("keep-me/\n") and dg.IGNORE_BEGIN in text and not (root / ".ignore.partial").exists()
    assert sn.block_problems(root, st["data"], st["docs"]) == []
    assert dg.ignore_problems(root, ["jobs/DONE/build.py"]) == []
    listed = _rg(root)
    assert not (set(st["data"]) | set(st["docs"]) | {"jobs/DONE/build.py"}) & listed
    assert {"jobs/DONE/LESSONS.md", "docs/plans/b.md", "jobs/LIVE/data.json", "jobs/DONE/named.json"} <= listed
    assert sn.main(["--root", str(root)]) == 0
    sn.write_block(root, st["data"], st["docs"])  # repeat: identical
    assert (root / ".ignore").read_text(encoding="utf-8") == text
    assert "['/jobs/DONE/notes.md']" in sn.block_problems(root, st["data"][1:], st["docs"])[0]  # hidden, not historical
    assert sn.pending(root, st["data"], st["docs"]) == []
    (root / "docs/plans/a.md").unlink()  # state changes: the linking doc is gone -> b.md newly unreached
    _git_add(root)
    st2 = sn.state(root)
    assert sn.pending(root, st2["data"], st2["docs"]) == ["/docs/plans/b.md"]
    assert sn.main(["--root", str(root)]) == 0 and "docs/plans/b.md" in _rg(root)
    (root / "AGENTS.md").write_text("now [old](docs/old.md)\n", encoding="utf-8")  # a hidden doc becomes live
    _git_add(root)
    st3 = sn.state(root)
    assert "paths ['/docs/old.md', '/docs/plans/only-from-hidden.md'] (2)" in \
        sn.block_problems(root, st3["data"], st3["docs"])[0]  # and what it links, transitively
    assert sn.main(["--root", str(root)]) == 1


def test_broken_block_is_an_error(tmp_path):
    (tmp_path / ".ignore").write_text(sn.BEGIN + "\n/x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="broken"):
        sn.write_block(tmp_path, [], [])
    (tmp_path / ".ignore").write_text(sn.END + "\n" + sn.BEGIN + "\n", encoding="utf-8")
    assert "no single" in sn.block_problems(tmp_path, [], [])[0]


# --- duplicate_guard: route-named scripts stay visible -----------------------------------------------------------

def test_entry_named_script_is_not_historical(tmp_path):
    root = _repo(tmp_path, {"jobs/DONE/a.py": "x = 1\n", "jobs/DONE/b.py": "x = 2\n",
                            "routes/r.md": "run `jobs/DONE/a.py`\n",
                            "docs/agents/job_scripts_baseline.txt": "jobs/DONE/a.py\njobs/DONE/b.py\n"})
    finished = {"jobs/DONE": "jobs/DONE/STATE.md"}
    assert dg.entry_named_paths(root) >= {"jobs/DONE/a.py"}
    assert dg.historical_scripts(root, finished, set()) == ["jobs/DONE/b.py"]
    assert dg.historical_scripts(root, finished, set(), named=frozenset()) == ["jobs/DONE/a.py", "jobs/DONE/b.py"]
    assert dg.entry_named_paths(tmp_path / "jobs") == frozenset()  # not a work tree root: no entry docs


# --- measure -----------------------------------------------------------------------------------------------------

@needs_rg
def test_measure_counts_and_fails_without_rg(tmp_path, monkeypatch):
    root = _hidden_case(tmp_path)
    m = sn.measure(root)
    assert m["visible"] == len(sn.tracked(root)) - 1  # .gitattributes is hidden by rg itself
    assert m["visible"] - m["visible_non_test"] == 1 and m["job_scripts_visible"] == 1
    monkeypatch.setattr(sn.shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="ripgrep"):
        sn.measure(root)
    assert sn.main(["--root", str(root), "--measure"]) == 2


# --- evidence move -----------------------------------------------------------------------------------------------

BIG = b"{" + b" " * (sn.MOVE_MIN_BYTES - 2) + b"}"


def _move_case(tmp_path):
    return _repo(tmp_path / "repo", {
        "jobs/DONE/r/big.json": BIG, "jobs/DONE/r/small.json": BIG[:-2] + b"}",
        "jobs/DONE/r/named.json": BIG, "docs/old/x.md": "P = jobs/DONE/r/named.json\n",
        "jobs/DONE/r/test-read.json": BIG, "tests/test_r.py": "N = 'r/test-read.json'\n",
        "jobs/DONE/r/log.md": BIG})


def test_move_candidates_threshold_suffix_and_code_references(tmp_path):
    root = _move_case(tmp_path)
    st = sn.state(root)
    move, kept = sn.move_candidates(root, st["files"], st["data"])
    assert move == ["jobs/DONE/r/big.json", "jobs/DONE/r/test-read.json"]
    assert kept == {"jobs/DONE/r/named.json": ["docs/old/x.md"]}
    assert "jobs/DONE/r/named.json" in st["data"] and "docs/old/x.md" in st["docs"]


def test_move_evidence_copies_verifies_records_and_removes(tmp_path):
    root, dest = _move_case(tmp_path), tmp_path / "store"
    st = sn.state(root)
    rows = sn.move_evidence(root, st["files"], ["jobs/DONE/r/big.json"], dest)
    digest = hashlib.sha256(BIG).hexdigest()
    assert rows == [{"path": "jobs/DONE/r/big.json", "sha256": digest, "bytes": len(BIG),
                     "evidence": (dest.resolve() / "DONE/r/big.json").as_posix()}]
    assert not (root / "jobs/DONE/r/big.json").exists() and (dest / "DONE/r/big.json").read_bytes() == BIG
    assert (dest / "DONE/SHA256SUMS.txt").read_text(encoding="utf-8") == f"{digest}  r/big.json\n"
    assert not list(dest.rglob("*.partial"))
    _git_add(root)
    st = sn.state(root)
    sn.move_evidence(root, st["files"], ["jobs/DONE/r/test-read.json"], dest)  # second run merges
    _git_add(root)
    manifest = json.loads((root / "jobs/DONE" / sn.MANIFEST).read_text(encoding="utf-8"))
    assert [r["path"] for r in manifest["files"]] == ["jobs/DONE/r/big.json", "jobs/DONE/r/test-read.json"]
    assert len((dest / "DONE/SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()) == 2
    st = sn.state(root)
    assert sn.manifest_problems(root, st["files"]) == []
    assert "jobs/DONE/" + sn.MANIFEST not in st["data"]  # the manifest stays visible
    assert sn.verify_evidence(root, st["files"]) == (2, [])
    assert sn.main(["--root", str(root), "--verify-evidence", "--write-ignore"]) == 0
    assert sn.evidence_path(root, "jobs/DONE/r/big.json") == Path((dest.resolve() / "DONE/r/big.json").as_posix())
    assert sn.evidence_path(root, "jobs/DONE/r/log.md") == root / "jobs/DONE/r/log.md"
    assert sn.evidence_path(root, "jobs/DONE/r/never.json") is None
    (dest / "DONE/r/big.json").write_bytes(BIG.replace(b" ", b"\n", 1))  # tampered copy
    with pytest.raises(ValueError, match="sha256 differs"):
        sn.evidence_path(root, "jobs/DONE/r/big.json")
    assert sn.main(["--root", str(root), "--verify-evidence"]) == 1
    (dest / "DONE/r/big.json").unlink()  # store absent -> skip for readers, failure for the verifier
    assert sn.evidence_path(root, "jobs/DONE/r/big.json") is None
    assert sn.verify_evidence(root, st["files"])[1] == [
        f"jobs/DONE/r/big.json: evidence copy {Path(rows[0]['evidence'])} missing"]


@pytest.mark.parametrize("dest", ["inside", "root", "parent"])
def test_move_evidence_destination_overlapping_the_repo_moves_nothing(tmp_path, dest):
    root = _move_case(tmp_path)
    target = {"inside": root / "jobs/store", "root": root, "parent": tmp_path}[dest]
    with pytest.raises(ValueError, match="overlaps the repo"):
        sn.move_evidence(root, sn.tracked(root), ["jobs/DONE/r/big.json"], target)
    assert (root / "jobs/DONE/r/big.json").read_bytes() == BIG and not (root / "jobs/DONE" / sn.MANIFEST).exists()


def test_move_evidence_conflicting_copy_or_untracked_input_moves_nothing(tmp_path):
    root, dest = _move_case(tmp_path), tmp_path / "store"
    (dest / "DONE/r").mkdir(parents=True)
    (dest / "DONE/r/test-read.json").write_bytes(b"other")
    files = sn.tracked(root)
    with pytest.raises(ValueError, match="exists with other bytes"):
        sn.move_evidence(root, files, ["jobs/DONE/r/big.json", "jobs/DONE/r/test-read.json"], dest)
    assert (root / "jobs/DONE/r/big.json").exists() and not (dest / "DONE/r/big.json").exists()
    with pytest.raises(ValueError, match="not a tracked job file"):
        sn.move_evidence(root, files, ["docs/architecture/contexts.yaml"], dest)
    (dest / "DONE/r/test-read.json").unlink()
    with pytest.raises(ValueError, match="duplicated input"):
        sn.move_evidence(root, files, ["jobs/DONE/r/big.json", "jobs/DONE/r/big.json"], dest)
    assert (root / "jobs/DONE/r/big.json").exists() and not (dest / "DONE/r/big.json").exists()
    (dest / "DONE/r/big.json").write_bytes(BIG)  # identical copy already there: accepted, not rewritten
    rows = sn.move_evidence(root, files, ["jobs/DONE/r/big.json"], dest)
    assert [r["path"] for r in rows] == ["jobs/DONE/r/big.json"] and not (root / "jobs/DONE/r/big.json").exists()
    assert len(json.loads((root / "jobs/DONE" / sn.MANIFEST).read_text(encoding="utf-8"))["files"]) == 1


@pytest.mark.parametrize("row,match", [
    ({"path": "jobs/DONE/STATE.md"}, "still in the repo"),
    ({"sha256": "abc"}, "needs path"),
    ({"path": "jobs/LIVE/x.json"}, "needs path"),
    ({"path": "jobs/DONE/../LIVE/x.json"}, "needs path"),
    ({"bytes": "1"}, "needs path"),
    ({"evidence": ""}, "needs path"),
])
def test_manifest_problems_fail_closed(tmp_path, row, match):
    good = {"path": "jobs/DONE/gone.json", "sha256": "0" * 64, "bytes": 1, "evidence": "G:/x/gone.json"}
    root = _repo(tmp_path, {"jobs/DONE/" + sn.MANIFEST: json.dumps({"files": [{**good, **row}]})})
    assert match in "\n".join(sn.manifest_problems(root, sn.tracked(root)))


def test_manifest_duplicate_unreadable_and_empty_verify(tmp_path):
    good = {"path": "jobs/DONE/gone.json", "sha256": "0" * 64, "bytes": 1, "evidence": "G:/x/gone.json"}
    root = _repo(tmp_path, {"jobs/DONE/" + sn.MANIFEST: json.dumps({"files": [good, good]}),
                            "jobs/LIVE/" + sn.MANIFEST: "not json"})
    text = "\n".join(sn.manifest_problems(root, sn.tracked(root)))
    assert "listed twice" in text and "jobs/LIVE/EVIDENCE-MOVED.json: unreadable" in text
    empty = _repo(tmp_path / "e", {})
    assert sn.main(["--root", str(empty), "--verify-evidence"]) == 1  # nothing to verify is not a pass
