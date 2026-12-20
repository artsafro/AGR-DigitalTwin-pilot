"""NPM/VPM delivery validator: findings per stage V001-V017 (standards/DELIVERY_VALIDATOR.yaml).

    py -3 tools/qa/validate_package.py <package.zip | model.fbx | model.geojson> [--profile npm|vpm] [--json] [--scene]
        [--master work.fbx]

Without --profile the profile comes from the name grammar ({code4}_{Address} NPM, SM_{Address} VPM); only a name
that matches neither falls back to the content (lab L04, #908).
Exit code: 0 passed (every blocking machine stage ran and passed), 1 any fail,
2 only review / not_run remain. Stages that need the FBX scene (units, triangles,
UV islands, UCX, coordinates) are not_run unless --scene runs the Blender readback
(tools/blender/fbx_readback.py) on every FBX.
Manual stages (V015-V017) always need a signed review.
--master reads the quad work FBX back (DER-03, [D021], [D198]): V003 "master quads" / "master quad size";
with --scene and no --master that part of V003 stays not_run. An explicit `--master role=PATH` that neither the build
manifest compared nor the quad check read is a V001 not_run `master_role_unused` naming the role and why (#1810).
`--scene --master ground=WORK.fbx` (#1919, [D366]): V003 "ground work quads" with the D312 face rule only, apart from
the OKS "master quads" and the delivered-FBX checks; an unread Ground is a V003 not_run `ground_work_unread`.
Build manifest (#1423): a ZIP is checked against `<stem>.build.json` beside it (or --build-manifest FILE) in V001
"build manifest": different master revisions, a master changed since the build (--master hash), zipped bytes or
check-report hashes that differ, or a required check not run / not finished / not passed -> fail; no manifest ->
not_run (never pass); no --master -> not_run manifest_master_unchecked (stale check did not run; an NPM ZIP: fail manifest_master_missing, #1637); a package with OKS and Ground members takes `--master oks=PATH --master ground=PATH` ([D328]). Format and writer: adapters/max/agr_tools/build_manifest.py, `agr build-manifest`.

    py -3 tools/qa/validate_package.py --recheck old_report.json --output new_report.json [--recheck-target copy.zip] [--standards DIR] [--json]

Recheck (issue #511): is a stored report's verdict still true now? current (target sha256 and
standards digest unchanged; exit = the stored exit code), stale_standards (exit 3),
evidence_missing (target gone or changed; exit 4). The result is written to a NEW file
(never over an existing file, the old report or the target); bad input exits 2 and writes nothing.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import io
import json
import math
import os
import re
import sys
from pathlib import Path, PurePosixPath

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapters.max.agr_tools import build_manifest  # noqa: E402  (#1423 delivery set consistency)
from adapters.max.agr_tools.package_core import ADDRESS, NPM_FBX  # noqa: E402  (#1919 shared package grammar)
from adapters.max.agr_tools.package_core import npm_site_layout_path  # noqa: E402

from twinqa.bundle import BundleError, read_bundle, size_status  # noqa: E402
from twinqa.fbx_header import check_fbx_header  # noqa: E402
from twinqa.geojson import geojson_findings  # noqa: E402
from twinqa.master import ground_work_findings, master_findings  # noqa: E402
from twinqa.io import digest, json_bytes  # noqa: E402
from twinqa.png import npm_texture_findings, vpm_texture_findings  # noqa: E402
from twinqa.profiles import (DEFAULT_STANDARDS, expected_stages, load_profiles, read_snapshot,  # noqa: E402
                             snapshot_digest, snapshot_validator)
from twinqa.report import Finding, Stage, ValidationReport, code_commit, recheck, recheck_summary  # noqa: E402
from twinqa.scene import check_ground_area, check_ground_materials, readback, scene_findings  # noqa: E402
from twinqa.maf_checks import dimensions_not_run as maf_dimensions_not_run  # noqa: E402
from twinqa.npm_uv import NAME as NPM_UV_NAME, load_layout, npm_uv_findings  # noqa: E402
from twinqa.site_npm_uv import sidecar_name, site_padding  # noqa: E402
from twinqa.site_npm_uv import EXPECTED as SITE_UV_EXPECTED, NAME as SITE_UV_NAME  # noqa: E402
from twinqa.uv import sequential_tiles  # noqa: E402


def load_z_meta(path: Path):
    """--export-meta through the shared ExportMeta owner (adapters/max/agr_tools/export_meta.py, #1342)."""
    import importlib.util
    owner = Path(__file__).resolve().parents[2] / "adapters" / "max" / "agr_tools" / "export_meta.py"
    spec = importlib.util.spec_from_file_location("agr_export_meta_owner", owner)
    if spec is None or spec.loader is None:
        raise ValueError(f"export_meta owner missing: {owner}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    payload = module.load_z_meta(path)
    if not isinstance(payload, dict):
        raise ValueError(f"export_meta {path}: expected a JSON object at top level")
    return payload


# Profile hints only (lab L04, #908): which profile an archive name points at, kept as loose as before so a
# misspelt name still gets its profile's findings. The name itself is judged in V012 against the shared
# grammar `package_core.ADDRESS` (#1919), never against these hints.
_NPM_HINT = re.compile(r"^[0-9]{4}_[A-Za-z0-9_]+$")
_VPM_HINT = re.compile(r"^SM_[A-Za-z0-9_]+$")
NPM_ARCHIVE = re.compile(r"^(?P<code>[0-9]{4})_(?P<address>" + ADDRESS + r")$")
VPM_ARCHIVE = re.compile(r"^SM_(?P<address>" + ADDRESS + r")$")
SCENE_NOTE = "needs the FBX scene: run tools/blender readback"


def profile_from_name(name: str) -> str | None:
    """Profile from the archive/FBX name grammar (lab L04, #908): NPM `{code4}_{Address}[...]`, VPM `SM_{Address}[...]`.
    None when the name matches neither; only then is the profile guessed from the content. Loose on purpose
    (#1919): `0000_A__B` still selects NPM so its V012 reports the malformed address."""
    stem = Path(name).stem
    if _NPM_HINT.match(stem):
        return "npm"
    if _VPM_HINT.match(stem):
        return "vpm"
    return None


def _no_texture_findings(found: dict, role: str, name: str, rb: dict):
    """NPM textures are embedded in the FBX (reg p.9 §5.1). A readback with no image at all is not an
    'all embedded' pass (lab L04: vacuous V006 pass): OKS FBX fail, Ground FBX review (GroundGlass is untextured)."""
    if rb.get("images"):
        return
    status = "review" if role == "ground" else "fail"
    v6 = [f for f in found.get("V006", []) if f.name != "embedded textures"]
    v6.append(finding(status, "embedded textures", f"{name}: no texture in the FBX",
                      "PNG atlases embedded in FBX", [9], name))
    found["V006"] = v6


# ---- ZIP corpus codes (#979 qa.package rework; T06/agr_zipper_2506: the Zipper crashed or let these pass) ------
ZIP_CODES = ("zip_unreadable", "zip_encrypted", "zip_nul_name", "zip_unsupported_method", "zip_traversal",
             "zip_absolute", "zip_backslash", "zip_duplicate", "zip_bad_member", "zip_bad_utf8", "zip_too_large",
             "zip_nested")
ZIP_METHODS = (0, 8, 12, 14)  # stored, deflate, bzip2, lzma: the methods zipfile reads
CHECKER = "AGR_Checker.zip sha256 0c1e5f7454bf9aa5183e5e9d1893f6b801b3f0123638278cbb97651748693e4d (rule idea only)"


def zip_precheck(target) -> tuple[str, str] | None:
    """(code, observed) for an archive the bundle reader must not open, else None.

    target: a path or a seekable binary file; validate() passes the bytes it hashed (#2208).

    zipfile cuts a member name at NUL (`SM_X.fbx\\x00../escape` reads as `SM_X.fbx`), raises RuntimeError on an
    encrypted member and NotImplementedError on an unsupported method: all are named here, before any member is read
    (the Zipper crashed or passed, T06; the PR #675 witnesses recorded the escapes). The raw tail after a NUL is never
    echoed."""
    import zipfile
    try:
        with zipfile.ZipFile(target) as z:
            infos = z.infolist()
    except UnicodeDecodeError:
        return None  # the bundle reader names the member (bad UTF-8)
    except (zipfile.BadZipFile, OSError, EOFError, ValueError) as exc:
        return "zip_unreadable", f"not a readable ZIP (broken or truncated): {exc}"
    for info in infos:
        if "\x00" in info.orig_filename:
            return "zip_nul_name", f"member name with NUL (read as {info.filename!r})"
    enc = [i.filename for i in infos if i.flag_bits & 0x1]
    if enc:
        return "zip_encrypted", f"encrypted member(s): {', '.join(enc[:5])}"
    odd = [f"{i.filename} (method {i.compress_type})" for i in infos if i.compress_type not in ZIP_METHODS]
    if odd:
        return "zip_unsupported_method", f"unsupported compression: {', '.join(odd[:5])}"
    return None


def bundle_code(exc) -> str:
    text = str(exc)
    if isinstance(exc.__cause__, UnicodeDecodeError):
        return "zip_bad_utf8"
    if text.startswith("Unsafe ZIP path"):
        name = text.split(": ", 1)[-1]
        p = PurePosixPath(name)
        if ".." in p.parts:
            return "zip_traversal"
        if p.is_absolute() or ":" in name:
            return "zip_absolute"
        return "zip_backslash"
    if text.startswith("Duplicate"):
        return "zip_duplicate"
    if text.startswith("Uncompressed"):
        return "zip_too_large"
    if text.startswith("Broken ZIP member"):
        return "zip_bad_member"
    return "zip_unreadable"


# ---- Light FBX (rule idea of AGR Checker: one Root, lights parented, <a>_[Spot|Omni]_NNN) -------------------------
LIGHT_MAX = 250
LIGHT_NUMBER_MAX = 50
LIGHT_TYPES = {0: "Omni", 1: "Directional", 2: "Spot", 3: "Area", 4: "Volume"}


def _fbx_props(data: bytes, node: dict) -> list:
    from twinqa.fbx_header import _parse_props
    return [v for _code, v in _parse_props(data, node["props_at"], node["props_end"], node["num_props"])]


def _fbx_children(data: bytes, node: dict, version: int) -> list[dict]:
    from twinqa.fbx_header import _iter_nodes
    return list(_iter_nodes(data, node["props_end"], node["end_offset"], version))


def _p70(data: bytes, node: dict, version: int) -> dict:
    out = {}
    for child in _fbx_children(data, node, version):
        if child["name"] != "Properties70":
            continue
        for p in _fbx_children(data, child, version):
            if p["name"] == "P":
                vals = _fbx_props(data, p)
                if vals and isinstance(vals[0], str):
                    out[vals[0]] = vals[4:]
    return out


def light_scene(data: bytes) -> dict:
    """Models of a binary FBX: {id: {name, kind, parent, light, t, r, s}} (stdlib walk; ValueError if unreadable)."""
    from twinqa.fbx_header import _FbxError, _iter_nodes, fbx_header
    kind, version = fbx_header(data)
    if kind != "binary":
        raise ValueError("not a binary FBX")
    try:
        top = {n["name"]: n for n in _iter_nodes(data, 27, len(data), version)}
        models, attrs, links = {}, {}, []
        for node in _fbx_children(data, top["Objects"], version) if "Objects" in top else []:
            vals = _fbx_props(data, node)
            if node["name"] == "Model":
                if len(vals) < 3 or type(vals[0]) is not int or vals[0] == 0 or vals[0] in models or vals[0] in attrs:
                    raise ValueError(f"invalid or duplicate Model record: {vals[:3]}")
                p = _p70(data, node, version)
                models[vals[0]] = {"name": str(vals[1]).split("\x00", 1)[0], "kind": vals[2], "parent": 0,
                                   "light": None, "t": tuple(p.get("Lcl Translation", (0.0, 0.0, 0.0))),
                                   "r": tuple(p.get("Lcl Rotation", (0.0, 0.0, 0.0))),
                                   "s": tuple(p.get("Lcl Scaling", (1.0, 1.0, 1.0)))}
            elif node["name"] == "NodeAttribute" and len(vals) >= 3 and vals[2] == "Light":
                if type(vals[0]) is not int or vals[0] == 0 or vals[0] in models or vals[0] in attrs:
                    raise ValueError(f"invalid or duplicate Light attribute: {vals[:3]}")
                lt = _p70(data, node, version).get("LightType", [0])
                attrs[vals[0]] = LIGHT_TYPES.get(lt[0], "Other") if len(lt) == 1 and type(lt[0]) is int else "Other"
        for node in _fbx_children(data, top["Connections"], version) if "Connections" in top else []:
            vals = _fbx_props(data, node)
            if len(vals) >= 3 and vals[0] == "OO":
                links.append((vals[1], vals[2]))
    except (_FbxError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError(f"unreadable FBX scene: {exc}") from exc
    linked_models, linked_attrs = set(), set()
    for child, parent in links:
        if child in attrs:
            if child in linked_attrs or parent not in models or models[parent]["light"] is not None:
                raise ValueError(f"ambiguous or unbound Light attribute link {child} -> {parent}")
            linked_attrs.add(child)
            models[parent]["light"] = attrs[child]
        elif child in models:
            if child in linked_models or (parent != 0 and parent not in models):
                raise ValueError(f"ambiguous or unbound Model link {child} -> {parent}")
            linked_models.add(child)
            models[child]["parent"] = parent
    if linked_attrs != attrs.keys():
        raise ValueError(f"unbound Light attributes: {sorted(attrs.keys() - linked_attrs)}")
    return models


def light_findings(name: str, data: bytes, cipher: str, pages) -> list:
    """Validate VPM light nodes against the address, without the file stem's SM_ prefix."""
    try:
        models = light_scene(data)
    except ValueError as exc:
        return [finding("fail", "light FBX scene", f"{name}: {exc}", "binary FBX with a Root and lights", pages,
                        CHECKER, data={"code": "light_unreadable"})]
    out = []
    lights = [m for m in models.values() if m["light"] is not None]
    roots = [(k, m) for k, m in models.items() if m["light"] is None and m["parent"] == 0]
    prefix = cipher.removeprefix("SM_")
    want_root = f"{prefix}_Root"

    def vector(v):
        return len(v) == 3 and all(type(x) in (float, int) and math.isfinite(x) for x in v)

    def bad(code, observed, expected):
        out.append(finding("fail", "light FBX", f"{name}: {observed}", expected, pages, CHECKER, data={"code": code}))
    if len(roots) != 1:
        bad("light_root", f"{len(roots)} root objects {[m['name'] for _k, m in roots][:5]}", f"exactly one {want_root}")
    else:
        rid, root = roots[0]
        if root["name"] != want_root or root["kind"] != "Null":
            bad("light_root", f"root {root['name']!r}", want_root)
        reset = (all(vector(root[k]) for k in ("t", "r", "s"))
                 and all(abs(float(v)) < 1e-6 for v in root["t"] + root["r"])
                 and all(abs(float(v) - 1.0) < 1e-6 for v in root["s"]))
        if not reset:
            bad("light_root_transform", f"root t={root['t']} r={root['r']} s={root['s']}", "reset transforms")
        orphans = sorted(m["name"] for m in lights if m["parent"] != rid)
        if orphans:
            bad("light_parent", f"not under the root: {orphans[:5]}", f"every light parented to {want_root}")
        for key, model in models.items():
            if key != rid and (model["kind"] != "Light" or model["light"] is None):
                bad("light_type", f"unexpected model {model['name']!r}", "one Null root and only Spot/Omni children")
    if not 1 <= len(lights) <= LIGHT_MAX:
        bad("light_count", f"{len(lights)} lights", f"1..{LIGHT_MAX}")
    pat = re.compile(rf"{re.escape(prefix)}_(Spot|Omni)_([0-9]{{3}})")
    seen = set()
    for m in sorted(lights, key=lambda x: x["name"]):
        if not all(vector(m[k]) for k in ("t", "r", "s")):
            bad("light_transform", m["name"], "finite XYZ translation, rotation and scale")
        hit = pat.fullmatch(m["name"])
        if not hit:
            bad("light_name", f"{m['name']!r}", f"{prefix}_[Spot|Omni]_NNN")
            continue
        if m["name"] in seen:
            bad("light_name", f"duplicate {m['name']!r}", "unique light names")
        seen.add(m["name"])
        if not 1 <= int(hit.group(2)) <= LIGHT_NUMBER_MAX:
            bad("light_number", f"{m['name']}", f"number 001..{LIGHT_NUMBER_MAX:03d}")
        actual = "Spot" if m["light"] == "Spot" else "Omni" if m["light"] == "Omni" else m["light"]
        if hit.group(1) != actual:
            bad("light_type", f"{m['name']} is a {m['light']} light", f"name type {hit.group(1)} = light type")
    if not out:
        out.append(finding("pass", "light FBX", f"{name}: root {want_root}, {len(lights)} light(s)",
                           "one Root, lights parented, <a>_[Spot|Omni]_NNN", pages, CHECKER))
    return out


def finding(status, name, observed, expected, pages, evidence="", conflicts=(), data=None):
    return Finding(name, status, observed, expected, list(pages), evidence, list(conflicts),
                   data={} if data is None else data)


def build_stages(profiles, kind: str) -> dict[str, Stage]:
    stages = {}
    for spec in profiles.validator["stages"]:
        if spec["scope"] not in ("both", kind.upper()):
            continue
        pages = spec.get("source_pdf_pages", [])
        if isinstance(pages, dict):
            pages = pages.get(kind.upper(), [])
        stages[spec["id"]] = Stage(spec["id"], spec["check"], spec["gate"], list(pages))
    return stages


def check_fbx_headers(stage: Stage, fbx: dict[str, bytes]):
    for name, data in sorted(fbx.items()):
        ok, observed = check_fbx_header(data)
        stage.findings.append(finding("pass" if ok else "fail", "FBX header", f"{name}: {observed}",
                                      "binary FBX 7400 (7.4/2014)", stage.source_pdf_pages, name))
    stage.findings.append(finding("not_run", "units and scale", "1 unit = 1 m not read from the scene",
                                  "1 unit = 1 m, scale 1:1", stage.source_pdf_pages, SCENE_NOTE))


def validate_vpm_zip(stem: str, files: dict[str, bytes], profile: dict, st: dict[str, Stage], *,
                     ground_diffuse: dict | None = None, strategy="serial", prefetch=None, decode_diffuse=False) -> dict | None:
    """Return V009 Diffuse sides; optionally collect V005 Ground facts from the same archive parse."""
    ground = stem.endswith("_Ground")
    address = stem[3:-len("_Ground")] if ground else stem[3:]
    fbx = {n: d for n, d in files.items() if n.lower().endswith(".fbx")}
    pngs = {n: d for n, d in files.items() if n.lower().endswith(".png")}
    geo = {n: d for n, d in files.items() if n.lower().endswith(".geojson")}
    other = sorted(set(files) - set(fbx) - set(pngs) - set(geo))

    v1, pages = st["V001"], st["V001"].source_pdf_pages
    nested = [n for n in files if len(PurePosixPath(n).parts) > 1]
    if nested:
        v1.findings.append(finding("fail", "flat archive", f"{len(nested)} file(s) in folders, e.g. {nested[0]}",
                                   "files in the ZIP root", pages, data={"code": "zip_nested"}))
    if other:
        v1.findings.append(finding("fail", "foreign files", ", ".join(other[:5]), "FBX, optional Light FBX, GeoJSON, PNG only", pages))
    main, light = f"{stem}.fbx", f"{stem}_Light.fbx"
    if main not in fbx:
        v1.findings.append(finding("fail", "main FBX", f"{sorted(fbx)}", main, pages))
    extra_fbx = sorted(set(fbx) - {main, light})
    if extra_fbx:
        v1.findings.append(finding("fail", "FBX set", f"unexpected {extra_fbx}", f"{main} and optional {light}", pages))
    if f"{stem}.geojson" not in geo or len(geo) != 1:
        v1.findings.append(finding("fail", "GeoJSON", f"{sorted(geo) or 'none'}", f"exactly {stem}.geojson", pages))
    lo, hi = profile["archive"]["png_count_range"]
    if not lo <= len(pngs) <= hi:
        v1.findings.append(finding("fail", "PNG count", str(len(pngs)), f"{lo}..{hi}", pages))

    # A negative inventory decision is final. A clean inventory never implies acceptance.
    if strategy == "first-failure" and v1.status == "fail":
        return None

    v12, npages = st["V012"], st["V012"].source_pdf_pages
    if not VPM_ARCHIVE.match(stem) or len(stem) > profile["naming"]["max_characters"]:
        v12.findings.append(finding("fail", "archive name", stem,
                                    "SM_{Address}[_Ground]; Address = A-Z a-z 0-9 words joined by single _ "
                                    "(package_core.ADDRESS)", npages))
    elif ground:
        v12.findings.append(finding("pass", "archive name", stem, "SM_{Address}_Ground", npages))
    else:
        # Free-standing buildings need an _001.. index (reg p.26 §3.7), not encoded: conflict #20
        v12.findings.append(finding("review", "archive name", stem, "SM_{Address}; _001.. index for free-standing buildings",
                                    npages, conflicts=[20]))

    if main in fbx:
        check_fbx_headers(st["V002"], {k: v for k, v in fbx.items() if k in (main, light)})
    if light in fbx:
        v12.findings.extend(light_findings(light, fbx[light], stem, npages))
    if strategy == "first-failure" and any(st[k].status == "fail" for k in ("V002", "V012")):
        return None
    if prefetch and main in fbx and st["V002"].status != "fail":
        prefetch(main, fbx[main])
    prefix = f"T_{address}_Ground" if ground else f"T_{address}"
    ambiguous = set() if ground and ground_diffuse is not None else None
    findings, sets = vpm_texture_findings(pngs, profile, prefix, ambiguous_diffuse=ambiguous,
                                          memoize=strategy != "serial", decode_diffuse=decode_diffuse)
    if ambiguous is not None and ground_diffuse is not None:
        ground_diffuse.update({key: maps["Diffuse"] for key, maps in sets.items() if "Diffuse" in maps})
        ground_diffuse.update(dict.fromkeys(ambiguous))
    st["V007"].findings.extend(findings)

    v8 = st["V008"]
    for slot in sorted({s for s, _ in sets}):
        tiles = sorted(u for s, u in sets if s == slot)
        ok = sequential_tiles(tiles)
        v8.findings.append(finding("pass" if ok else "fail", "UDIM sequence", f"slot {slot}: {tiles}",
                                   "1001..1100 sequential without gaps", v8.source_pdf_pages))
    v8.findings.append(finding("not_run", "UV channel and islands", "single UV channel, mirroring, glass in 1001",
                               "one UV channel, no mirrored islands, glass only in 1001", v8.source_pdf_pages, SCENE_NOTE))

    if f"{stem}.geojson" in geo:
        st["V011"].findings.extend(geojson_findings(
            geo[f"{stem}.geojson"], profile, ground, source_name=f"{stem}.geojson"))
    st["V009"].findings.append(finding("not_run", "texel density", "UV and polygon lengths not read from the scene",
                                       "512..1706 px/m Diffuse [D160]", st["V009"].source_pdf_pages, SCENE_NOTE))
    return {key: maps["Diffuse"].width for key, maps in sets.items() if "Diffuse" in maps}


def validate_npm_zip(stem: str, files: dict[str, bytes], profile: dict, st: dict[str, Stage],
                     require_ucx_geojson: bool = False):
    v1, pages = st["V001"], st["V001"].source_pdf_pages
    nested = [n for n in files if len(PurePosixPath(n).parts) > 1]
    if nested:
        v1.findings.append(finding("fail", "flat archive", f"{len(nested)} file(s) in folders, e.g. {nested[0]}",
                                   "files in the ZIP root", pages, data={"code": "zip_nested"}))
    fbx = {n: d for n, d in files.items() if n.lower().endswith(".fbx")}
    # [D438]: Appendix 1 is FBX-only; a customer addendum is a separate, opt-in contract.
    member = f"{stem}.geojson"
    if require_ucx_geojson:
        present = bool(files.get(member))
        v1.findings.append(finding("pass" if present else "fail", "customer GeoJSON presence",
                                   member if present else "missing or empty", f"nonempty {member}", [], member))
    other = sorted(set(files) - set(fbx) - ({member} if require_ucx_geojson else set()))
    if other:
        # NPM textures are embedded in the FBX (reg p.9 §5.1); anything else is foreign
        allowed = "FBX and customer GeoJSON" if require_ucx_geojson else "FBX only (textures embedded)"
        v1.findings.append(finding("fail", "foreign files", ", ".join(other[:5]), allowed, pages))
    count = profile["archive"]["fbx_total"]
    if not count["min"] <= len(fbx) <= count["max"]:
        v1.findings.append(finding("fail", "FBX count", str(len(fbx)), f"{count['min']}..{count['max']} (1 Ground + 1..20 OKS)", pages))
    m = NPM_ARCHIVE.match(stem)
    v12 = st["V012"]
    if not m:
        v12.findings.append(finding("fail", "archive name", stem, "{territory_code_4}_{Address}; Address = A-Z a-z 0-9 "
                                    "words joined by single _ (package_core.ADDRESS)", v12.source_pdf_pages))
        # The malformed archive stem cannot bind members, but their own names
        # and Ground cardinality are still checkable.
        grounds = sorted(n for n in fbx if "/" not in n and n.endswith("_Ground.fbx"))
        ground_ok = len(grounds) == 1 and NPM_FBX.fullmatch(grounds[0]) is not None
        v1.findings.append(finding("pass" if ground_ok else "fail", "Ground FBX", str(grounds),
                                   "exactly one root {code}_{Address}_Ground.fbx", pages))
        bad, member_stems = [], set()
        for n in sorted(fbx):
            match = NPM_FBX.fullmatch(n)
            if match is None:
                bad.append(n)
            else:
                member_stems.add(f"{match['code']}_{match['address']}")
        if len(member_stems) > 1:
            bad.append(f"mixed FBX stems: {sorted(member_stems)}")
        observed = str(bad) if bad else ("all match" if fbx else "no FBX files")
        v12.findings.append(finding("fail" if bad or not fbx else "pass", "FBX names", observed,
                                    "{code}_{Address}_01..20.fbx and {code}_{Address}_Ground.fbx with one common stem",
                                    v12.source_pdf_pages))
    else:
        ground_name, part = f"{stem}_Ground.fbx", re.compile(rf"^{re.escape(stem)}_(0[1-9]|1[0-9]|20)\.fbx$")
        if ground_name not in fbx:
            v1.findings.append(finding("fail", "Ground FBX", f"{sorted(fbx)}", ground_name, pages))
        bad = sorted(n for n in fbx if n != ground_name and not part.match(n))
        v12.findings.append(finding("fail" if bad else "pass", "FBX names", f"{bad or 'all match'}",
                                    f"{stem}_01..20.fbx and {ground_name}", v12.source_pdf_pages))
    check_fbx_headers(st["V002"], fbx)
    st["V006"].findings.append(finding("not_run", "embedded atlases", "PNG inside FBX not extracted",
                                       "sizes, <= 3 MB, no alpha, 8 px padding", st["V006"].source_pdf_pages, SCENE_NOTE))


def fbx_role(name: str) -> str:
    stem = Path(name).stem
    return "light" if stem.endswith("_Light") else "ground" if stem.endswith("_Ground") else "oks"


def add_scene(st: dict[str, Stage], kind: str, profile: dict, fbx: dict[str, bytes], notes: list[str],
              ground_area_m2: float | None = None, footprint_holes=None, diffuse_px: dict | None = None,
              ground_materials: list[str] | None = None, export_meta=None, npm_atlas: dict | None = None,
              require_ucx_geojson: bool = False, *, target: Path | None = None, npm_master: Path | dict | None = None,
              site_layout: Path | None = None, vpm_ground_diffuse: dict | None = None,
              prefetched=None, indexed=False):
    """Blender readback of each FBX; replaces the scene not_run placeholders it covers.
    npm_atlas {FBX name: npm_atlas.json dict} feeds the NPM V006 "UV atlas padding" readback (#1580); an NPM
    OKS FBX without one keeps that finding not_run. Ground requires its own FBX-bound `site_layout` (#2295).
    `npm_master` is the explicit --master input;
    `target` excludes using the delivery itself as a work source for V006.
    ground_area_m2 (site minus OKS footprint) selects the VPM Ground triangle band (reg p.29)
    and is the expected top-down area for the Ground footprint-coverage finding.
    footprint_holes is an optional list of XY rings for the footprint-hole coverage finding.
    ground_materials is an optional allow-list (names or globs): only those faces feed both footprint findings.
    diffuse_px {(slot, udim): side px} from the archive Diffuse PNGs feeds the VPM V009 texel density."""
    import tempfile
    oks_count = sum(fbx_role(name) == "oks" for name in fbx) if npm_atlas else 0
    zip_layout = (Path(npm_site_layout_path(target))
                  if kind == "npm" and target is not None and target.suffix.lower() == ".zip" else None)
    ambiguous_layout = zip_layout is not None and sum(fbx_role(name) == "ground" for name in fbx) > 1
    # Archive-wide placeholders become independent per-file coverage, never a
    # claim that one readable FBX represents all siblings. Empty inventories keep
    # the original placeholders.
    covered = {"V002": "units and scale", "V008": "UV channel and islands",
               "V006": "embedded atlases", "V009": "texel density"}
    if fbx:
        for stage_id, placeholder in covered.items():
            if stage_id in st:
                st[stage_id].findings = [f for f in st[stage_id].findings
                                         if not (f.name == placeholder and f.evidence == SCENE_NOTE)]
    with tempfile.TemporaryDirectory() as tmp:
        for name, data in sorted(fbx.items()):
            role = fbx_role(name)
            required = {"V002", "V003", "V004", "V005"}
            if kind == "npm":
                required.add("V006")
            if role != "light":
                required.add("V013")
                if kind == "vpm":
                    required.update(("V008", "V009", "V010"))
            pending = {}
            for stage_id in sorted(required & st.keys()):
                pending[stage_id] = finding("not_run", covered.get(stage_id, "scene checks"),
                                            f"{name}: no scene result", st[stage_id].check,
                                            st[stage_id].source_pdf_pages, name)
                st[stage_id].findings.append(pending[stage_id])
            path = Path(tmp) / Path(name).name
            future = prefetched.get(name) if prefetched else None
            if future is None:
                path.write_bytes(data)
            try:
                rb = future.result() if future is not None else readback(path)
            except (OSError, RuntimeError) as exc:
                # one unreadable FBX must not hide the others (team audit T04: a _Light import error ended the loop)
                notes.append(f"scene readback skipped for {name}: {exc}")
                rb = None
            if "V006" in pending and role == "ground":
                if ambiguous_layout:
                    st["V006"].findings.append(finding(
                        "fail", SITE_UV_NAME, f"{name}: one ZIP site layout needs exactly one Ground FBX",
                        SITE_UV_EXPECTED, [9], name, data={"code": "site_layout_ambiguous"}))
                else:
                    sidecar = site_layout or zip_layout
                    if sidecar is None:
                        parent = target.parent if target is not None else Path.cwd()
                        sidecar = parent / sidecar_name(Path(name).name)
                    st["V006"].findings.append(site_padding(rb, name, data, sidecar))
                if name in (npm_atlas or {}):
                    notes.append(f"{name}: --npm-atlas is OKS evidence, not Ground site UV layout")
            atlas = (npm_atlas or {}).get(name) if "V006" in pending and role == "oks" else None
            if atlas is not None:
                padding = _npm_padding(rb, atlas, name, role, oks_count, npm_master, target, notes)
                if padding:
                    st["V006"].findings.remove(pending.pop("V006"))
                    st["V006"].findings.extend(padding)
            if rb is None:
                continue
            if require_ucx_geojson and rb.get("readback_ok") and isinstance(rb.get("meshes"), list):
                stage = st["V001"]
                stage.findings = [f for f in stage.findings
                                  if not (f.name == "customer UCX presence" and f.evidence == name)]
                count = sum(m["name"].upper().startswith("UCX_") for m in rb["meshes"])
                stage.findings.append(finding("pass" if count else "fail", "customer UCX presence", str(count),
                                              "at least one UCX_ mesh per FBX", [], name))
            height_meta = None
            if export_meta is not None:
                unknown = set(export_meta) - set(fbx)
                height_meta = export_meta.get(name)
                if unknown:
                    height_meta = {'error': f'unmapped export_meta filenames: {sorted(unknown)}'}
                elif not isinstance(height_meta, dict) or height_meta.get('fbx_sha256') != digest(data):
                    height_meta = {'error': f'{name}: missing/stale export_meta fbx_sha256 or record'}
            found = scene_findings(rb, kind, fbx_role(name), profile, ground_area_m2=ground_area_m2,
                                   footprint_holes=footprint_holes, diffuse_px=diffuse_px,
                                   ground_materials=ground_materials,
                                   export_meta=height_meta, indexed=indexed,
                                   vpm_diffuse=(vpm_ground_diffuse if target is not None and role == "ground"
                                                and name == f"{target.stem}.fbx" else None))
            if rb.get("readback_ok") and isinstance(rb.get("meshes"), list):
                # #1716: no MAF schedule reaches this path, so a recognized GroundEl mesh gets an explicit not_run
                v004 = found.setdefault("V004", [])
                v004.extend(maf_dimensions_not_run(rb["meshes"], name, v004))
            if kind == "npm":
                _no_texture_findings(found, fbx_role(name), name, rb)
                if role == "oks" and atlas is None:
                    # #1580: the 8 px padding of the V006 stub is read from the exported UVs, never dropped
                    found.setdefault("V006", []).append(
                        finding("not_run", NPM_UV_NAME, f"{name}: npm_atlas.json not given "
                                f"(--npm-atlas {name}=PATH)", "every face inside its atlas region, "
                                "8 px padding (reg p.9 §5.4)", [9], name))
            for stage_id, findings in found.items():
                if stage_id in st:
                    if findings and stage_id in pending:
                        st[stage_id].findings.remove(pending[stage_id])
                    st[stage_id].findings.extend(findings)
            notes.append(f"scene readback: {name} in Blender {rb.get('blender')}")


def add_build_manifest(st: dict[str, Stage], target: Path, data: bytes, files: dict[str, bytes],
                       master: Path | dict | None, manifest: Path | None, notes: list[str],
                       kind: str | None = None) -> str | None:
    """V001 "build manifest" findings of one ZIP (#1423); the manifest file and the master are read, never written.

    master: one path, or {role: path} ([D328]: OKS master, Ground source). Returns None when the manifest compared
    the given master roles (match, stale or foreign role), else why no role was compared (#1810)."""
    path = manifest if manifest is not None else Path(build_manifest.manifest_path(target))
    if os.path.normcase(str(path.resolve())) == os.path.normcase(str(target.resolve())):
        raise ValueError(f"build manifest {path} is the package itself")
    raw = path.read_bytes() if path.is_file() else None
    if manifest is not None and raw is None:
        raise ValueError(f"build manifest {manifest} does not exist")
    members = {n: digest(d) for n, d in files.items()}
    master_sha = build_manifest.master_hashes(master)
    v1 = st["V001"]
    rows = build_manifest.manifest_findings(raw, members, target.name, digest(data), master_sha,
                                            str(path.resolve().parent))
    if kind == "npm" and raw is not None and master is None:
        # #1637: an NPM ZIP with a build manifest and no --master is a fail, not a not_run wait like V015-V017
        rows = [("fail", "manifest_master_missing",
                 f"manifest_master_missing: NPM package {target.name} has build manifest {path.name} but no --master "
                 "was given, so the build master was not compared with the current master; rerun with --master PATH "
                 "(--master oks=PATH --master ground=PATH for OKS + Ground)")] + [
            r for r in rows if r[1] != "manifest_master_unchecked"]
    for status, code, detail in rows:
        v1.findings.append(finding(status, "build manifest", detail, "one master revision; hashes of every zipped "
                                   "artifact and check report match; required checks passed (#1423)",
                                   v1.source_pdf_pages, path.name, data={"code": code} if status != "pass" else None))
    if raw is None:
        return f"no build manifest {path.name} beside {target.name}, so the stale check compared no master"
    notes.append(f"build manifest: {path.name}")
    if not members or any(code == "manifest_unreadable" for _, code, _ in rows):
        return f"build manifest {path.name} could not be read against the package, so no master was compared"
    return None


def add_master(st: dict[str, Stage], kind: str, master: Path | None, notes: list[str]) -> bool:
    """DER-03 quad master: read the work FBX back, or leave V003 'master quads' not_run ([D021], [D198]).

    True when the V003 check took the master input (a failed readback is its own V003 not_run naming the file)."""
    if "V003" not in st:
        return False
    if master is None:
        st["V003"].findings.append(finding("not_run", "master quads", "quad work FBX not given (--master)",
                                           "quad master; VPM faces <= 4 m [D021]", [8, 29], "DER-03"))
        return False
    try:
        rb = readback(master)
    except (OSError, RuntimeError) as exc:
        notes.append(f"master readback skipped for {master.name}: {exc}")
        st["V003"].findings.append(finding("not_run", "master quads", f"{master.name}: readback failed",
                                           "quad master; VPM faces <= 4 m [D021]", [8, 29], "DER-03"))
        return True
    st["V003"].findings.extend(master_findings(rb, kind))
    notes.append(f"master readback: {master.name} in Blender {rb.get('blender')}")
    return True


def _same_file(a, b) -> bool:
    return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))


GROUND_WORK = "Ground work FBX topology: quads wherever possible; triangles allowed and reported; no n-gons [D312]"


def add_ground_work(st: dict[str, Stage], kind: str, ground, target: Path, oks: Path | None, scene: bool,
                    notes: list[str]) -> tuple[Path | None, str | None]:
    """#1919 ([D366], [D312]): V003 'ground work quads' from an explicit `--master ground=PATH` work FBX readback.

    Separate from the delivered-FBX scene checks and from the OKS 'master quads' result; only the shared D312 face
    rule runs (no facade checks). Returns (the file read, None) or (None, why Ground was not read); an unread Ground
    gets a V003 not_run `ground_work_unread` naming what was not checked - never a pass, never a first-file pick.
    No ground role: nothing is added (unnamed/OKS behaviour unchanged)."""
    if ground is None:
        return None, None
    paths = ground if isinstance(ground, list) else [ground]
    names = ", ".join(Path(p).name for p in paths)
    path = Path(paths[0])
    if "V003" not in st:
        return None, f"the {str(kind).upper()} profile has no V003 work-mesh check"
    if not scene:
        reason = "the Ground work-mesh check runs only with --scene on a ZIP or FBX"
    elif len(paths) != 1:
        reason = "several Ground sources: the Ground work-mesh check takes one work FBX and never picks one [D332]"
    elif path.suffix.lower() != ".fbx":
        reason = f"{path.name} is not an FBX work file"
    elif not path.is_file():
        reason = f"{path.name} does not exist"
    elif _same_file(path, target):
        reason = f"{path.name} is the validated package itself, not a work FBX"
    elif oks is not None and _same_file(path, oks):
        reason = f"{path.name} is also the OKS master; one file is not read as two roles"
    else:
        try:
            rb = readback(path)
        except (OSError, RuntimeError) as exc:
            reason = f"{path.name}: readback failed ({exc})"
        else:
            st["V003"].findings.extend(ground_work_findings(rb, path))
            notes.append(f"ground work readback: {path.name} in Blender {rb.get('blender')}")
            return path, None
    st["V003"].findings.append(finding(
        "not_run", "ground work quads", f"--master ground={names} not read: {reason}; Ground work-mesh topology "
        "(triangles per object, n-gons) not checked", GROUND_WORK, [8, 29], "DER-03, [D366], [D312]",
        data={"code": "ground_work_unread", "role": "ground", "reason": reason, "paths": [str(p) for p in paths]}))
    notes.append(f"ground work not read: {reason}")
    return None, reason


def add_unused_roles(st: dict[str, Stage], master, compared: str | None, read: list, reasons: dict,
                     notes: list[str]):
    """#1810: one V001 not_run `master_role_unused` per explicit --master role that no check used; never fail/pass.

    compared: None = the build manifest compared every given role, else why it did not; read: the files the V003
    work-mesh checks took (OKS quad master, Ground work FBX #1919; a role whose every source is one of them, under
    any spelling, was used); reasons: {role: why its input was not read}. Hashing a file is not a use. An unkeyed
    path is not a role and keeps its note."""
    if compared is None or not isinstance(master, dict) or "V001" not in st:
        return
    for role in sorted(master):
        paths = master[role] if isinstance(master[role], list) else [master[role]]
        if any(r is not None and all(_same_file(p, r) for p in paths) for r in read):
            continue  # an independent V003 work-mesh check used this input
        reason = compared + (f"; {reasons[role]}" if reasons.get(role) else "")
        names = ", ".join(Path(p).name for p in paths)
        st["V001"].findings.append(finding(
            "not_run", "master role", f"--master {role}={names} unused: {reason}",
            "every given master role compared by the build manifest or used by the quad master check (#1810)",
            st["V001"].source_pdf_pages, names,
            data={"code": "master_role_unused", "role": role, "reason": reason, "paths": [str(p) for p in paths]}))
        notes.append(f"master role {role} unused: {reason}")


def _resolve_npm_atlas(npm_atlas, target: Path, files: dict, kind, scene: bool, notes: list[str]) -> dict:
    """{FBX name: loaded npm_atlas.json} for add_scene (#1580); every key must name an FBX of the target."""
    if not npm_atlas:
        return {}
    if not scene or kind != "npm" or target.suffix.lower() not in (".zip", ".fbx"):
        notes.append("npm_atlas unused: the UV atlas padding check runs on an NPM --scene readback of a ZIP or FBX")
        return {}
    names = [n for n in files if n.lower().endswith(".fbx")] if target.suffix.lower() == ".zip" else [target.name]
    out = {}
    for key, path in (npm_atlas.items() if isinstance(npm_atlas, dict) else npm_atlas):
        if key is None:
            oks = [n for n in names if fbx_role(n) == "oks"]
            if len(oks) != 1:
                raise ValueError(f"--npm-atlas without FBX=: needs exactly one OKS FBX, found {sorted(oks)}")
            key = oks[0]
        if key not in names:
            raise ValueError(f"--npm-atlas {key}: no such FBX in {target.name} ({sorted(names)})")
        if key in out:
            raise ValueError(f"--npm-atlas {key} given twice")
        path = Path(path)
        try:
            atlas = json.loads(path.read_text(encoding="utf-8"))
            load_layout(atlas)
        except (OSError, ValueError) as exc:
            raise ValueError(f"--npm-atlas {key}={path}: {exc}") from None
        out[key] = atlas
    return out


def _npm_atlas_provenance(atlas, role, oks_count, master, target) -> tuple[str, str]:
    """Compare #1505's binding only across a unique OKS member and explicit OKS work source."""
    if role != "oks":
        return "unverified", "not an OKS FBX"
    if oks_count != 1:
        return "unverified", "multiple OKS FBX members; no unique pairing"
    # Like the quad check, a bare --master is the legacy explicit OKS source.
    path = master.get("oks") if isinstance(master, dict) else master
    if isinstance(path, list):
        return "unverified", "multiple OKS masters; no unique pairing"
    if path is None:
        return "unverified", "no explicit OKS master"
    if "master" not in atlas:
        return "unverified", "legacy layout has no master binding"
    path = Path(path)
    try:
        if target is not None and path.samefile(target):
            return "unverified", "OKS master aliases the validation target"
        if not path.is_file() or not path.stat().st_size:
            return "unverified", f"OKS master {path.name} is missing or empty"
        sha = build_manifest.sha256_file(path)
    except OSError as exc:
        return "unverified", f"cannot hash OKS master {path.name}: {exc}"
    try:
        build_manifest.check_atlas_master(atlas, sha)
    except build_manifest.AtlasBindingError as exc:
        if exc.reason == "atlas_master_mismatch":
            return "rejected", (f"{exc.reason}: atlas SHA-256 {atlas['master']['sha256']} does not match "
                                f"OKS master {path.name} SHA-256 {sha}")
        return "rejected", str(exc)
    return "verified", f"OKS master {path.name} SHA-256 {sha}"


def _npm_padding(rb, atlas, name, role, oks_count, master, target, notes) -> list[Finding]:
    status, detail = _npm_atlas_provenance(atlas, role, oks_count, master, target)
    data = {"status": status, "detail": detail}
    if status == "rejected":
        # A proven stale reference is a member failure even if the scene readback failed.
        return [finding("fail", NPM_UV_NAME, f"{name}: {detail}",
                        "atlas bound to the current OKS master and its atlas UDIM inventory", [9], name,
                        data={"atlas_master": data})]
    if rb is None:
        return []  # retain the existing no-scene-result diagnostic
    rows = npm_uv_findings(rb, atlas, name)
    for row in rows:
        row.data["atlas_master"] = data
        label = "atlas/master verified" if status == "verified" else "geometry only; atlas/master unverified"
        row.observed += f"; {label}: {detail}"
        if status == "unverified" and row.status == "pass":
            # The text summary may elide passing findings in multi-finding stages.
            notes.append(f"{name}: V006 padding {label}: {detail}")
    return rows


def validate(target: Path, kind: str | None, profiles, scene: bool = False,
             ground_area_m2: float | None = None, footprint_holes=None,
             master: Path | dict | None = None, ground_materials: list[str] | None = None, export_meta=None,
             manifest: Path | None = None, npm_atlas: dict | list | None = None,
             require_ucx_geojson: bool = False, *, site_layout: Path | None = None,
             strategy: str = "serial", decode_diffuse: bool = False) -> ValidationReport:
    """npm_atlas {FBX name | None: npm_atlas.json path} or [(name | None, path)] (#1580): None = the single FBX
    target / the only OKS FBX of the ZIP; a name that is not an FBX of the target, a name given twice, or an unusable
    layout raises ValueError."""
    if export_meta is not None and not isinstance(export_meta, dict):
        raise ValueError("export_meta must map exact FBX filenames to bounds_m records")
    if ground_area_m2 is not None:
        check_ground_area(ground_area_m2)
    if ground_materials is not None:
        ground_materials = check_ground_materials(ground_materials)
    if strategy not in ("serial", "scheduled", "indexed", "first-failure"):
        raise ValueError("unknown validation strategy")
    suffix = target.suffix.lower()
    if decode_diffuse and (suffix != ".zip" or kind != "vpm"):
        raise ValueError("--decode-diffuse requires explicit --profile vpm and a ZIP")
    if strategy != "serial" and (suffix != ".zip" or kind != "vpm"):
        raise ValueError("non-serial strategies require explicit --profile vpm and a ZIP")
    if strategy == "indexed" and not scene:
        raise ValueError("indexed requires --scene")
    data = target.read_bytes()
    if require_ucx_geojson and suffix != ".zip":
        raise ValueError("customer UCX/GeoJSON presence checks require an NPM ZIP")
    files, notes = {}, []
    compared = f"a single {suffix or 'extensionless'} file has no build manifest, so no master was compared"
    if suffix == ".geojson":
        kind = "vpm"
    elif kind is None and suffix in (".zip", ".fbx"):
        kind = profile_from_name(target.name)
        if kind is not None:
            notes.append(f"profile {kind.upper()} from the name grammar of {target.name}")
    if kind is None and suffix in (".fbx", ".png", ".max"):
        kind = "npm"
        notes.append("profile NPM by default (name gives no profile); pass --profile npm|vpm")
    if suffix == ".zip":
        # #2208: one read binds the report. SHA-256, size, preflight, bundle members and the scene FBX bytes all come
        # from `data`; the path is never reopened (an archive replaced mid-run cannot split the evidence). BytesIO
        # over immutable bytes shares the buffer (no second archive-sized copy); members are read as before.
        early = zip_precheck(io.BytesIO(data))
        if early is not None:
            kind = kind or "vpm"
            st = build_stages(profiles, kind)
            st["V001"].findings.append(finding("fail", "ZIP", f"{target.name}: {early[1]}", "readable ZIP, safe paths",
                                               st["V001"].source_pdf_pages, data={"code": early[0]}))
            return report(target, data, kind, profiles, st, notes)
        try:
            files = read_bundle(io.BytesIO(data), max_uncompressed=4 * 10**9)
        except BundleError as exc:
            kind = kind or "vpm"
            st = build_stages(profiles, kind)
            cause = exc.__cause__
            observed = str(exc)
            extra = {"code": bundle_code(exc)}
            if isinstance(cause, UnicodeDecodeError):
                member = exc.member if isinstance(getattr(exc, "member", None), str) else ""
                observed = f"V001 {target.name}: {exc}"
                extra.update({
                    "rule_id": "V001",
                    "file": target.name,
                    "member": member,
                    "exception_class": type(cause).__name__,
                    "message": str(cause),
                })
            st["V001"].findings.append(finding(
                "fail", "ZIP", observed, "readable ZIP, safe paths", st["V001"].source_pdf_pages, data=extra))
            return report(target, data, kind, profiles, st, notes)
        if kind is None:
            kind = "vpm" if any(n.lower().endswith((".geojson", ".png")) for n in files) else "npm"
            notes.append(f"profile auto-detected as {kind.upper()} from archive content "
                         "(the name matches neither {code4}_{Address} nor SM_{Address})")
    if require_ucx_geojson and kind != "npm":
        raise ValueError("customer UCX/GeoJSON presence checks require an NPM ZIP")
    if kind is None:
        raise ValueError(f"cannot infer profile for {target.name}; pass --profile npm|vpm")
    profile = profiles.profile(kind)
    st = build_stages(profiles, kind)
    atlases = _resolve_npm_atlas(npm_atlas, target, files, kind, scene, notes)
    if site_layout is not None:
        names = files if suffix == ".zip" else [target.name] if suffix == ".fbx" else []
        ground = [name for name in names if name.lower().endswith(".fbx") and fbx_role(name) == "ground"]
        if not (kind == "npm" and scene and len(ground) == 1):
            raise ValueError(f"--site-layout needs --scene on exactly one NPM Ground FBX; found {sorted(ground)}")

    if suffix == ".zip":
        archive = profile["archive"]
        limit = archive.get("max_bytes") or (archive["ground_max_bytes"] if target.stem.endswith("_Ground") else archive["oks_max_bytes"])
        status, observed = size_status(len(data), limit)
        st["V001"].findings.append(finding(status, "archive size", observed, f"<= {limit} B",
                                           st["V001"].source_pdf_pages, conflicts=[]))
        fbx = {n: d for n, d in files.items() if n.lower().endswith(".fbx")}
        diffuse_px = None
        vpm_ground_diffuse = None
        prefetched = {}
        if kind == "vpm":
            vpm_ground_diffuse = {} if scene and target.stem.endswith("_Ground") else None
            # Fork one immutable input into two independent tasks: Blender on the
            # primary FBX and package checks on this thread. Join before scene
            # findings, which require texture facts. No concurrent stage writes.
            with ExitStack() as stack:
                def prefetch(name, raw):
                    import tempfile
                    folder = stack.enter_context(tempfile.TemporaryDirectory())
                    path = Path(folder) / Path(name).name
                    path.write_bytes(raw)
                    pool = stack.enter_context(ThreadPoolExecutor(max_workers=1))
                    options = {"local_uv": True} if strategy == "indexed" and fbx_role(name) == "ground" else {}
                    prefetched[name] = pool.submit(readback, path, **options)

                diffuse_px = validate_vpm_zip(
                    target.stem, files, profile, st, ground_diffuse=vpm_ground_diffuse,
                    strategy=strategy, decode_diffuse=decode_diffuse, prefetch=prefetch if scene and strategy != "serial" else None)
            if diffuse_px is None:
                notes.append("partial: first-failure stopped before texture and scene checks")
                return report(target, data, kind, profiles, st, notes)
        else:
            validate_npm_zip(target.stem, files, profile, st, require_ucx_geojson)
        if require_ucx_geojson:
            notes.append("NPM customer addendum: UCX and GeoJSON presence only; no VPM content rules applied")
            for name in sorted(fbx):
                st["V001"].findings.append(finding("not_run", "customer UCX presence", "no scene result",
                                                   "at least one UCX_ mesh per FBX", [], name))
        compared = add_build_manifest(st, target, data, files, master, manifest, notes, kind)
        if scene:
            add_scene(st, kind, profile, fbx, notes, ground_area_m2, footprint_holes, diffuse_px,
                      ground_materials, export_meta, atlases, require_ucx_geojson, target=target, npm_master=master,
                      site_layout=site_layout, vpm_ground_diffuse=vpm_ground_diffuse, prefetched=prefetched,
                      indexed=strategy == "indexed")
    elif suffix == ".fbx":
        check_fbx_headers(st["V002"], {target.name: data})
        if scene:
            add_scene(st, kind, profile, {target.name: data}, notes, ground_area_m2, footprint_holes,
                      ground_materials=ground_materials, export_meta=export_meta, npm_atlas=atlases,
                      target=target, npm_master=master, site_layout=site_layout)
        else:
            notes.append("single FBX: header only; add --scene for the Blender readback")
    elif suffix == ".geojson":
        st["V011"].findings.extend(geojson_findings(
            data, profile, target.stem.endswith("_Ground"), source_name=target.name))
        notes.append("single GeoJSON: only V011 applies")
    elif suffix == ".png" and kind == "npm":
        st["V006"].findings.extend(npm_texture_findings({target.name: data}, profile))
    elif suffix == '.max':
        notes.append('Max scene: delivered byte identity only; native geometry and manual checks remain open')
    else:
        notes.append(f"unsupported file type {suffix}")
    # A scene readback of an FBX/ZIP consumes the area: VPM selects the triangle band, and both
    # profiles check Ground footprint coverage. Anywhere else the value is unused.
    scene_readback = bool(scene and kind in ("vpm", "npm") and suffix in (".zip", ".fbx"))
    quad = master.get('oks') if isinstance(master, dict) else master
    oks_reason, read = None, None
    if isinstance(quad, list):
        notes.append('multiple OKS sources: quad master not selected; V003 master check remains not_run')
        oks_reason = "several OKS sources: the quad master check takes one work FBX and never picks one [D332]"
        quad = None  # [D332]: independent dependencies are not permission to choose the first source.
    elif quad is not None:
        quad = Path(quad)
    if scene_readback:
        if add_master(st, kind, quad, notes):
            read = quad
        elif oks_reason is None:
            oks_reason = f"the {str(kind).upper()} profile has no V003 quad master check"
    elif quad is not None:
        notes.append(f"master {quad.name} unused: the master check runs with --scene on a ZIP or FBX")
        oks_reason = "the quad master check runs only with --scene on a ZIP or FBX"
    ground_read, ground_reason = add_ground_work(st, kind, master.get("ground") if isinstance(master, dict) else None,
                                                 target, quad, scene_readback, notes)
    add_unused_roles(st, master, compared, [read, ground_read], {"oks": oks_reason, "ground": ground_reason}, notes)
    if ground_area_m2 is not None and not scene_readback:
        notes.append(f"ground_area_m2 {ground_area_m2} unused: the VPM Ground band applies only to a VPM --scene readback")
    if footprint_holes is not None and not scene_readback:
        notes.append("footprint_holes unused: the footprint-hole check applies only to a --scene readback")
    if ground_materials is not None and not scene_readback:
        notes.append("ground_materials unused: the footprint checks apply only to a --scene readback")
    return report(target, data, kind, profiles, st, notes)


def _ground_materials_arg(text: str) -> list[str]:
    """Comma-separated material names or fnmatch globs; empty entries are an error."""
    items = [item.strip() for item in text.split(",")]
    if not items or any(not item for item in items):
        raise argparse.ArgumentTypeError(f"ground_materials entry must be a non-empty name or glob, got {text!r}")
    return items


def _holes_arg(text: str):
    """JSON list of footprint-hole rings: [[[x, y], ...], ...]."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(f"footprint_holes must be JSON: {exc.msg}") from None
    if not isinstance(data, list) or not data:
        raise argparse.ArgumentTypeError("footprint_holes must be a non-empty JSON list of rings")
    return data


def _area_arg(text: str) -> float:
    try:
        return check_ground_area(float(text))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from None


FINDING_CODES = {"PNG readable": "png_not_png", "no alpha in ERM/Normal": "png_alpha", "no alpha": "png_alpha",
                 "8-bit RGB/RGBA": "png_format", "flat placeholder": "png_placeholder",
                 "foreign files": "foreign_files", "flat archive": "zip_nested"}


DELIVERY_STATUS_ABSENT = object()  # no `status` key: pre-#1682 reports and export.zip receipts
DELIVERY_NOTE = 'Delivered file: byte control, not model acceptance.'


def add_delivery_receipt(target, data, stages, notes):
    """Bind validation to adjacent delivery reports, including the final Max review copy (#1645)."""
    if target.suffix.lower() not in ('.zip', '.max'):
        return
    from adapters.max.agr_tools.package_core import check_delivery_receipt

    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError('duplicate delivery report key: ' + key)
            out[key] = value
        return out

    # The per-archive `<zip>.delivery.json` (#1682) is authoritative: a parent-wide historical
    # `package_report.json` may describe another package, so it is read only when no sidecar exists.
    paths = [Path(str(target) + '.delivery.json')]
    if target.suffix.lower() == '.zip' and not os.path.lexists(paths[0]):
        paths = [target.parent / 'package_report.json']
    paths = [p for p in paths if os.path.lexists(p)]
    if not paths and target.suffix.lower() != '.max':
        notes.append('Historical ZIP: no delivery receipt; delivered bytes are not attested.')
        return
    try:
        if not paths:
            raise ValueError('missing delivery report for ' + target.name)
        line, status = '', DELIVERY_STATUS_ABSENT
        for path in paths:
            body = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)
            if (target.suffix.lower() == '.zip' and path.name == 'package_report.json'
                    and isinstance(body, dict) and 'delivered' not in body):
                notes.append('Historical package_report.json has no delivered field; '
                             'it provides no delivery attestation.')
                continue
            if not isinstance(body, dict) or 'delivered' not in body:
                raise ValueError('missing delivered field in ' + str(path))
            actual = check_delivery_receipt(target, body['delivered'])
            if actual['delivered']['sha256'] != digest(data):
                raise ValueError('delivered file changed during validation: ' + target.name)
            # Only the verified canonical line is shown, never stale report display text.
            line = actual['summary_ru'].splitlines()[-1]
            status = body.get('status', DELIVERY_STATUS_ABSENT)
        if not line:
            stages['V001'].findings.append(finding('not_run', 'delivered file',
                'Historical package report without delivered; no delivery attestation',
                'no delivery receipt supplied', [], data={'code': 'delivered_not_attested'}))
            return
        # Packers always write passed=false; the report status says what the archive is (#1682).
        if status == 'incomplete':
            stages['V001'].findings.append(finding('fail', 'delivered file',
                f'{target.name}: packer report status incomplete; a diagnostic archive is never delivered',
                'packer status packaged_not_validated', [], data={'code': 'delivered_incomplete'}))
            return
        if status is not DELIVERY_STATUS_ABSENT and status != 'packaged_not_validated':
            stages['V001'].findings.append(finding('not_run', 'delivered file',
                f'{target.name}: unknown packer report status {status!r}; no delivery attestation',
                'packer status packaged_not_validated', [], data={'code': 'delivery_status_unknown'}))
            return
        notes.append(DELIVERY_NOTE)
        notes.append(line)
        stages['V001'].findings.append(finding('pass', 'delivered file', line,
            'delivered SHA-256 and size match the report', [], data={'code': 'delivered_match'}))
    except (OSError, ValueError, TypeError) as exc:
        stages['V001'].findings.append(finding('fail', 'delivered file', f'{target.name}: {exc}',
            'delivered SHA-256 and size match the report', [], data={'code': 'delivered_mismatch'}))


def report(target, data, kind, profiles, stages, notes) -> ValidationReport:
    """Every failed finding of a known kind carries data.code (qa.package corpus: one code per defect, #979)."""
    add_delivery_receipt(target, data, stages, notes)
    for stage in stages.values():
        for f in stage.findings:
            if f.status == "fail" and "code" not in f.data and f.name in FINDING_CODES:
                f.data["code"] = FINDING_CODES[f.name]
    return ValidationReport(kind, str(target), digest(data), profiles.pdf_sha256, profiles.pdf_verified,
                            list(stages.values()), notes, profiles.standards_sha256, code_commit())


def write_new(out: Path, data: bytes, inputs: list[Path]):
    """Write `data` to a new file `out` via `out.partial`; refuse any alias of an input or an existing file."""
    partial = Path(str(out) + ".partial")
    taken = {os.path.normcase(str(p.resolve())) for p in inputs}
    for path in (out, partial):
        if os.path.normcase(str(path.resolve())) in taken:
            raise ValueError(f"output {path} is an input")
        if path.exists():
            raise ValueError(f"output {path} already exists; recheck never overwrites")
    with open(partial, "xb") as fh:
        fh.write(data)
    try:
        os.link(partial, out)  # fails if `out` appeared meanwhile: no clobber
    finally:
        partial.unlink()


def run_recheck(old: Path, out: Path, standards: Path, as_json: bool, target: Path | None = None) -> int:
    try:
        old_bytes = old.read_bytes()
        snap = read_snapshot(standards)  # digest and stage schema from the same bytes
        validator = snapshot_validator(snap)
        result = recheck(old_bytes, str(old), snapshot_digest(snap), code_commit(),
                         expected_stages=lambda kind: expected_stages(validator, kind), recheck_target=target)
        stored_target = Path(json.loads(old_bytes)["target"])
        write_new(out, json_bytes(result), [old, stored_target, Path(result["target"])])
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        print(f"Error: recheck: {exc}", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2) if as_json else recheck_summary(result))
    return result["exit_code"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("target", type=Path, nargs="?")
    ap.add_argument("--profile", choices=["npm", "vpm"])
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    ap.add_argument("--standards", type=Path, help="standards folder (default: <repo>/standards)")
    ap.add_argument("--decode-diffuse", action="store_true", help="VPM ZIP: decode full-size Diffuse pixels in V007")
    ap.add_argument("--strategy", choices=("serial", "scheduled", "indexed", "first-failure"), default="serial",
                    help="VPM ZIP: reuse map measurements and overlap Blender; indexed adds adaptive geometry and UV diagnostics with --scene; first-failure stops at a blocking precheck")
    ap.add_argument("--scene", action="store_true", help="read every FBX back in background Blender")
    ap.add_argument("--npm-require-ucx-geojson", action="store_true",
                    help="NPM ZIP: opt into customer presence checks for UCX (needs --scene) and GeoJSON")
    ap.add_argument("--export-meta", type=Path,
                    help="exporter export_meta.json with fbx_records (#1342), or a JSON mapping exact FBX "
                         "filenames to {bounds_m, fbx_sha256}; feeds V013 Z bounds")
    ap.add_argument("--recheck", type=Path, metavar="OLD_REPORT", help="re-read a stored report.json (needs --output)")
    ap.add_argument("--recheck-target", type=Path, metavar="ZIP", help="check this copy instead of the stored target")
    ap.add_argument("--output", type=Path, help="new file for the recheck result (never an existing file)")
    ap.add_argument("--ground-area-m2", type=_area_arg, metavar="M2",
                    help="VPM Ground area = site minus OKS footprint, m2 (reg p.29 triangle band; without it: review)")
    ap.add_argument("--master", action="append", metavar="WORK_FBX | ROLE=PATH",
                    help="quad work FBX of this delivery (DER-03, [D198]); read back with --scene. Build manifest "
                         "stale check per role: --master oks=PATH --master ground=PATH ([D328], #1525)")
    ap.add_argument("--build-manifest", type=Path, metavar="FILE",
                    help="build manifest of a ZIP (default: <stem>.build.json beside it; #1423)")
    ap.add_argument("--footprint-holes", type=_holes_arg, default=None, metavar="JSON",
                    help="JSON list of OKS footprint-hole rings [[[x,y],...], ...]; hole coverage is not_run without it")
    ap.add_argument("--ground-materials", type=_ground_materials_arg, action="append", default=None,
                    metavar="NAMES",
                    help="Ground material names or fnmatch globs (comma-separated, repeatable); only those faces "
                         "feed the footprint area and hole checks (default: every non-UCX render face)")
    ap.add_argument("--npm-atlas", action="append", default=None, metavar="[FBX=]NPM_ATLAS_JSON",
                    help="npm_atlas.json of an NPM OKS FBX (repeatable; FBX= may be omitted for a single FBX or a ZIP "
                         "with one OKS FBX): with --scene, V006 reads the exported UVs against its regions and the "
                         "8 px padding (#1580) and verifies the atlas binding when one OKS master and member can "
                         "be paired (#1947); without an atlas that finding stays not_run")
    ap.add_argument("--site-layout", type=Path, help="FBX-bound Ground UV layout for NPM --scene (#2295); "
                    "default: <archive>.zip.uv-layout.json for ZIPs, <Ground FBX>.uv-layout.json for standalone FBX")
    args = ap.parse_args(argv)
    if args.ground_materials is not None:
        args.ground_materials = [item for group in args.ground_materials for item in group]
    if args.recheck is not None:
        if (args.target is not None or args.output is None or args.profile or args.scene
                or args.ground_area_m2 is not None or args.footprint_holes is not None or args.master is not None
                or args.ground_materials is not None or args.export_meta is not None
                or args.build_manifest is not None or args.npm_atlas is not None or args.npm_require_ucx_geojson
                or args.site_layout is not None or args.strategy != "serial" or args.decode_diffuse):
            ap.error("--recheck takes only --recheck-target, --output, --standards and --json")
        return run_recheck(args.recheck, args.output, args.standards or DEFAULT_STANDARDS, args.json,
                           args.recheck_target)
    if args.recheck_target is not None:
        ap.error("--recheck-target is only for --recheck")
    if args.output is not None:
        ap.error("--output is only for --recheck")
    if args.target is None:
        ap.error("target is required")
    if not args.target.is_file():
        print(f"Error: {args.target} does not exist", file=sys.stderr)
        return 1
    profiles = load_profiles(args.standards) if args.standards else load_profiles()
    if args.master is not None:
        try:
            parsed = build_manifest.master_args(args.master)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        args.master = ({r: [Path(p) for p in paths] if isinstance(paths, list) else Path(paths)
                        for r, paths in parsed.items()} if isinstance(parsed, dict) else Path(parsed))
        paths = [p for ps in args.master.values() for p in (ps if isinstance(ps, list) else [ps])] if isinstance(args.master, dict) else [args.master]
        for p in paths:
            if not p.is_file():
                print(f"Error: {p} does not exist", file=sys.stderr)
                return 1
    if args.build_manifest is not None and args.target.suffix.lower() != ".zip":
        print("Error: --build-manifest applies to a ZIP package", file=sys.stderr)
        return 2
    try:
        export_meta = load_z_meta(args.export_meta) if args.export_meta is not None else None
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    npm_atlas = None
    if args.npm_atlas is not None:  # FBX=PATH when the part before the first '=' names an FBX, else a bare PATH
        npm_atlas = [tuple(item.split("=", 1)) if item.split("=", 1)[0].lower().endswith(".fbx") and "=" in item
                     else (None, item) for item in args.npm_atlas]
    try:
        result = validate(args.target, args.profile, profiles, args.scene, args.ground_area_m2,
                          args.footprint_holes, args.master, ground_materials=args.ground_materials,
                          export_meta=export_meta, manifest=args.build_manifest, npm_atlas=npm_atlas,
                          require_ucx_geojson=args.npm_require_ucx_geojson, site_layout=args.site_layout,
                          strategy=args.strategy, decode_diffuse=args.decode_diffuse)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2) if args.json else result.summary())
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main())
