"""Pattern: new-case. Advisory K1 preflight (#2336). Read local stage references without opening any model.

The caller owns the trusted jobs root. No query string becomes a file path. Never
copy free text, answers, source paths, geometry or commands from another project.
"""
from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re
import stat

from dt_ai.core.io import digest, read_json


# The installed CLI is launched outside the checkout too. Use the K1 owner from
# this checkout without importing an unrelated adapters package from the caller.
_spec = spec_from_file_location("_agr_passport_core", Path(__file__).resolve().parents[3]
                                / "adapters/max/agr_tools/passport_core.py")
passport_core = module_from_spec(_spec)
_spec.loader.exec_module(passport_core)


def _read(job, name, *, optional=False):
    path = job / name
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        if optional:
            return None
        raise
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1
            or path.resolve() != path or metadata.st_size > 1024 * 1024):
        raise ValueError("unsafe reference")
    with path.open("rb") as stream:
        data = stream.read(metadata.st_size + 1)
    if len(data) != metadata.st_size:
        raise ValueError("reference changed while reading")
    return data


def _metadata(job, *, required=False):
    raw = _read(job, "passport.json", optional=not required)
    passport = {} if raw is None else passport_core.loads(raw)
    if raw is not None and passport["project_id"] != job.name:
        raise ValueError("passport belongs to another job")
    skeleton = _read(job, "skeleton.json", optional=True)
    profile = scenario = None
    if skeleton is not None:
        doc = read_json(skeleton)
        if not isinstance(doc, dict) or not isinstance(doc.get("config", {}), dict):
            raise ValueError("invalid skeleton")
        profile = doc.get("config", {}).get("profile")
        scenario = doc.get("scenario")
    source = passport.get("source", {}).get("class", "").casefold()
    return passport, _profile(profile, scenario), source if source != "unclassified" else "", scenario


def _profile(value, scenario):
    if scenario is not None and (not isinstance(scenario, str) or not re.fullmatch(r"[a-z0-9-]+", scenario)):
        raise ValueError("invalid scenario")
    if value is not None and not isinstance(value, str):
        raise ValueError("invalid profile")
    profile = (value or "").strip().casefold()
    if scenario in ("oks-vpm", "ground-vpm", "oks-npm", "ground-npm"):
        product = scenario.rsplit("-", 1)[1]
        if profile and profile != product:
            raise ValueError("inconsistent profile")
        return product
    return profile


def _phrase(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def _evidence(job, state, terms):
    sha = digest(state)
    hits, stage_rows, tag_rows = set(), [], []
    for number, line in enumerate(state.decode("utf-8-sig").splitlines(), 1):
        words = f" {_phrase(line)} "
        matches = [t for t in terms if f" {t} " in words]
        if not matches:
            continue
        hits.update(matches)
        # Project only query phrases and identifiers. Never include operator prose or tool arguments.
        rows = stage_rows if terms[0] in matches else tag_rows
        if len(rows) < 3:
            rows.append(dict(path=f"jobs/{job.name}/STATE.md", line=number, sha256=sha,
                             excerpt=", ".join(matches),
                             decisions=re.findall(r"\bD[0-9]{1,6}\b", line)[:3],
                             tools=re.findall(r"\bagr [a-z][a-z0-9-]{0,40}\b", line)[:3]))
    return hits, (stage_rows + tag_rows)[:3]


def _candidate(peer, prefix, profile, source, terms, scenario):
    state = _read(peer, "STATE.md", optional=True)
    if not state:
        return None
    hits, evidence = _evidence(peer, state, terms)
    if not hits:
        return None
    _, other_profile, other_source, other_scenario = _metadata(peer)
    if scenario and other_scenario and scenario != other_scenario:
        return None
    if profile and other_profile and profile != other_profile:
        return None
    points = {}
    if peer.name.casefold().partition("-")[0] == prefix:
        points["prefix"] = 8
    if profile and profile == other_profile:
        points["profile"] = 4
    if source and source == other_source:
        points["source_class"] = 2
    if not points:
        return None
    if terms[0] in hits:
        # Prefer an explicit stage to a tag-only lead, even on the same tower (8 + 4 + 2 + 8).
        points["stage"] = 23
    if hits - {terms[0]}:
        points["tags"] = len(hits) - int(terms[0] in hits)
    return dict(job=f"jobs/{peer.name}", score=sum(points.values()), reasons=points, evidence=evidence)


def related_jobs(job: Path, stage: str, *, profile: str | None = None,
                 scenario: str | None = None, tags: tuple[str, ...] = (), limit: int = 5) -> dict:
    """Find review candidates in sibling STATE files. No decision is inferred or persisted."""
    result = dict(advisory=True, status="unavailable", etalons=[], matches=[], warnings=[])
    if (type(limit) is not int or not 1 <= limit <= 10 or not isinstance(tags, (list, tuple))
            or len(tags) > 8
            or not all(isinstance(x, str) and len(x) <= 80 and _phrase(x) for x in (stage, *tags))):
        result["warnings"].append("Invalid stage, tags or result limit")
        return result
    terms = list(dict.fromkeys(map(_phrase, (stage, *tags))))
    job = Path(job).absolute()
    try:
        if (job.parent.name != "jobs" or job.resolve() != job
                or not passport_core.PROJECT_ID_RE.fullmatch(job.name)):
            raise ValueError("expected a local job")
        passport, current, source, cell = _metadata(job, required=True)
        if scenario is not None and cell and cell != scenario:
            raise ValueError("scenario conflict")
        if scenario is None:
            scenario = cell
        profile = _profile(profile, scenario) or current
        if current and profile != current:
            raise ValueError("profile conflict")
        for i, row in enumerate(passport.get("etalons", [])):
            if _phrase(row["stage"]) == terms[0]:
                result["etalons"].append(dict(ref=f"passport.json#/etalons/{i}", date=row["date"]))
        if result["etalons"]:
            result["status"] = "etalon"
            return result
        peers = sorted(job.parent.iterdir())
    except (OSError, ValueError, RuntimeError):
        result["warnings"].append("Cannot verify local project metadata")
        return result

    prefix = job.name.casefold().partition("-")[0]
    skipped = 0
    for peer in peers:
        if peer.name.casefold() == job.name.casefold() or not passport_core.PROJECT_ID_RE.fullmatch(peer.name):
            continue
        try:
            if peer.is_symlink() or peer.resolve() != peer or not peer.is_dir():
                continue
            candidate = _candidate(peer, prefix, profile, source, terms, scenario)
            if candidate:
                result["matches"].append(candidate)
        except (OSError, ValueError, RuntimeError):
            skipped += 1
    if skipped:
        result["warnings"].append(f"Skipped {skipped} unreadable or invalid references")
    result["matches"].sort(key=lambda row: (-row["score"], row["job"]))
    del result["matches"][limit:]
    result["status"] = "suggestions" if result["matches"] else "none"
    return result
