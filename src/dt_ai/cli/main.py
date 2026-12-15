import argparse
import json
import os
import re
import sys
from pathlib import Path

from dt_ai.core.build import build, build_bundle
from dt_ai.core.incremental import BuildRun, add_options
from dt_ai.core.io import json_bytes, read_json, repo_root, write_json
from dt_ai.core.models import BuildJob, MaterialRegistry, SCHEMAS
from dt_ai.core.profiles import load_profiles
from dt_ai.drawing.index import index_pdf
from dt_ai.materials.registry import merge_proposals
from dt_ai.spec import SpecStops, extract_spec
from dt_ai.spec.compare import compare_specs, markdown as spec_compare_markdown
from dt_ai.spec import revit_twin
from dt_ai.spec.mesh import questions_markdown
from dt_ai.spec.questions_file import merge as merge_questions
from dt_ai.validate.bundle import validate


def _native_path(text, nt=os.name == "nt"):
    """Map an MSYS '/c/...' (or backslash) drive path to 'C:/...' on Windows only."""
    if nt:
        m = re.match(r"^[/\x5c]([A-Za-z])(?:[/\x5c](.*))?$", text, re.S)
        if m:
            return Path(f"{m.group(1).upper()}:/{m.group(2) or ''}".replace("\\", "/"))
    return Path(text)


def parser():
    p = argparse.ArgumentParser(prog="dt", description="Digital Twin AI - synthetic NPM/VPM vertical slice")
    sub = p.add_subparsers(dest="command", required=True)
    profiles = sub.add_parser("profiles", help="Verify original profiles, source hashes and traceability")
    profiles.add_argument("action", choices=["check"])
    schemas = sub.add_parser("schemas", help="Export or compare versioned JSON Schema contracts")
    schemas.add_argument("--check", action="store_true")
    inspect = sub.add_parser("inspect", help="Read a job contract without modifying it")
    inspect.add_argument("--manifest", type=Path, required=True)
    index = sub.add_parser("index-pdf", help="Index all pages and embedded images; no OCR inference")
    index.add_argument("--source", type=Path, required=True)
    index.add_argument("--output", type=Path, required=True)
    reg = sub.add_parser("registry", help="Merge proposals while preserving approved decisions")
    reg.add_argument("action", choices=["merge"])
    reg.add_argument("--current", type=Path, required=True)
    reg.add_argument("--proposal", type=Path, required=True)
    reg.add_argument("--output", type=Path, required=True)
    spec = sub.add_parser("spec", help="Extract spec.json from a mesh dump; merge its questions; compare two specs")
    spec.add_argument("action", choices=["extract", "merge-questions", "compare"])
    spec.add_argument("--dump", type=Path, help="extract: dump of tools/source/measure_spec_blender.py")
    spec.add_argument("--object", type=Path, help="extract: object.json with id and frame")
    spec.add_argument("--output", type=Path, help="extract: new spec.json; report and questions beside it")
    spec.add_argument("--profile", choices=["npm_min", "mid"], default="npm_min")
    spec.add_argument("--section-search", choices=["reference", "adaptive"], default="reference",
                      help="extract: opt in to spatial indexing on large, sparse sections")
    spec.add_argument("--collect-stops", action="store_true",
                      help="extract: list every stop of one pass in <spec>.report.json (no spec written, exit 3); "
                           "nothing is substituted")
    spec.add_argument("--report", type=Path, help="merge-questions: <spec>.report.json of one version")
    spec.add_argument("--version", help="merge-questions: the spec version, e.g. v002")
    spec.add_argument("--into", type=Path, help="merge-questions: the object's questions.md (created if missing)")
    spec.add_argument("--a", type=Path, help="compare: first spec.json (its <spec>.report.json beside it)")
    spec.add_argument("--b", type=Path, help="compare: second spec.json (its <spec>.report.json beside it)")
    spec.add_argument("--tolerances", type=Path, help="compare / extract: benchmark tolerances.json (extract: its spec_extract thresholds)")
    fsrc_help = (
        "Experimental; not for production (OBJ03 unsuccessful, #117). "
        "Build a model by source modules (modules.json) and its spec by modules"
    )
    fsrc = sub.add_parser("from-source", help=fsrc_help, description=fsrc_help)
    for a in ("--dump", "--modules", "--object", "--output"):
        fsrc.add_argument(a, type=Path, required=True)
    intake_help = "Check an intake folder ('study the sources', archive/2026-11:docs/HARNESS_PLAN.md §15 (historical))"
    intake = sub.add_parser("intake", help=intake_help, description=intake_help)
    intake.add_argument("action", choices=["check"])
    intake.add_argument("--dir", type=Path, required=True, help="jobs/<JOB>/intake")
    evals = sub.add_parser("evals", help="Run agent-behaviour eval tasks (evals/<task>/task.json); report in a new run folder")
    evals.add_argument("--check-receipt", help="verify a regression receipt against --output/report.json (read-only)")
    evals.add_argument("--check-handoff", type=_native_path, metavar="BODY",
                       help="verify the PR body's handoff evidence before review_requested (read-only, #584)")
    evals.add_argument("--require-acceptance-table", action="store_true",
                       help="with --check-handoff: require a populated Acceptance table for rule-21 cards")
    evals.add_argument("--sha", help="with --check-handoff: full head sha (default: git rev-parse HEAD)")
    evals.add_argument("--suite", choices=["regression", "capability"])
    evals.add_argument("--task", help="one task id (its folder under evals/)")
    evals.add_argument("--references", action="store_true",
                       help="grade each task's reference evidence and compare with its reference verdict")
    evals.add_argument("--evidence", action="append", default=[], metavar="NAME=PATH",
                       help="with --task: use this file for an evidence rule, e.g. transcript=<path>")
    evals.add_argument("--branch", help="branch whose evidence is graded (default: the current one)")
    evals.add_argument("--main", type=_native_path, help="main checkout holding logs/ (default: from git)")
    evals.add_argument("--evals-dir", type=_native_path, help="default: <repo>/evals")
    evals.add_argument("--output", type=_native_path, help="new run folder (default: <main>/logs/evals/runs/<time>-<selector>)")
    qa = sub.add_parser("qa", help="Mesh QA gates; xview = inv_xview overlap gate (#527), postcondition of a build "
                                   "step; visibility = VPM hidden / back-visible faces and open edges (#1447)")
    qa.add_argument("check", choices=["xview", "visibility"])
    qa.add_argument("input", type=Path, help="FBX, .blend (headless Blender) or parts .npz")
    qa.add_argument("--out", type=Path, required=True, help="new report.json (never the input, never overwritten)")
    qa.add_argument("--parts", nargs="+", help="check only these objects / named parts (default: every mesh)")
    qa.add_argument("--profile", default=None, help="xview: NPM or VPM (-OKS / -GROUND): xView 2 mm / 5 mm thresholds")
    qa.add_argument("--coords", default=None, choices=["local", "inplace", "as-stored"],
                    help="xview: local = object location subtracted, float64 (default)")
    qa.add_argument("--context", nargs="+", default=[],
                    help="visibility: real context meshes (opaque occluders, not checked), e.g. the tower")
    qa.add_argument("--config", type=Path, help="visibility: JSON/YAML config (materials, eyes, n-of-16, edge classes)")
    qa.add_argument("--blender", default=os.environ.get("DT_BLENDER"), help="Blender executable for FBX / .blend")
    qa.add_argument("--timeout", type=float, default=3600, help="Blender dump timeout, seconds")
    from dt_ai.cli import shared_tools
    shared_tools.add_parsers(sub)
    for name in ("build", "validate"):
        item = sub.add_parser(name, help="Build/check a labelled development bundle; never certify delivery")
        if name == "build":
            inputs = item.add_mutually_exclusive_group(required=True)
            inputs.add_argument("--job", type=Path)
            inputs.add_argument("--model", type=Path, help="assemble a graph of AGR meshes into a new review directory")
        else:
            item.add_argument("--archive", type=Path, required=True)
        item.add_argument("--output", type=Path)
        if name == "build":
            add_options(item)
        item.add_argument("--blender", help="Blender for development bundles only, defaults to DT_BLENDER")
    return p


def _attempts_gate(root, path):
    """#128: a runner whose path lies inside a locked jobs/<JOB>/ does not start. Prints the blocking reasons
    and returns their number; the rule itself lives in tools/git-hooks/pipeline_gate.py (hooks share it)."""
    jobs = Path(os.path.abspath(root / "jobs"))
    supplied = Path(os.path.abspath(path))
    # A local cache can be on another Windows drive.
    if not supplied.is_relative_to(jobs) or supplied == jobs:
        return 0
    rel = supplied.relative_to(jobs).parts
    gate_path = root / "tools" / "git-hooks" / "pipeline_gate.py"
    if not gate_path.is_file():
        return 0
    import importlib.util
    spec = importlib.util.spec_from_file_location("pipeline_gate", gate_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    errors = module.run_errors(root, rel[0])
    for e in errors:
        print(f"ERROR: pipeline_gate: {e}", file=sys.stderr)
    return len(errors)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        root = repo_root()
        if args.command == "profiles":
            data = load_profiles(root)
            print(f"OK: {len(data)} profiles, source hash, traceability pages")
        elif args.command == "schemas":
            for name, model in SCHEMAS.items():
                path = root / "schemas" / (name + ".schema.json")
                data = json_bytes(model.model_json_schema())
                if args.check:
                    if not path.exists() or path.read_bytes() != data:
                        raise ValueError(f"Schema drift: {path.name}")
                else:
                    path.write_bytes(data)
            print(f"OK: {len(SCHEMAS)} schemas")
        elif args.command == "inspect":
            job = BuildJob.model_validate(read_json(args.manifest.read_bytes()))
            print(json_bytes({"project_id": job.project.project_id, "synthetic": job.project.synthetic,
                              "materials": len(job.registry.materials), "surfaces": len(job.master.surfaces)}).decode())
        elif args.command == "index-pdf":
            result = index_pdf(args.source, args.output)
            print(f"Indexed {len(result['pages'])} pages: {args.output / 'index.json'}")
        elif args.command == "from-source":
            from dt_ai.geometry import from_source
            if _attempts_gate(root, args.output):     # #128
                return 2
            if args.output.exists():
                raise ValueError(f"{args.output} exists; write a new versioned run")
            obj = read_json(args.object.read_bytes())
            inputs = from_source.Inputs(levels=[(lv["name"], float(lv["elev_m"])) for lv in obj["levels"]],
                                        opening_depth_m=obj.get("opening_depth_default_m", 0.4),
                                        weld_m=obj.get("weld_m", 0.003))
            model, spec_doc, report, scene = from_source.build_from_modules(
                read_json(args.dump.read_bytes()), read_json(args.modules.read_bytes()), obj["id"], inputs)
            args.output.mkdir(parents=True)
            write_json(args.output / "model-dump.json", model)
            write_json(args.output / "spec.json", spec_doc)
            write_json(args.output / "modules-report.json", report)
            write_json(args.output / "modules-scene.json", scene)
            print(f"from-source: {args.output}; {report['triangles']} triangles; spec {len(spec_doc['floors'])} floors")
        elif args.command == "evals":
            if args.check_handoff is not None:
                from twinqa.evals.handoff import check_handoff_file, head_sha
                if (args.suite or args.task or args.references or args.evidence or args.branch
                        or args.main or args.evals_dir or args.check_receipt is not None):
                    print("ERROR: --check-handoff accepts only --sha and --output, not run options", file=sys.stderr)
                    return 1
                sha = head_sha(Path.cwd()) if args.sha is None else args.sha
                problems = check_handoff_file(args.check_handoff, sha, args.output, Path.cwd(),
                                              require_acceptance_table=args.require_acceptance_table)
                for problem in problems:
                    print("ERROR: " + " ".join(str(problem).splitlines()), file=sys.stderr)
                if problems:
                    return 1
                print(f"OK: handoff evidence complete for {sha}")
                return 0
            if args.sha is not None:
                print("ERROR: --sha needs --check-handoff", file=sys.stderr)
                return 1
            if args.require_acceptance_table:
                print("ERROR: --require-acceptance-table needs --check-handoff", file=sys.stderr)
                return 1
            if args.check_receipt is not None:
                from twinqa.evals.receipt import check_receipt
                try:
                    if (args.suite or args.task or args.references or args.evidence or args.branch
                            or args.main or args.evals_dir):
                        raise ValueError("--check-receipt accepts only --output, not run options")
                    check_receipt(args.check_receipt, args.output)
                except (ValueError, OSError) as exc:
                    print("ERROR: " + " ".join(str(exc).splitlines()), file=sys.stderr)
                    return 1
                print("OK: regression evals receipt matches report")
                return 0
            from twinqa.evals import runner
            try:
                overrides = dict(item.split("=", 1) for item in args.evidence)
            except ValueError:
                print("ERROR: --evidence takes NAME=PATH", file=sys.stderr)
                return 2
            try:
                code, report, out = runner.run(args.evals_dir or root / "evals", suite=args.suite, task=args.task,
                                               references=args.references, overrides=overrides, main=args.main,
                                               branch=args.branch, output=args.output)
            except (runner.EvalInputError, OSError) as exc:     # a run that stopped is 2, never 1 (review 2 of #142)
                print(f"ERROR: {exc}", file=sys.stderr)
                return 2
            print(runner.table(report))
            print(f"Report: {out / 'report.json'}; {report['passed']} passed, {report['failed']} failed, "
                  f"{report['not_measured']} not measured; exit {code}")
            return code
        elif args.command == "intake":
            from dt_ai.intake.check import check as intake_check
            result = intake_check(args.dir)
            print(json.dumps(result, ensure_ascii=False, indent=1))
            if not result["ok"]:
                return 1
        elif args.command == "spec" and args.action == "merge-questions":
            if not (args.report and args.version and args.into):
                raise ValueError("merge-questions needs --report, --version and --into")
            report = read_json(args.report.read_bytes())
            spec_doc = read_json(args.report.with_name(args.report.name.replace(".report.json", ".json")).read_bytes())
            old = args.into.read_text(encoding="utf-8") if args.into.exists() else None
            text = merge_questions(old, spec_doc["id"], args.version, report.get("questions"))
            args.into.parent.mkdir(parents=True, exist_ok=True)
            tmp = args.into.with_suffix(".md.tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(args.into)
            print(f"Questions: {args.into}; {len(report['questions'])} from {args.version}")
        elif args.command == "spec" and args.action == "compare":
            if not (args.a and args.b and args.tolerances and args.output):
                raise ValueError("compare needs --a, --b, --tolerances and --output")
            md = args.output.with_suffix(".md")
            for path in (args.output, md):
                if path.exists():
                    raise ValueError(f"{path} exists; write a new versioned comparison")
            docs = [read_json(x.read_bytes()) for x in (args.a, args.b)]
            reports = [read_json(x.with_name(x.name.replace(".json", ".report.json")).read_bytes()) for x in (args.a, args.b)]
            result = compare_specs(*docs, *reports, read_json(args.tolerances.read_bytes()),
                                   names=tuple(d["frame"]["source"] for d in docs))
            result["inputs"] = {"a": str(args.a), "b": str(args.b), "tolerances": str(args.tolerances)}
            write_json(args.output, result)
            md.write_text(spec_compare_markdown(result), encoding="utf-8")
            print(f"Compare: {args.output}; verdict {result['verdict']}; {len(result['failing'])} criteria outside: "
                  f"{', '.join(result['failing']) or 'none'}")
        elif args.command == "spec":
            if not (args.dump and args.object and args.output):
                raise ValueError("extract needs --dump, --object and --output")
            if _attempts_gate(root, args.output):     # #128
                return 2
            outputs = [args.output.with_suffix(s) for s in (".json", ".report.json", ".questions.md")]
            for path in [args.output] + outputs[1:]:
                if path.exists():
                    raise ValueError(f"{path} exists; write a new versioned spec")
            dump = read_json(args.dump.read_bytes())
            if dump.get("kind") == "revit-twin":         # band folders beside the index (#29)
                dump = revit_twin.load(args.dump)
            thresholds = read_json(args.tolerances.read_bytes()).get("spec_extract") if args.tolerances else None
            try:
                result, report = extract_spec(dump, read_json(args.object.read_bytes()), args.profile, thresholds,
                                              collect_stops=args.collect_stops, section_search=args.section_search)
            except SpecStops as exc:                     # rule 5: every stop listed, no spec written
                write_json(outputs[1], {**(exc.report or {}), "stops": exc.stops})
                for s in exc.stops:
                    print(f"STOP {s['level'] or s['stage']}: {s['message']}", file=sys.stderr)
                print(f"Stops: {len(exc.stops)}; report {outputs[1]}; no spec written", file=sys.stderr)
                return 3
            write_json(args.output, result.model_dump(exclude_none=True))
            write_json(outputs[1], report)
            if report["questions"]:
                outputs[2].write_text(questions_markdown(result.id, report["questions"]), encoding="utf-8")
            print(f"Spec: {args.output}; {len(result.expanded_floors())} floors ({len(result.floors)} written), "
                  f"{report['parts']} parts "
                  f"({report['attachment_parts_ignored']} not body, {report['decor']['elements']} decor elements), "
                  f"{len(report['questions'])} questions")
        elif args.command == "qa":
            from dt_ai.ops import xview_gate
            try:
                if args.check == "visibility":
                    from dt_ai.ops import visibility_gate
                    if args.profile is not None or args.coords is not None:
                        raise ValueError("--profile / --coords belong to xview, not to visibility")
                    conf = None
                    if args.config is not None:
                        import yaml
                        conf = yaml.safe_load(args.config.read_text(encoding="utf-8"))
                    rep = visibility_gate.run(args.input, args.out, args.context, args.parts, conf, args.blender,
                                              args.timeout)
                    print("\n".join(visibility_gate.summary_lines(rep)))
                    print(f"Report: {args.out}")
                    return 0 if rep["passed"] else 1
                if args.context or args.config is not None:
                    raise ValueError("--context / --config belong to visibility, not to xview")
                rep = xview_gate.run(args.input, args.out, args.profile or "NPM", args.coords or "local", args.parts,
                                     args.blender, args.timeout)
            except (ValueError, OSError, RuntimeError) as exc:     # input / setup error: 2, never a verdict
                print("ERROR: " + " ".join(str(exc).splitlines()), file=sys.stderr)
                return 2
            print("\n".join(xview_gate.summary_lines(rep)))
            print(f"Report: {args.out}")
            return 0 if rep["passed"] else 1
        elif args.command in ("derive", "ground", "place"):
            from dt_ai.cli import shared_tools
            return shared_tools.run(root, args)
        elif args.command == "registry":
            current = MaterialRegistry.model_validate(read_json(args.current.read_bytes()))
            proposal = MaterialRegistry.model_validate(read_json(args.proposal.read_bytes()))
            merged, conflicts = merge_proposals(current, proposal)
            write_json(args.output, merged.model_dump())
            write_json(args.output.with_suffix(".conflicts.json"), conflicts)
            print(f"Merged; {len(conflicts)} conflicts preserved separately")
        elif args.command == "build" and args.model:
            from dt_ai.core.model_graph import assemble
            if not args.output:
                raise ValueError("--model requires --output NEW_DIR")
            if args.blender is not None:
                raise ValueError("--model produces a review mesh only and cannot export with --blender")
            if any(_attempts_gate(root, p.resolve()) for p in (args.model, args.output, args.cache_dir) if p):
                return 2
            count = assemble(root, args.model, args.output, cache_dir=args.cache_dir, profile_run=args.profile_run)
            print(json.dumps(dict(status="review", meshes=count, delivery_passed=False)))
        else:
            if args.blender is None:
                args.blender = os.environ.get("DT_BLENDER")
            if _attempts_gate(root, args.job if args.command == "build" else args.archive):   # #128
                return 2
            output = args.output or (args.job.parent / "outputs" if args.command == "build" else args.archive.parent / "validation")
            if args.command == "build" and (args.cache_dir or args.profile_run):
                if args.cache_dir and _attempts_gate(root, args.cache_dir.resolve()):
                    return 2
                run = BuildRun("dt build", output, args.cache_dir, args.profile_run)
                archive = build_bundle(root, args.job, output, args.blender, run=run)
                with run.stage("validate"):
                    report = validate(root, archive, output, args.blender)
                run.finish(output)
            else:
                archive = build(root, args.job, output, args.blender) if args.command == "build" else args.archive
                report = validate(root, archive, output, args.blender)
            print(f"Report: {output / 'report.json'}; development_checks_passed={report.development_checks_passed}; delivery_passed=False")
            if any(c.status == "fail" for c in report.checks):
                return 1
            if args.command == "validate" and not report.development_checks_passed:
                return 2
        return 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
