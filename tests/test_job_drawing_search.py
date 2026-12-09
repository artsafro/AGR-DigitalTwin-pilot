"""new-case: read-only scoped drawing search, with synthetic Revit readbacks."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest


def dump(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def job(tmp_path):
    job_dir = tmp_path / "jobs" / "control"
    job_dir.mkdir(parents=True)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    active = inbox / "control.rvt"
    active.write_bytes(b"synthetic RVT identity, not a native document")
    dump(job_dir / "passport.json", {"project_id": "control"})
    dump(job_dir / "sources.json", {
        "manifest": "external-inputs/1", "registry": "job-sources/1", "job": "control",
        "synthetic": True, "drawing_roots": [str(inbox)],
        "files": [{"kind": "customer-source", "path": str(inbox / "960-missing.rvt"), "sha256": "0" * 64}],
    })
    readback = tmp_path / "readback.json"
    dump(readback, {
        "job": "control", "subject": "W-control", "detail": "Lower window junction", "schema": "drawing-readback/1",
        "files": [{"path": str(active), "sha256": sha(active), "method": "revit-intake",
                   "regions": [{"locator": "АР-12 / Section 2, view ID 90", "region": "Lower left at sill",
                                "observation": "Dimension line across window opening W-control: 960 mm",
                                "dimension_mm": 960}]}],
    })
    return tmp_path, active, readback


def search(root, readback=None):
    from dt_ai.drawing.job_search import search_job

    return search_job(root, "control", subject="W-control", detail="Lower window junction", dimension_mm=960,
                      readback=readback)


def test_rvt_readback_locates_dimension_and_missing_file_stays_unchecked(job):
    root, active, readback = job
    original = {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}
    report = search(root, readback)
    assert report["status"] == "drawing_found"
    assert [(hit["link"], hit["locator"], hit["region"], hit["dimension_mm"])
            for hit in report["confirmed"]] == [(active.as_uri(), "АР-12 / Section 2, view ID 90", "Lower left at sill", 960)]
    assert [row["path"] for row in report["reviewed"]] == [str(active)]
    assert [(Path(row["path"]).name, row["reason"]) for row in report["not_checked_rvt"]] == [
        ("960-missing.rvt", "source unavailable")]
    assert {path: path.read_bytes() for path in root.rglob("*") if path.is_file()} == original


def test_filename_and_stale_readback_do_not_resolve_drawing_required(job):
    root, active, readback = job
    active.write_bytes(b"updated synthetic control")
    report = search(root, readback)
    assert report["status"] == "drawing_required"
    assert report["required_detail"] == "Lower window junction"
    assert report["confirmed"] == report["reviewed"] == []
    assert {row["reason"] for row in report["not_checked_rvt"]} == {
        "source unavailable", "readback hash mismatch"}


def test_pdf_text_via_cli_reports_only_a_candidate(job, monkeypatch, capsys):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    from dt_ai.drawing import job_search

    root, active, _ = job
    pdf = active.with_suffix(".pdf")
    writer = PdfWriter()
    page = writer.add_blank_page(100, 100)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"):
                                                       DictionaryObject({NameObject("/F1"): font})})
    text = DecodedStreamObject()
    text.set_data(b"BT /F1 12 Tf 10 10 Td (960 mm) Tj ET")
    page.replace_contents(text)
    writer.write(pdf)
    writer.close()
    monkeypatch.setattr(job_search, "__file__", str(root / "src/dt_ai/drawing/job_search.py"))
    assert job_search.main(["control", "--subject", "W-control", "--detail", "sill", "--dimension-mm", "960"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["text_checked"][0]["pages"] == [{"page": 1, "text_layer": True, "dimension_token_candidate": True}]
    assert report["confirmed"] == [] and report["status"] == "drawing_required"


def test_registered_root_does_not_adopt_hardlink_or_sibling_file(job):
    root, active, readback = job
    sibling = root / "private.pdf"
    sibling.write_bytes(b"outside inventory")
    alias = active.with_name("hardlink.pdf")
    alias.hardlink_to(sibling)
    report = search(root, readback)
    assert str(sibling) not in report["inventory"]
    assert {row["reason"] for row in report["unavailable"] if row["path"] == str(alias)} == {
        "linked file is outside the search contract"}


def test_external_readback_cannot_expand_scope(job):
    root, active, readback = job
    outside = root / "private.rvt"
    outside.write_bytes(active.read_bytes())
    record = json.loads(readback.read_text())
    record["files"][0]["path"] = str(outside)
    dump(readback, record)
    with pytest.raises(ValueError, match="outside the scoped drawing inventory"):
        search(root, readback)


def test_same_opening_and_dimension_do_not_reuse_a_different_detail(job):
    root, _, readback = job
    record = json.loads(readback.read_text())
    record["detail"] = "Window head"
    dump(readback, record)
    with pytest.raises(ValueError, match="does not match request"):
        search(root, readback)


def test_k3_inventory_only_runs_from_a_fresh_process():
    repo = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-m", "dt_ai.drawing.job_search", "4bk-k3",
                           "--subject", "W-e1d68591", "--detail", "AR sill section", "--dimension-mm", "960",
                           "--inventory-only"], cwd=repo, capture_output=True, text=True, check=True)
    report = json.loads(done.stdout)
    assert report["status"] == "drawing_required"
    assert report["reviewed"] == report["text_checked"] == []
    assert len(report["inventory"]) == len(report["unavailable"]) == 11


# --- #2307: drawing_roots stay inside the current job -------------------------------------------------


@pytest.fixture
def scoped(tmp_path, monkeypatch):
    """Repo with jobs `control` and `other`; every external root is an EMPTY temporary directory."""
    from dt_ai.drawing import job_search

    repo, ext = tmp_path / "repo", tmp_path / "ext"
    dirs = {name: ext / name for name in ("assets", "control_inbox", "shared", "other_inbox")}
    for path in dirs.values():
        path.mkdir(parents=True)
    for job_id in ("control", "other"):
        (repo / "jobs" / job_id).mkdir(parents=True)
        dump(repo / "jobs" / job_id / "passport.json", {"project_id": job_id})
    dump(repo / "jobs" / "other" / "sources.json", {
        "manifest": "external-inputs/1", "registry": "job-sources/1", "job": "other",
        "asset_store": str(dirs["assets"]), "drawing_roots": [str(dirs["other_inbox"])],
        "files": [{"kind": "customer-source", "path": str(dirs["shared"] / "other" / "a.pdf"), "sha256": "0" * 64}],
    })
    walked = []
    real_walk = job_search.os.walk
    monkeypatch.setattr(job_search.os, "walk", lambda top, **kw: walked.append(Path(top)) or real_walk(top, **kw))

    def run(roots, *, asset_store=None, inventory_only=False):
        registry = {"manifest": "external-inputs/1", "registry": "job-sources/1", "job": "control",
                    "drawing_roots": [str(root) for root in roots], "files": []}
        if asset_store is not None:
            registry["asset_store"] = str(asset_store)
        dump(repo / "jobs" / "control" / "sources.json", registry)
        return job_search.search_job(repo, "control", subject="W-control", detail="Lower window junction",
                                     dimension_mm=960, inventory_only=inventory_only)

    return repo, dirs, walked, run


@pytest.mark.parametrize("inventory_only", [False, True])
@pytest.mark.parametrize("case", ["own_asset_store", "asset_store_parent", "foreign_asset_store",
                                  "foreign_source_parent", "foreign_drawing_root", "foreign_job_dir",
                                  "jobs_dir", "valid_then_refused"])
def test_2307_overbroad_root_is_refused_before_traversal(scoped, case, inventory_only):
    repo, dirs, walked, run = scoped
    own_store = dirs["assets"] if case == "own_asset_store" else None
    roots = {"own_asset_store": [dirs["assets"]], "asset_store_parent": [dirs["assets"].parent],
             "foreign_asset_store": [dirs["assets"]], "foreign_source_parent": [dirs["shared"]],
             "foreign_drawing_root": [dirs["other_inbox"]], "foreign_job_dir": [repo / "jobs" / "other"],
             "jobs_dir": [repo / "jobs"], "valid_then_refused": [dirs["control_inbox"], dirs["assets"]]}[case]
    with pytest.raises(ValueError, match="Drawing root is too broad"):
        run(roots, asset_store=own_store, inventory_only=inventory_only)
    assert walked == []


def test_2307_default_asset_store_is_refused_without_registry_note(scoped):
    _, _, walked, run = scoped
    with pytest.raises(ValueError, match="Drawing root is too broad"):
        run(["G:/Мой диск/AGR-assets"], inventory_only=True)
    assert walked == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows path aliases")
@pytest.mark.parametrize("alias", ["assets.", "assets ", "ASSETS"])
def test_2307_windows_alias_of_asset_store_is_refused(scoped, alias):
    _, dirs, walked, run = scoped
    with pytest.raises(ValueError, match="Drawing root is too broad"):
        run([str(dirs["assets"].parent) + "/" + alias])
    assert walked == []


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 8.3 short names")
def test_2307_short_name_alias_of_asset_store_is_refused_before_walk(scoped):
    import ctypes

    _, dirs, walked, run = scoped
    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(dirs["control_inbox"]), buffer, 1024)
    if buffer.value.lower() == str(dirs["control_inbox"]).lower():
        pytest.skip("8.3 names disabled on this volume")
    short_store = Path(buffer.value).parent / "assets"
    with pytest.raises(ValueError, match="includes the shared asset store"):
        run([short_store.parent], asset_store=dirs["assets"])
    assert walked == []


@pytest.mark.parametrize("inventory_only", [False, True])
def test_2307_empty_job_specific_root_is_accepted_not_refused(scoped, inventory_only):
    _, dirs, walked, run = scoped
    report = run([dirs["control_inbox"]], asset_store=dirs["assets"], inventory_only=inventory_only)
    assert report["status"] == "drawing_required" and report["inventory"] == []
    if inventory_only:
        assert walked == [] and [row["reason"] for row in report["unavailable_roots"]] == [
            "inventory only: source access not requested"]
    else:
        assert walked == [dirs["control_inbox"]] and report["unavailable_roots"] == []


def test_2307_job_specific_folder_inside_asset_store_is_accepted(scoped):
    _, dirs, walked, run = scoped
    own = dirs["assets"] / "control" / "source"
    own.mkdir(parents=True)
    (own / "plan.png").write_bytes(b"synthetic")
    report = run([own], asset_store=dirs["assets"])
    assert walked == [own] and report["inventory"] == [str(own / "plan.png")]


def test_2307_unreadable_foreign_registry_fails_closed(scoped):
    repo, dirs, walked, run = scoped
    (repo / "jobs" / "other" / "sources.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="Expected JSON object"):
        run([dirs["control_inbox"]])
    assert walked == []


def test_2307_cli_refused_root_exits_2(scoped, monkeypatch, capsys):
    from dt_ai.drawing import job_search

    repo, dirs, walked, _ = scoped
    dump(repo / "jobs" / "control" / "sources.json", {
        "manifest": "external-inputs/1", "registry": "job-sources/1", "job": "control",
        "drawing_roots": [str(dirs["assets"])], "files": []})
    monkeypatch.setattr(job_search, "__file__", str(repo / "src/dt_ai/drawing/job_search.py"))
    assert job_search.main(["control", "--subject", "W-control", "--detail", "sill", "--dimension-mm", "960"]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "Drawing root is too broad" in out.err and walked == []


@pytest.mark.parametrize("inventory_only", [False, True])
@pytest.mark.parametrize("depth", [1, 3])
@pytest.mark.parametrize("boundary", ["job folder", "drawing root", "source root"])
def test_2312_nested_foreign_root_is_refused_before_any_walk(scoped, monkeypatch, boundary, depth, inventory_only):
    from dt_ai.drawing import job_search

    repo, dirs, _, run = scoped
    protected = {"job folder": repo / "jobs" / "other", "drawing root": dirs["other_inbox"],
                 "source root": dirs["shared"] / "other"}[boundary]
    nested = protected.joinpath(*(f"level-{n}" for n in range(depth)))
    nested.mkdir(parents=True)

    def forbidden_walk(*args, **kwargs):
        pytest.fail("Drawing roots must all be checked before any walk")

    monkeypatch.setattr(job_search.os, "walk", forbidden_walk)
    with pytest.raises(ValueError, match=rf"Drawing root.*{boundary}.*other"):
        run([dirs["control_inbox"], nested, nested], inventory_only=inventory_only)


def test_2312_nested_foreign_root_cli_exits_2(scoped):
    from dt_ai.drawing import job_search

    repo, _, _, _ = scoped
    nested = repo / "jobs" / "other" / "inbox"
    nested.mkdir()
    dump(repo / "jobs" / "control" / "sources.json", {
        "manifest": "external-inputs/1", "registry": "job-sources/1", "job": "control",
        "drawing_roots": [str(nested)], "files": []})
    # The entry point derives its repository from __file__; bind it to the synthetic checkout.
    script = repo / "src" / "dt_ai" / "drawing" / "job_search.py"
    script.parent.mkdir(parents=True)
    script.write_bytes(Path(job_search.__file__).read_bytes())
    done = subprocess.run([sys.executable, str(script), "control", "--subject", "W-control",
                           "--detail", "sill", "--dimension-mm", "960", "--inventory-only"],
                          cwd=repo, capture_output=True, text=True, timeout=20)
    assert done.returncode == 2
    assert done.stdout == "" and "job folder of other" in done.stderr


def test_2312_own_roots_remain_allowed(scoped):
    repo, dirs, walked, run = scoped
    roots = [repo / "jobs" / "control", dirs["control_inbox"]]
    report = run(roots)
    assert walked == roots
    assert report["status"] == "drawing_required"
    assert report["inventory"] == report["unavailable_roots"] == []
