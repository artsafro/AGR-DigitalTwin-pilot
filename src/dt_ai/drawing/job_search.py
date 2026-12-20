"""New-case: scope deferred drawing searches to a job and bind visual readback to source bytes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path, PureWindowsPath

from pypdf import PdfReader
from pypdf.errors import PdfReadError

FORMATS = {".pdf", ".dwg", ".dxf", ".rvt", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
SOURCE_KINDS = {"customer-source", "working-copy"}
DEFAULT_ASSET_STORE = "G:/Мой диск/AGR-assets/"  # AGENTS.md: customer sources outside git


def _load(path):
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return data


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _no_links(path):
    if not isinstance(path, Path):
        raise ValueError("registered path belongs to another operating system")
    for parent in reversed(path.parents):
        if _is_link(parent.lstat()):
            raise ValueError("linked path is outside the search contract")
    info = path.lstat()
    if _is_link(info) or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1):
        raise ValueError("linked file is outside the search contract")
    return info


def _registered_path(base, value):
    # Keep foreign absolute paths as metadata. Never walk a same-named local path.
    windows = PureWindowsPath(value)
    if os.name != "nt" and windows.is_absolute():
        if (".." in windows.parts or windows.as_posix().startswith(("//?/", "//./"))
                or any(":" in part for part in windows.parts[1:])):
            raise ValueError(f"Unsafe registry path: {value}")
        return windows
    path = Path(value)
    if ".." in path.parts or (path.anchor and not path.is_absolute()) or path.as_posix().startswith(("//?/", "//./")):
        raise ValueError(f"Unsafe registry path: {value}")
    path = base / path
    if any(":" in part for part in path.parts[1:]):
        raise ValueError(f"Unsafe registry path: {value}")
    return path


def _norm(path):
    # String-only normalization (Windows: GetFullPathName drops trailing dots/spaces); no source access.
    if os.name != "nt" and PureWindowsPath(path).is_absolute():
        return PureWindowsPath(path)
    return Path(os.path.abspath(path))


def _protected(repo, job, registry):
    """Separate shared asset stores from boundaries owned by another job."""
    stores = [_norm(DEFAULT_ASSET_STORE)]
    foreign_roots = []
    registries = [(repo / "jobs" / job, registry, job)]
    for other in sorted((repo / "jobs").iterdir()):
        if other.name == job or not other.is_dir():
            continue
        foreign_roots.append((_norm(other), f"job folder of {other.name}"))
        if (other / "sources.json").exists():
            registries.append((other, _load(other / "sources.json"), other.name))
    for base, record, owner in registries:
        store = record.get("asset_store")
        if store is not None:
            stores.append(_norm(_registered_path(base, store)))
        if owner == job:
            continue
        for raw in record.get("drawing_roots", []):
            foreign_roots.append((_norm(_registered_path(base, raw)), f"a drawing root of job {owner}"))
        for row in record.get("files", []):
            foreign_roots.append((_norm(_registered_path(base, row["path"])).parent, f"a source root of job {owner}"))
    return stores, foreign_roots


def _check_root(root, repo, protected):
    if root == type(root)(root.anchor) or repo.is_relative_to(root):
        raise ValueError(f"Drawing root is too broad: {root}")
    stores, foreign_roots = protected
    # An explicitly registered per-job folder may be inside a shared asset store.
    if any(store.is_relative_to(root) for store in stores):
        raise ValueError(f"Drawing root is too broad: {root} includes the shared asset store")
    for path, label in foreign_roots:
        if path.is_relative_to(root):
            raise ValueError(f"Drawing root is too broad: {root} includes {label}")
        if root.is_relative_to(path):
            raise ValueError(f"Drawing root is outside the current job: {root} is inside {label}")


def _receipt(path, job, subject, detail):
    if path is None:
        return {}
    record = _load(path)
    key = (record.get("schema"), record.get("job"), record.get("subject"), record.get("detail"))
    if key != ("drawing-readback/1", job, subject, detail):
        raise ValueError("Readback schema, job, subject or detail does not match request")
    rows = {}
    for row in record["files"]:
        source = Path(row["path"])
        if source in rows or not source.is_absolute() or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            raise ValueError("Readback requires distinct absolute source paths and SHA-256")
        rows[source] = row
    return rows


def _review(path, row, sha, dimension_mm):
    if row["sha256"] != sha:
        raise ValueError("readback hash mismatch")
    methods = {".rvt": {"revit-intake"}, ".dwg": {"cad-readback"}, ".dxf": {"cad-readback"},
               ".pdf": {"pdf-visual"}}
    regions = row.get("regions")
    if row.get("method") not in methods.get(path.suffix.lower(), {"image-visual"}) or not regions:
        raise ValueError("readback has no inspected regions or has the wrong reader")
    reviewed, confirmed = [], []
    for region in regions:
        if not all(isinstance(region.get(key), str) and region[key].strip()
                   for key in ("locator", "region", "observation")):
            raise ValueError("readback requires a sheet/view, region and observed content")
        item = {key: region[key] for key in ("locator", "region", "observation")}
        value = region.get("dimension_mm")
        if value is not None:
            if type(value) not in {int, float} or not 0 < value < float("inf"):
                raise ValueError("readback dimension must be a positive numeric mm value")
            item["dimension_mm"] = value
            if value == dimension_mm:
                confirmed.append({**item, "link": path.as_uri(), "sha256": sha})
        reviewed.append(item)
    return {"path": str(path), "sha256": sha, "method": row["method"], "regions": reviewed}, confirmed


def _pdf_text(stream, dimension_mm):
    # Same text-layer reader as dt index-pdf, with no page/image output files.
    literal = str(int(dimension_mm)) if dimension_mm == int(dimension_mm) else str(dimension_mm)
    token = re.escape(literal).replace(r"\.", "[.,]")
    pattern = re.compile(rf"(?<![\d.,]){token}(?![\d]|[.,]\d)")
    pages = []
    for number, page in enumerate(PdfReader(stream).pages, 1):
        text = page.extract_text() or ""
        pages.append({"page": number, "text_layer": bool(text.strip()),
                      "dimension_token_candidate": bool(pattern.search(text))})
    return pages


def search_job(repo, job, *, subject, detail, dimension_mm, readback=None, inventory_only=False):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", job):
        raise ValueError("Expected one exact job ID")
    if not subject.strip() or not detail.strip() or not 0 < dimension_mm < float("inf"):
        raise ValueError("Expected subject, required detail and positive dimension in mm")
    repo = repo.absolute()
    base = repo / "jobs" / job
    for name in ("passport.json", "sources.json"):
        if not stat.S_ISREG(_no_links(base / name).st_mode):
            raise ValueError(f"Expected regular job metadata: {name}")
    passport = _load(base / "passport.json")
    registry = _load(base / "sources.json")
    if (passport.get("project_id", passport.get("job_id")) != job or registry.get("job") != job
            or registry.get("registry") != "job-sources/1" or registry.get("manifest") != "external-inputs/1"):
        raise ValueError("Passport and source registry must identify the requested job")

    candidates = {}
    for row in registry["files"]:
        path = _registered_path(base, row["path"])
        if path.suffix.lower() in FORMATS:
            candidates[path] = row
    unchecked_roots = []
    inventory = []
    # #2307: every root is checked against the asset store and other jobs before any root is opened.
    roots = [_registered_path(base, raw) for raw in registry.get("drawing_roots", [])]
    protected = _protected(repo, job, registry) if roots else []
    for root in roots:
        _check_root(_norm(root), _norm(repo), protected)
    readable = []
    for root in roots:
        if inventory_only:
            unchecked_roots.append({"path": str(root), "reason": "inventory only: source access not requested"})
            continue
        try:
            if not stat.S_ISDIR(_no_links(root).st_mode):
                raise ValueError("registered root is not a directory")
        except (OSError, ValueError) as exc:
            unchecked_roots.append({"path": str(root), "reason": str(exc)})
            continue
        _check_root(Path(os.path.realpath(root)), _norm(repo), protected)  # 8.3 / case aliases on disk
        readable.append(root)

    for root in readable:
        def onerror(exc):
            unchecked_roots.append({"path": str(exc.filename), "reason": str(exc)})

        for parent, dirs, files in os.walk(root, onerror=onerror, followlinks=False):
            for name in dirs[:]:
                child = Path(parent) / name
                try:
                    if _is_link(child.lstat()):
                        raise ValueError("linked directory not traversed")
                except (OSError, ValueError) as exc:
                    dirs.remove(name)
                    unchecked_roots.append({"path": str(child), "reason": str(exc)})
            for name in files:
                path = Path(parent) / name
                if path.suffix.lower() in FORMATS:
                    candidates.setdefault(path, None)

    receipts = _receipt(readback, job, subject, detail)
    if receipts.keys() - candidates.keys():
        raise ValueError("Readback refers to a file outside the scoped drawing inventory")
    report = {"job": job, "subject": subject, "required_detail": detail, "dimension_mm": dimension_mm,
              "status": "drawing_required", "reviewed": [], "text_checked": [], "confirmed": [],
              "unavailable": [], "not_checked_rvt": [], "needs_visual_review": [], "skipped": [],
              "unavailable_roots": unchecked_roots, "inventory": inventory,
              "synthetic": registry.get("synthetic") is True}
    for path, row in sorted(candidates.items(), key=lambda item: str(item[0])):
        ext = path.suffix.lower()
        inventory.append(str(path))
        if row is not None and row.get("kind") not in SOURCE_KINDS:
            report["skipped"].append({"path": str(path), "reason": "not a source or working copy"})
            continue
        try:
            if inventory_only:
                raise ValueError("inventory only: source access not requested")
            if not stat.S_ISREG(_no_links(path).st_mode):
                raise ValueError("not a regular source file")
            if ext == ".rvt" and path not in receipts:
                raise ValueError("no content readback from the Revit intake route")
            if path in receipts or ext == ".pdf":
                with path.open("rb") as source:
                    sha = hashlib.file_digest(source, "sha256").hexdigest()
                    if row is not None and row.get("sha256") != sha:
                        raise ValueError("registry hash mismatch")
                    if path in receipts:
                        review, hits = _review(path, receipts[path], sha, dimension_mm)
                        report["reviewed"].append(review)
                        report["confirmed"].extend(hits)
                        continue
                    source.seek(0)
                    pages = _pdf_text(source, dimension_mm)
                    source.seek(0)
                    if hashlib.file_digest(source, "sha256").hexdigest() != sha:
                        raise ValueError("source changed during PDF readback")
                report["text_checked"].append({"path": str(path), "sha256": sha, "method": "pypdf-text-only",
                                               "pages": pages})
            report["needs_visual_review"].append({"path": str(path), "reason": "no verified visual region"})
        except (OSError, PdfReadError, ValueError, TypeError, AttributeError, KeyError) as exc:
            item = {"path": str(path), "reason": "source unavailable" if isinstance(exc, OSError) else str(exc)}
            if ext == ".rvt":
                report["not_checked_rvt"].append(item)
            if not (ext == ".rvt" and str(exc) == "no content readback from the Revit intake route"):
                report["unavailable"].append(item)
    if report["confirmed"]:
        report["status"] = "drawing_found"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", help="Exact job ID under the checkout's jobs/ directory")
    parser.add_argument("--subject", required=True, help="Opening or other part ID")
    parser.add_argument("--detail", required=True, help="Exact drawing detail required")
    parser.add_argument("--dimension-mm", type=float, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--readback", type=Path, help="Trusted, separate drawing-readback/1 observation record")
    mode.add_argument("--inventory-only", action="store_true", help="Do not access any source paths")
    args = parser.parse_args(argv)
    try:
        report = search_job(Path(__file__).resolve().parents[3], args.job, subject=args.subject,
                            detail=args.detail, dimension_mm=args.dimension_mm, readback=args.readback,
                            inventory_only=args.inventory_only)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
