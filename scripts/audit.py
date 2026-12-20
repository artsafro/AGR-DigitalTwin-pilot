"""new-case: Run independent audit lanes from a synced checkout. Write receipts outside the repo."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
NON_DCC = "not blender and not dcc"
OTHER = "acad or perf or job or max or panel_texture or native_max"
PARITY = "tests/dcc/test_sintez_parity_live.py"
LANES = {
    "ci": (f"{NON_DCC} and not ({OTHER})", []),
    "extra": (f"{NON_DCC} and ({OTHER})", []),
    "blender": ("blender or dcc", [f"--ignore={PARITY}"]),
    "sintez": ("blender or dcc", [PARITY]),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--lane", choices=["quality", "core", *LANES, "all"], default="all")
    parser.add_argument("--workers", type=int, default=1, help="CI only")
    parser.add_argument("--base", help="Git baseline for the optional quality lane")
    args = parser.parse_args()
    if (args.lane == "quality") != bool(args.base):
        parser.error("--lane quality requires --base and only that lane accepts it")
    out = args.out.resolve()
    if out.is_relative_to(ROOT) or out.exists() or args.workers < 1:
        parser.error("use a fresh output directory outside the checkout and a positive worker count")
    if args.lane == "quality":
        try:
            base = subprocess.check_output(
                ["git", "rev-parse", "--verify", "--quiet", "--end-of-options", args.base + "^{commit}"],
                cwd=ROOT, text=True,
            ).strip()
        except subprocess.CalledProcessError:
            parser.error("--base must resolve to a local commit")
    out.mkdir(parents=True)
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    py = sys.executable
    checks = {}
    summary = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
               "python": sys.version, "checks": checks}

    summary["dirty"] = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT))

    def run(name, cmd, junit=None, artifact=None):
        start = time.monotonic()
        with (out / f"{name}.log").open("xb") as log, (out / f"{name}.err").open("xb") as errors:
            try:
                rc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=errors).returncode
            except OSError as exc:
                log.write(str(exc).encode())
                rc = 127
        info = {"argv": cmd, "exit": rc, "seconds": round(time.monotonic() - start, 2)}
        if not rc and name in ("evals_geometry_mutation", "evals_mutation"):
            try:
                data = json.loads((out / f"{name}.log").read_text(encoding="utf-8"))
                if name == "evals_geometry_mutation":
                    stats = data["summary"]
                    info["counts"] = stats
                    if not stats["total"] or stats["caught"] != stats["total"] or data["false_positives"]:
                        info["incomplete"] = "geometry mutation regression"
                else:
                    info["counts"] = {k: data[k] for k in ("kills", "mutants", "false_fail_count")}
                    if (not data["mutants"] or data["kills"] != data["mutants"] or data["false_fail_count"]
                            or data["uncertain"] or data["reference_mismatches"]):
                        info["incomplete"] = "mutation regression"
            except (KeyError, TypeError, ValueError) as exc:
                info["incomplete"] = f"invalid measurement: {exc}"
        if junit:
            try:
                suites = list(ElementTree.parse(junit).iter("testsuite"))
                if not suites:
                    raise ValueError("missing pytest suite")
                info["counts"] = {key: sum(int(s.get(key, "0")) for s in suites)
                                  for key in ("tests", "failures", "errors", "skipped")}
                c = info["counts"]
                if name == "blender":
                    sentinel = "test_export_npm_writes_derivation_record_and_master_hash"
                    if not any(t.get("name") == sentinel and not any(t.find(tag) is not None for tag in ("failure", "error", "skipped"))
                               for suite in suites for t in suite.iter("testcase")):
                        info["incomplete"] = "real FBX export did not pass"
                if c["errors"] or c["failures"] or c["tests"] <= c["skipped"]:
                    info["incomplete"] = True
            except (OSError, ValueError, ElementTree.ParseError) as exc:
                info["incomplete"] = str(exc)
        if artifact and (not artifact.is_file() or not artifact.stat().st_size):
            info["incomplete"] = f"missing {artifact.name}"
        checks[name] = info
        (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(name, rc, info.get("counts", ""), flush=True)

    if env.get("AGR_RUST_ORIENTATION") == "1" and not env.get("FAST_ANYTHING_DISABLE"):
        # A requested native audit must not silently measure the NumPy fallback.
        run("orientation_backend", [py, "-c", (
            "from twinqa.geometry.checks import _rust_orientation as backend\n"
            "if backend is None: raise SystemExit('optional orientation wheel missing')\n"
            "print(backend.__file__)"
        )])

    if args.lane == "quality":
        # Advisory, with its own environment and output. Never instrument the timed lanes.
        summary["base"] = base
        run("links", ["lychee", "--offline", "--include-fragments=anchor-only", "--no-progress",
                      "README.md", "AGENTS.md", "docs/**/*.md", "routes/**/*.md"])
        run("imports", ["lint-imports", "--no-cache"])
        junit = out / "trimesh.xml"
        run("trimesh", [py, "-m", "pytest", "-q", "tests/qa/test_component_volume.py::test_trimesh_reference",
                        f"--junitxml={junit}"], junit)
        env["COVERAGE_FILE"] = str(out / ".coverage")
        junit = out / "coverage.xml"
        run("coverage", [py, "-m", "coverage", "run", "--branch", "--source=src", "-m", "pytest", "-q",
                         "tests/qa/test_orientation.py", "tests/qa/test_orientation_scaling.py",
                         "tests/qa/test_component_volume.py", "tests/qa/test_from_spec.py",
                         "tests/qa/test_from_spec_decor.py", "tests/qa/test_from_source.py",
                         f"--junitxml={junit}"], junit)
        xml = out / "lines.xml"
        run("lines", [py, "-m", "coverage", "xml", "-o", str(xml)])
        diff_report = out / "diff.json"
        run("diff", ["diff-cover", str(xml), "--compare-branch", base, "--format", f"json:{diff_report}"])
        if not checks["diff"]["exit"]:
            try:
                data = json.loads(diff_report.read_text(encoding="utf-8"))
                counts = {"lines": data["total_num_lines"], "missed": data["total_num_violations"]}
                checks["diff"]["counts"] = counts
                if not counts["lines"]:
                    checks["diff"]["measurement"] = "unmeasured"
            except (OSError, KeyError, TypeError, ValueError) as exc:
                checks["diff"]["incomplete"] = f"invalid coverage report: {exc}"
        profile = out / "orientation.txt"
        run("profile", [py, "-m", "pyinstrument", "--use-timing-thread", "-r", "text", "-o", str(profile),
                        "-m", "pytest", "-q", "tests/qa/test_orientation.py"], artifact=profile)

    if args.lane in ("all", "ci", "blender", "sintez"):
        from dt_ai.core.blender_runner import blender_executable, BLENDER_VERSION
        binary = blender_executable()
        if args.lane != "ci" or Path(binary).is_file():
            env["DT_BLENDER"] = env["TWINQA_BLENDER"] = binary
            env["AGR_TEST_BLENDER"] = binary
            env.setdefault("RUN_BLENDER_SMOKE", "1")
            run("blender_version", [binary, "--version"])
            version = (out / "blender_version.log").read_text(errors="replace").splitlines()
            if not version or version[0].strip() != f"Blender {BLENDER_VERSION}":
                checks["blender_version"]["incomplete"] = f"expected Blender {BLENDER_VERSION}"
            print(binary, version[:1], flush=True)

    if args.lane in ("all", "core"):
        run("dependencies", ["uv", "pip", "check", "--python", py])
        for name, flags in (("profiles", ["profiles", "check"]), ("schemas", ["schemas", "--check"]),
                            ("regression", ["evals", "--suite", "regression", "--output", str(out / "actual")]),
                            ("references", ["evals", "--suite", "regression", "--references",
                                            "--output", str(out / "evals")])):
            run(name, [py, "-m", "dt_ai.cli.main", *flags])
        for name, flags in (("architecture/skeleton_guard", []), ("architecture/search_noise", ["--check-docs"]),
                            ("architecture/duplicate_guard", ["--json"]), ("evals_mutation", ["--json"]),
                            ("evals_geometry_mutation", ["--json"]), ("max/build_agr_tools", [str(out / "AGR-Tools.mzp")])):
            run(Path(name).name, [py, f"tools/{name}.py", *flags])
    for lane, (markers, flags) in LANES.items():
        if args.lane not in ("all", lane):
            continue
        if lane == "sintez":
            from dt_ai.core.blender_runner import blender_command
            run("sintez_probe", blender_command(ROOT / "tools/blender/sintez_parity_fixture.py", ["--probe"]))
            if checks["sintez_probe"]["exit"]:
                print("SINTEZ comparison blocked. See sintez_probe.log and sintez_probe.err.")
                continue
        junit = out / f"{lane}.xml"
        parallel = ["-n", str(args.workers)] if lane == "ci" and args.workers > 1 else []
        with tempfile.TemporaryDirectory(prefix="agr-") as temp:
            run(lane, [py, "-m", "pytest", "-q", *parallel, "-m", markers, *flags,
                       f"--basetemp={temp}/t", f"--junitxml={junit}"], junit)
    return int(any(c["exit"] or c.get("incomplete") for c in checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
