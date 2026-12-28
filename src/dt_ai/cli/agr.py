"""Thin AGR command facade [D271].

Pattern: n/a | new-case: aliases over existing CLI processes, without geometry code.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from dt_ai.parts.gate1 import Gate1Refused, JOB_ENV, body_preview_paths, require_bound_write

ALIASES = {"inspect": ["inspect"], "package-vpm": ["derive", "package"], "package-npm": ["derive", "package-npm"], "ground": ["ground", "v015"],
           "zero": ["ground", "zero"],
           "place": ["place", "site"],   # #1407: MAF + Flora NPM + VPM at the same points
           "npm-light": ["derive", "maf-npm-light"]}   # #1410: MAF NPM-light + atlas UV (D293 conversion branch)
# agr ground (#1406): `agr ground site|zero|v015 ARGS` picks the step; any other first argument keeps the
# frozen Vatutino record `dt ground v015 ARGS` (unchanged for existing callers).
GROUND_STEPS = ("site", "zero", "v015")
# Repo scripts run unchanged with the caller's arguments; the scripts own validation and writes.
# export-meta (#1409): core adapters/max/agr_tools/export_meta.py, also importable inside 3ds Max (AGR Tools).
# checker (#1379): the SINTEZ stage command; Blender side tools/blender/sintez_checker.py via blender_runner.
# build-manifest (#1423): core adapters/max/agr_tools/build_manifest.py (delivery set consistency, FBX export owner).
SCRIPTS = {"openings": "tools/source/openings.py", "validate": "tools/qa/validate_package.py", "export-meta": "tools/derive/export_meta.py",
           "decor": "tools/methods/body/decor_command.py",  # DEC-06 section measurement and copy-only application
           "checker": "tools/qa/sintez_checker.py", "build-manifest": "tools/derive/build_manifest.py",
           "npm-ids": "tools/derive/npm_ids.py", "window-generate": "tools/windows/generate.py",
           "window-samples": "tools/windows/samples.py", "railing": "tools/blender/railing.py",
           "trainer": "tools/trainer/trainer.py",  # #1855 [D387]: etalon bank, practice run, score, ledger
           "library": "tools/library/publish.py",  # #1743, #1980: publish|accept|reject|reindex|check-job [D372, D368-D371, D421]
           # open-review (#1740): skeleton stage review-scene; copy to C:/x/review-<job>/, new Max 2026 or Blender
           "open-review": "tools/open_review_scene.py"}


STUBS = {
    "unwrap-atlas": "dt derive atlas --help; tools/materials/npm_atlas_udim.py (job-specific UV work)",
    "open-in-max": "routes/npm-oks.md step 7; existing Max bridge (confirm ownership first)",
    "contact-renders": "routes/npm-oks.md step 7; existing job review/contact renders, no universal command",
}


def main(argv=None) -> int:
    """Return the delegated status; refuse unavailable commands without launching tools."""
    args = list(sys.argv[1:] if argv is None else argv)
    trace = None
    if args[:1] == ["--profile-run"]:
        from dt_ai.core.incremental import BuildRun
        args = args[1:]
        if args and not args[0].startswith("-"):
            trace = BuildRun("agr " + args[0], Path.cwd(), profile_run=True)
    try:
        return _dispatch(args)
    except (OSError, Gate1Refused) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        if trace:
            print(json.dumps(trace.report()), file=sys.stderr)


def _dispatch(args: list[str]) -> int:
    if args in (["--help"], ["-h"]):
        print("usage: agr COMMAND [existing tool arguments]\n\nThin aliases [D271]; no new geometry implementation.")
        print("  --profile-run before COMMAND emits process timing and peak RSS to stderr")
        for name, target in ALIASES.items():
            print(f"  {name:18} dt {' '.join(target)}")
        for name, script in SCRIPTS.items():
            print(f"  {name:18} {script}")
        print("  ground site|zero   dt ground site SPEC NEW_OUT (any site, D293 order) | dt ground zero (#1406)")
        print("  brick-seams        tools.materials.brick_seams (shared stdlib core, JSON candidate)")
        print("  finish-trial       local exterior-face tile trial on a new Blender copy (#2300)")
        print("  floor-assembly     scoped DEC-06 and explicit operator stops for stages 2–4 (#2374)")
        print("  material-ids       REQUEST.json --receipt RECEIPT.json: read-only OKS VPM working-ID review (#2375)")
        print("  texture-schedule   REQUEST.json [--approval RECEIPT.json]: read-only OKS VPM texture schedule (#2376)")
        print("  vpm-uv             REQUEST.json --out NEW_DIR: OKS VPM UV on a new master, no UDIM (#2377)")
        print("  vpm-udim           REQUEST.json: OKS VPM UDIM via AGR Tools vpm.build; preview -> needs_human, "
              "fresh result -> pass (#2378)")
        print("  package triangulate --in ZIP --out NEW_ZIP (optional V003 copy-only step)")
        print("  delivery-export   VPM OKS pre-export checks and JSON receipt (export requires 3ds Max)")
        print("  master-qa          SCENE --scope {oks-vpm,oks-npm}: read-only master_topology + xView JSON (#2379)")
        print("  export-readback    REQUEST.json: OKS VPM readback of the actual delivery FBX (export-meta + UDIM "
              "binding, fresh Blender readback, xView) (#2380)")
        print("  vpm-to-npm         dt derive atlas + dt derive npm (stop on failure)")
        print("  maf-npm-to-vpm     --plan: inspect the MAF skeleton (no conversion)")
        print("  body               stage-1 body core tools/methods/body/body_lattice.py in Blender (#1736)")
        print("  body-preview       one bound job's floor module preview (no replication or FBX)")
        print("  proposal-check     REQUEST.json PARTS.json [PLAN_DIR]: read-only OKS proposal check (#2280)")
        print("  gate1-check        JOB --scenario S --stage ST: read-only project Gate 1 check, one JSON (#2372)")
        print("  facade             SOURCE NEW_DIR [--recognize | --request JSON [--measure]]")
        print("  uv-phase           READBACK MESH TEX_PX: inspect shared UV edges and pattern continuity")
        print("  facade-readback    TEXTURE_DIR FBX --blender EXE [--html]: compare embedded maps, UV and geometry")
        print("  facade-texture     NPM_BUILDING MESH RECIPE NEW_DIR: bake or assign a planned atlas")
        print("  facade-capture     BUILDING MESH NEW_DIR --px-per-m N: project VPM windows and wall skins")
        print("  facade-check       BUILDING REFERENCE CANDIDATE: compare orthographic renders and glass masks")
        print("  source-intake      hash-pinned OKS VPM drawing request: convert, census, plan or schedule (#2371)")
        print("  scene prepare      step 0: split a Revit FBX into layers for Artem's Max correction [D390] (#1867)")
        print("  scene apply-decision  copy Step 0 with the hash-bound floor composition (#2286)")
        print("  body-plan          measure wall openings on a confirmed single-band copy (#2286)")
        print("  body-sheet         compare the newly built wall band with source and wait for review (#2286)")
        print("  scenario-plan      SCENARIO [--stage STAGE] [--job ID]: inspect a stage or a stopped dry pass")
        print("  twin-review        inputs/REQUEST.json --sha256 SHA [--out NEW.html]: compare pinned geometry")
        print("  stage-study        inputs/REQUEST.json --sha256 SHA: read-only stage evidence")
        print("  ground-repair-check inputs/MESH --sha256 SHA --tex-px SIDE: NPM Ground copy preflight")
        print("  stage-bootstrap    create a new Step 0 config from staged inputs; never approve")
        print("  stage-sheet        current review picture and questions (OKS VPM)")
        print("  stage-decision     record a reply bound to the current review picture")
        print("  mesh-quality       measure a hash-pinned OKS VPM master (OBSERVE only)")
        print("  ucx                UCX Main/Ground: ucx_build -> readback -> ucx10_core gap + V010 [D330]")
        for name, pointer in STUBS.items():
            print(f"  {name:18} unavailable: {pointer}")
        print("\nvpm-to-npm [--blender EXE] ATLAS_ARGS --then-npm NPM_ARGS\n"
              "Use agr vpm-to-npm --help for argument groups. Other aliases forward --help unchanged.\n"
              "ucx MODEL OUT Main|Ground [key=value ...] [--blender EXE] [--gap-m M] (agr ucx --help)\n"
              "export-meta check PATH | record FBX --source S [--top Z|unknown] [--out NEW.json]\n"
              "PDF intake: dt index-pdf --help; exported topology: dt qa xview --help.\n"
              "Arguments and relative paths are unchanged; existing tools own validation and writes.")
        return 0
    if args[:1] == ["scenario-plan"]:
        from dt_ai.cli.scenario_plan import main as plan_main
        return plan_main(args[1:])
    if args[:1] in (["twin-review"], ["stage-study"]):
        from dt_ai.cli.staged_study import main as study_main
        return study_main(args[0], args[1:])
    if args[:1] == ["ground-repair-check"]:
        from dt_ai.cli.ground_repair_check import main as repair_main
        return repair_main(args[1:])
    if args[:1] == ["maf-npm-to-vpm"]:
        return _maf_plan(args[1:])
    if args[:1] == ["uv-phase"]:
        from dt_ai.cli.uv_phase import main as phase_main
        return phase_main(args[1:])
    if args[:1] == ["facade-readback"]:
        from dt_ai.intake.facade_readback import main as readback_main
        return readback_main(args[1:])
    if args[:1] == ["facade-texture"]:
        from dt_ai.intake.facade_texture import main as texture_main
        return texture_main(args[1:])
    if args[:1] == ["facade-capture"]:
        from dt_ai.intake.facade_capture import main as capture_main
        return capture_main(args[1:])
    if args[:1] == ["facade-check"]:
        from dt_ai.intake.transfer_review import main as review_main
        return review_main(args)
    if args[:1] == ["facade"]:
        from dt_ai.intake.facade import main as facade_main
        return facade_main(args[1:])
    if args[:1] == ["source-intake"]:
        from dt_ai.intake import drawing_method

        return drawing_method().source_intake_main(args[1:])
    if args[:1] == ["proposal-check"]:
        from dt_ai.parts.proposal_check import main as proposal_main
        return proposal_main(args[1:])
    if args[:2] == ["package", "triangulate"]:
        from dt_ai.geometry import package_triangulate
        return package_triangulate.main(args[2:])
    if args[:1] == ["gate1-check"]:
        from dt_ai.cli.gate1_check import main as gate1_check_main

        return gate1_check_main(args[1:])
    if args[:1] == ["delivery-export"]:
        from dt_ai.cli.delivery_export import main as delivery_export_main

        return delivery_export_main(args[1:])
    if args[:1] == ["master-qa"]:
        from dt_ai.cli.master_qa import main as master_qa_main

        return master_qa_main(args[1:])
    if args and args[0] in STUBS:
        print(f"ERROR: {args[0]} is not implemented; use {STUBS[args[0]]}", file=sys.stderr)
        return 2
    if args[:1] == ["ground"] and args[1:2] and args[1] in GROUND_STEPS:
        return subprocess.run([sys.executable, "-m", "dt_ai.cli.main", "ground", *args[1:]], check=False).returncode
    if args and args[0] in ALIASES:
        return subprocess.run([sys.executable, "-m", "dt_ai.cli.main", *ALIASES[args[0]], *args[1:]], check=False).returncode
    if args and args[0] == "brick-seams":
        script = Path(__file__).resolve().parents[3] / "tools/materials/brick_seams.py"
        return subprocess.run([sys.executable, str(script), *args[1:]], check=False).returncode
    if args[:1] == ["finish-trial"]:
        from dt_ai.intake.finish_trial import main

        return main(args[1:])
    if args[:1] == ["floor-assembly"]:
        script = Path(__file__).resolve().parents[3] / SCRIPTS["decor"]
        return subprocess.run([sys.executable, str(script), *args], check=False).returncode
    if args[:1] == ["material-ids"]:
        from dt_ai.intake.material_ids import main

        return main(args[1:])
    if args[:1] == ["texture-schedule"]:
        from dt_ai.intake.texture_schedule import main

        return main(args[1:])
    if args[:1] == ["vpm-uv"]:
        from dt_ai.intake.vpm_uv_stage import main

        return main(args[1:])
    if args[:1] == ["export-readback"]:
        from dt_ai.cli.export_readback import main

        return main(args[1:])
    if args[:1] == ["vpm-udim"]:
        from agr_mcp.udim import max_preview
        from dt_ai.intake.vpm_udim_stage import main

        return main(args[1:], preview=max_preview)
    if args and args[0] in SCRIPTS:
        script = Path(__file__).resolve().parents[3] / SCRIPTS[args[0]]
        return subprocess.run([sys.executable, str(script), *args[1:]], check=False).returncode
    if args[:1] == ["body-preview"]:
        tail = args[1:]
        if tail in (["--help"], ["-h"]):
            print("usage: AGR_JOB=ID agr body-preview [--blender EXE] (fixed job-local preview-plan.json)")
            return 0
        if tail and (len(tail) != 2 or tail[0] != "--blender"):
            raise Gate1Refused("body-preview: only --blender EXE is supported")
        plan, out = body_preview_paths(os.environ.get(JOB_ENV))
        from dt_ai.core.blender_runner import blender_command
        script = Path(__file__).resolve().parents[3] / "tools/methods/body/body_lattice_blender.py"
        return subprocess.run(blender_command(script, ["--first-preview", str(plan), str(out)],
                                              executable=tail[1] if tail else None), check=False).returncode
    if args and args[0] == "body":
        # #1736: ONE stage-1 body builder; core tools/methods/body/body_lattice.py, Blender front body_lattice_blender.py
        tail = args[1:]
        if tail in ([], ["--help"], ["-h"]):
            print("usage: agr body [--blender EXE] PLAN.json NEW_OUT_DIR [--tex DIR] [--max-side M]\n"
                  "PLAN = schemas/BodyPlan.schema.json (Revit: floor_from_dump.py; DWG: plan_adapter_dwg.py).\n"
                  "Writes module.blend, body.blend, body.fbx, build.json; OUT must be new. TWINQA_BLENDER is used\n"
                  "when --blender is omitted.")
            return 0 if tail else 2
        exe = None
        if tail[:1] == ["--blender"] and len(tail) >= 2:
            exe, tail = tail[1], tail[2:]
        if len(tail) >= 2:
            require_bound_write(tail[0], outputs=(tail[1],))
        else:
            require_bound_write(*tail)
        from dt_ai.core.blender_runner import blender_command
        script = Path(__file__).resolve().parents[3] / "tools/methods/body/body_lattice_blender.py"
        return subprocess.run(blender_command(script, tail, executable=exe), check=False).returncode
    if args[:2] == ["scene", "apply-decision"] or args[:1] in (["body-plan"], ["body-sheet"]):
        from dt_ai.intake import body_chain
        width = 2 if args[0] == "scene" else 1
        return body_chain.main(" ".join(args[:width]), args[width:])
    if args[:1] == ["stage-bootstrap"]:
        from dt_ai.intake.stage_bootstrap import main as bootstrap_main
        return bootstrap_main(args[1:])
    if args[:1] in (["stage-sheet"], ["stage-decision"]):
        from dt_ai.intake import stage_sheet
        return stage_sheet.main(args[0], args[1:])
    if args[:1] == ["mesh-quality"]:
        from dt_ai.ops import load_mesh_quality_stage
        return load_mesh_quality_stage().agr_main(args[1:])
    if args and args[0] == "scene":
        # #1867 step 0 [D390]: propose the source split into layers; core dt_ai.intake.scene_prepare
        from dt_ai.intake import scene_prepare
        return scene_prepare.main(args[1:])
    if args and args[0] == "ucx":
        # #1404 [D330]: one UCX command; build core ucx_build, gap core ucx10_core (also AGR Tools in Max)
        from dt_ai.geometry import ucx_command
        return ucx_command.main(args[1:])
    if args and args[0] == "vpm-to-npm":
        tail = args[1:]
        if tail in (["--help"], ["-h"]):
            print("usage: agr vpm-to-npm [--blender EXE] ATLAS_ARGS --then-npm NPM_ARGS\n"
                  "ATLAS_ARGS: dt derive atlas --help (SPEC NEW_ATLAS --master MASTER [--kpp-spec KPP.json])\n"
                  "NPM_ARGS: dt derive npm --help (MASTER SPEC ATLAS NEW_EXPORT PREFIX)\n"
                  "No rollback; existing tools own their contracts. After npm, the NPM UV readback (#1580,\n"
                  "python -m twinqa.npm_uv) checks the exported FBX named in NEW_EXPORT/../export_npm_meta.json\n"
                  "against ATLAS/npm_atlas.json (every face inside its region, 8 px padding); a fail exits 1.\n"
                  "DT_BLENDER is used when --blender is omitted. Atlas must succeed before npm starts.")
            return 0
        blender = []
        if tail[:1] == ["--blender"] and len(tail) >= 2:
            blender, tail = tail[:2], tail[2:]
        if tail.count("--then-npm") != 1:
            print("ERROR: use dt derive atlas ARGS, then dt derive npm ARGS; agr needs ATLAS_ARGS --then-npm NPM_ARGS", file=sys.stderr)
            return 2
        split = tail.index("--then-npm")
        if split == 0 or split == len(tail) - 1:
            print("ERROR: dt derive atlas and dt derive npm both need arguments", file=sys.stderr)
            return 2
        for step in (["derive", "atlas", *tail[:split]], ["derive", *blender, "npm", *tail[split + 1:]]):
            status = subprocess.run([sys.executable, "-m", "dt_ai.cli.main", *step], check=False).returncode
            if status != 0:
                return status
        return npm_uv_readback(tail[split + 1:], blender)
    print(f"ERROR: unknown or missing command {args[:1]!r}; use agr --help (routes/npm-oks.md)", file=sys.stderr)
    return 2


def _maf_plan(args: list[str]) -> int:
    """Expose the reviewed skeleton, not an execution or delivery receipt."""
    usage = "agr maf-npm-to-vpm --plan (read-only skeleton; no conversion or QA)"
    if args in (["-h"], ["--help"]):
        print(usage)
        return 0
    if args != ["--plan"]:
        print(f"ERROR: use {usage}", file=sys.stderr)
        return 2
    scenario = "maf-npm-to-vpm"
    path = Path(__file__).resolve().parents[3] / "docs/agents/skeletons.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        ids = data["cells"][scenario]["stages"]
        if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
            raise ValueError("missing or duplicate stages")
        stages = [{"id": sid, **data["stages"][sid]} for sid in ids]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: {path}: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"scenario": scenario, "status": "plan_only", "passed": False, "stages": stages}, indent=2))
    return 0


NPM_VALUE_OPTIONS = {"--address", "--index", "--pivot", "--recipe-dir"}


def npm_positionals(npm_args: list[str]) -> list[str]:
    """MASTER SPEC ATLAS NEW_EXPORT [PREFIX] of dt derive npm arguments (value options skipped)."""
    out, skip = [], False
    for token in npm_args:
        if skip:
            skip = False
        elif token in NPM_VALUE_OPTIONS:
            skip = True
        elif not token.startswith("--"):
            out.append(token)
    return out


def npm_uv_readback(npm_args: list[str], blender: list[str]) -> int:
    """#1580: read the exported NPM FBX back and check its UVs against npm_atlas.json (twinqa.npm_uv)."""
    import json
    pos = npm_positionals(npm_args)
    if len(pos) < 4:
        print(f"ERROR: NPM UV readback needs MASTER SPEC ATLAS NEW_EXPORT, got {pos}", file=sys.stderr)
        return 2
    atlas, out = Path(pos[2]) / "npm_atlas.json", Path(pos[3]).resolve()
    meta = out.parent / "export_npm_meta.json"
    try:
        fbx = Path(json.loads(meta.read_text(encoding="utf-8"))["fbx"]).resolve()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: NPM UV readback: no exported FBX in {meta}: {exc}", file=sys.stderr)
        return 2
    if fbx.parent != out or not fbx.is_file():
        print(f"ERROR: NPM UV readback: {fbx} is not an exported FBX inside {out}", file=sys.stderr)
        return 2
    if not blender and os.environ.get("DT_BLENDER"):
        blender = ["--blender", os.environ["DT_BLENDER"]]  # the same Blender as the npm step
    return subprocess.run([sys.executable, "-m", "twinqa.npm_uv", str(fbx), str(atlas), *blender],
                          check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
