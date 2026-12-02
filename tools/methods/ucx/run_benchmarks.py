"""Run every ucx-collisions variant on the benchmark objects and append the measured rows.

Pattern: new-case: methods-catalog batch for the ucx-collisions class (#706).

    uv run python tools/methods/ucx/run_benchmarks.py [--bench kpp1 --bench ac08 ...] [--variant ...] \\
        [--out C:/x/methods/out/ucx-collisions] [--results docs/methods/ucx-collisions/results.jsonl]

Preflight verifies all requested source and listed texture pins against benchmark/methods/benchmarks.json. Per run, builds the
variant in a fresh factory Blender (build_variant_blender.py) into <out>/<bench>/<variant>/<source FBX name>
(`output_name` when the source file is not named SM_<Address>.fbx; the source is never written), packs a ZIP with the source package's textures when the source is a ZIP,
then measures it with tools/methods/run_variant.py in a fresh process. If the child hasn't published a row,
the batch records the failing stage with null metrics. One writer at a time; RESULTS.md comes from persisted rows.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import results_md  # noqa: E402
import run_variant  # noqa: E402
import ucx_variants as variants  # noqa: E402
from safe_write import check_target, refuse_aliases, same_file  # noqa: E402

CLASS = "ucx-collisions"
DEFAULT_BENCH = ("kpp1", "ac08", "tow02")
TIMEOUT_S = 3600


def verify_pin(bid: str, kind: str, path: Path, want: str) -> None:
    try:
        actual = run_variant.sha256(path)
    except FileNotFoundError as exc:
        raise run_variant.Refused(f"{bid}: missing {kind} {path}") from exc
    except OSError as exc:
        raise run_variant.Refused(f"{bid}: cannot read {kind} {path}: {exc}") from exc
    if actual != want:
        raise run_variant.Refused(f"{bid}: {kind} {path} sha256 differs from benchmarks.json")


def source_fbx(bench: dict) -> Path:
    src = bench["source"]
    bid = bench["id"]
    if src["kind"] not in ("zip", "fbx"):
        raise run_variant.Refused(f"{bid}: unsupported source kind {src['kind']!r}")
    path = Path(src["local_path"])
    verify_pin(bid, src["kind"], path, src["sha256"])
    if src["kind"] == "zip":
        path = Path(src["fbx_local_path"])
        verify_pin(bid, "extracted FBX", path, src["fbx_sha256"])
    return path


def verified_textures(bench: dict) -> list[Path]:
    paths = []
    for tex in bench["source"].get("textures") or []:
        path = Path(tex["local_path"])
        verify_pin(bench["id"], "texture", path, tex["sha256"])
        paths.append(path)
    return paths


def package(bench: dict, fbx: Path) -> Path:
    """Variant FBX + the source package's textures (every non-FBX member of a source ZIP, or the listed
    `textures` of an FBX source, sha256-checked), as a delivery package would carry them."""
    src = bench["source"]
    if src["kind"] != "zip" and not src.get("textures"):
        return fbx
    textures = verified_textures(bench)
    target = fbx.with_suffix(".zip")
    with target.open("xb") as out, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
        zout.write(fbx, fbx.name)
        if src["kind"] == "zip":
            with zipfile.ZipFile(src["local_path"]) as zin:
                for name in zin.namelist():
                    if not name.lower().endswith(".fbx"):
                        zout.writestr(name, zin.read(name))
        for path in textures:
            zout.write(path, path.name)
    return target


def protected_inputs(manifest: Path, benches: list[dict]) -> list[Path]:
    """Every file the batch reads: the manifest and, for every object in it, source / FBX-in-ZIP / textures /
    reference pictures. No planned destination may be (or alias) one of them."""
    paths = [manifest]
    for b in benches:
        src = b.get("source") or {}
        paths += [Path(src[k]) for k in ("local_path", "fbx_local_path") if src.get(k)]
        paths += [Path(t["local_path"]) for t in src.get("textures") or []]
        paths += [Path(r["local_path"]) for r in (b.get("reference_pictures") or {}).values()]
    return paths


def plan(a, benches: list[dict]) -> list[tuple]:
    """Preflight with no side effect: (bench, source, variant, out, report) per run, every destination (FBX,
    report, ZIP, results.jsonl, RESULTS.md) checked against the protected inputs and against each other."""
    runs, dests = [], [a.results, a.results.with_name("RESULTS.md")]
    for bid in a.bench or DEFAULT_BENCH:
        bench = run_variant.load_benchmark(a.benchmarks, bid, CLASS)
        src = source_fbx(bench)
        verified_textures(bench)
        for variant in a.variant or variants.VARIANTS:
            if variant not in variants.VARIANTS:
                raise run_variant.Refused(f"unknown variant {variant!r}; known: {list(variants.VARIANTS)}")
            # delivery name SM_<Address>.fbx: V012 derives the Address of the UCX names from the FBX stem
            out = a.out / bid / variant / bench["source"].get("output_name", src.name)
            rep = out.with_name(out.name + ".variant.json")
            runs.append((bench, src, variant, out, rep))
            dests += [out, rep, out.with_suffix(".zip")]
    refuse_aliases(dests, protected_inputs(a.benchmarks, benches))
    for i, d in enumerate(dests):
        for e in dests[i + 1:]:
            if same_file(d, e):
                raise run_variant.Refused(f"two planned destinations are the same file: {d} and {e}")
    for d in dests:
        check_target(d)
    return runs


def _diagnostic(summary: str, detail=None) -> str:
    if isinstance(detail, bytes):  # TimeoutExpired can carry bytes despite text=True
        detail = detail.decode("utf-8", errors="replace")
    tail = " ".join(str(detail or "").split())[-300:]
    return summary if not tail else f"{summary}: {tail}"


def _exception_diagnostic(exc: Exception) -> str:
    if isinstance(exc, subprocess.TimeoutExpired):
        return _diagnostic(f"timed out after {exc.timeout} s", exc.stderr or exc.stdout)
    return _diagnostic(type(exc).__name__, exc)


def _record_failure(results, bench, variant, stage, diagnostic, blender=None) -> None:
    status = "measure_failed" if stage == "measure" else "build_failed"
    reason = f"{stage} failed"
    null = {"reason": reason}
    row = {"schema": "methods-row/1", "class": CLASS, "variant": variant, "benchmark": bench["id"],
           "benchmark_source_sha256": bench["source"]["sha256"], "output": None, "output_sha256": None,
           "file_size_bytes": None, "wall_time_s": None, "wall_time_reason": reason, "measure_time_s": None,
           "failure_stage": stage, "triangles": None, "objects": None,
           "xview": null, "ucx": {"status": status, "reason": diagnostic}, "texel": null, "matid": null,
           "render_score": null, "class_metrics": {"passages": run_variant.PASSAGES_NOT_MEASURED}, "blender": blender}
    print(f"{bench['id']} {variant}: {reason}: {diagnostic}", file=sys.stderr)
    run_variant.append_row(results, row)


def _read_catalogue(path):
    try:
        return results_md.read_rows(path)
    except FileNotFoundError:
        return []


def _run_case(a, bench, src, variant, out, rep, blender, blender_command) -> bool:
    bid = bench["id"]
    stage, report = "build", {}
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        destinations = (out, rep, out.with_suffix(".zip"))
        for stale in destinations:
            check_target(stale)
        for stale in destinations:
            stale.unlink(missing_ok=True)
        cmd = blender_command(HERE / "build_variant_blender.py", (src, out, variant), executable=blender)
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
        if proc.returncode:
            raise run_variant.Refused(_diagnostic(f"exit {proc.returncode}", proc.stderr or proc.stdout))
        data = json.loads(rep.read_text(encoding="utf-8")) if rep.is_file() else {}
        if not isinstance(data, dict):
            raise run_variant.Refused(f"invalid build report: {rep.name} is not a JSON object")
        report = data
        if report.get("ok") is not True or not out.is_file():
            raise run_variant.Refused(_diagnostic("no successful build report or FBX", report.get("error") or proc.stderr))
        stage = "package"
        target = package(bench, out)
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        diagnostic = str(exc)[:450] if isinstance(exc, run_variant.Refused) else _exception_diagnostic(exc)
        _record_failure(a.results, bench, variant, stage, diagnostic, report.get("blender"))
        return False

    before = _read_catalogue(a.results)
    problem = None
    try:
        proc = subprocess.run([sys.executable, str(HERE.parent / "run_variant.py"), str(target), "--bench", bid,
                               "--class", CLASS, "--variant", variant, "--variant-report", str(rep),
                               "--results", str(a.results), "--benchmarks", str(a.benchmarks)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
        if proc.returncode:
            problem = _diagnostic(f"exit {proc.returncode}", proc.stderr or proc.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        problem = _exception_diagnostic(exc)

    # The measurement writer is finished and append_row publishes atomically. Use the
    # persisted delta, not return code, byte count, or a success line in stdout.
    if problem:
        print(f"{bid} {variant}: measure process failed: {problem}", file=sys.stderr)
    after = _read_catalogue(a.results)
    if after == before:
        _record_failure(a.results, bench, variant, "measure", problem or "child exited without a row", report.get("blender"))
        return False
    if (len(after) != len(before) + 1 or after[:-1] != before
            or tuple(after[-1].get(key) for key in ("class", "benchmark", "variant")) != (CLASS, bid, variant)):
        raise run_variant.Refused(f"{bid} {variant}: unexpected catalogue delta; refusing a second write")
    if not problem:
        print(f"{bid} {variant}: measured -> {after[-1]['row']}")
    return problem is None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bench", action="append")
    ap.add_argument("--variant", action="append")
    ap.add_argument("--out", type=Path, default=Path("C:/x/methods/out") / CLASS)
    ap.add_argument("--results", type=Path, default=ROOT / "docs" / "methods" / CLASS / "results.jsonl")
    ap.add_argument("--benchmarks", type=Path, default=run_variant.BENCHMARKS)
    a = ap.parse_args(argv)
    try:
        benches = json.loads(a.benchmarks.read_text(encoding="utf-8"))["objects"]
        runs = plan(a, benches)  # every check before the first mkdir / unlink / build
    except (run_variant.Refused, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"RUN_BENCHMARKS refused: {exc}", file=sys.stderr)
        return 4
    from dt_ai.core.blender_runner import blender_command, blender_executable   # one Blender command line (#1530)

    failed = False
    try:
        blender = blender_executable()
        for bench, src, variant, out, rep in runs:
            if not _run_case(a, bench, src, variant, out, rep, blender, blender_command):
                failed = True
    except (OSError, ValueError, KeyError, run_variant.metrics.MetricError) as exc:
        print(f"RUN_BENCHMARKS processing error: {exc}", file=sys.stderr)
        failed = True
    finally:
        try:
            results_md.write(a.results)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"RUN_BENCHMARKS render failed: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
