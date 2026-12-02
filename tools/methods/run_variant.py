"""Measure one methods-catalog variant output and append one JSON row (docs/methods/README.md, #706).

Pattern: new-case: methods catalog metric runner (one comparable row per variant x benchmark).

    uv run python tools/methods/run_variant.py <variant output .fbx|.zip> --bench <id> --class <class> \\
        --variant <name> [--variant-report <out>.variant.json | --wall-time-s S] [--render view=png ...] \\
        [--results docs/methods/<class>/results.jsonl] [--benchmarks benchmark/methods/benchmarks.json]

Row fields: wall time, triangles, objects, xView overlaps (shared 2 mm / 5 mm / 0.81 deg), UCX check (V010 +
V012 names), texel (min / median px/m), file size, MatID (slot integrity), render-vs-reference SSIM (null
without a reference picture or render), and the class metrics (ucx-collisions: model -> UCX fit; windows-glazing: glass objects, glass triangle
share, frame depth; ground-terrain: vertical deviation from the benchmark's reference surface, holes, boundary, UV;
building-body: source -> variant deviation, closed-shell share, triangles vs [D010]).
ground-terrain reads the benchmark source FBX as the reference (sha256 checked) and both `<fbx>.placement.json`
sidecars for the world frame; a missing reference or sidecar gives null figures with the reason.
Every ground readback (output and reference) is bound to its FBX by `source_sha256`: computed here, or carried by
a supplied --readback / --extra JSON; unbound evidence is null with the reason, another FBX's evidence an error.
For ucx-collisions a supplied main readback must claim the measured FBX digest to yield UCX checks or fit;
a missing digest leaves them unmeasured, and a mismatched digest prevents the append.
A metric that cannot be measured is null with a reason, never a made-up number.
Exit 0 row appended; 2 measurement error (nothing appended); 4 refused (bad arguments, unknown benchmark or
class, results path aliasing an input).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import methods_metrics as metrics  # noqa: E402
from safe_write import Refused, check_target, publish_text, refuse_aliases, same_file  # noqa: E402,F401

BENCHMARKS = ROOT / "benchmark" / "methods" / "benchmarks.json"
EXTRA = Path(__file__).resolve().parent / "extra_readback_blender.py"
PASSAGES_NOT_MEASURED = {"status": "not_measured", "reason": "the methods catalogue does not check passages"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_benchmark(path: Path, bench_id: str, cls: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    objs = {o["id"]: o for o in data["objects"]}
    if bench_id not in objs:
        raise Refused(f"unknown benchmark {bench_id!r}; known: {sorted(objs)}")
    if cls not in metrics.CLASSES:
        raise Refused(f"unknown class {cls!r}; known: {list(metrics.CLASSES)}")
    if cls not in objs[bench_id]["classes"]:
        raise Refused(f"class {cls!r} does not apply to benchmark {bench_id!r} ({objs[bench_id]['classes']})")
    return objs[bench_id]


def wall_time(report: Path | None, seconds: float | None) -> tuple[float | None, str | None]:
    if report is not None and seconds is not None:
        raise Refused("give --variant-report or --wall-time-s, not both")
    if report is not None:
        rep = json.loads(report.read_text(encoding="utf-8"))
        if rep.get("ok") is not True:
            raise Refused(f"variant report {report.name} is not ok: {rep.get('error')}")
        seconds = rep.get("wall_time_s")
        if seconds is None:
            raise Refused(f"variant report {report.name} has no wall_time_s")
    if seconds is None:
        return None, "no variant wall time given"
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds < 0:
        raise Refused(f"wall time must be a finite number >= 0, got {seconds!r}")
    return float(seconds), None


def variant_input(report: Path | None) -> dict | None:
    """The variant report's `input` block (what the variant was built from), copied into the row as-is."""
    if report is None:
        return None
    inp = json.loads(report.read_text(encoding="utf-8")).get("input")
    if inp is not None and not isinstance(inp, dict):
        raise Refused(f"variant report {report.name}: input must be an object, got {inp!r}")
    return inp


def methods_only_block(report: Path | None, variant: str) -> dict | None:
    """The variant report's `methods_only` block (#733: a build that skipped a quality gate, never a delivery), copied
    into the row. Fail closed: delivery must be exactly false, gates_skipped exactly true, failed_gates a list of
    unique non-empty names; the variant name must say `methods-only` iff the block is present, so the table never
    hides a gate bypass."""
    block = None if report is None else json.loads(report.read_text(encoding="utf-8")).get("methods_only")
    named = "methods-only" in variant
    if block is None:
        if named:
            raise Refused(f"variant {variant!r} is named methods-only but its report has no methods_only block")
        return None
    if not named:
        raise Refused(f"variant {variant!r} carries a methods_only block; its name must contain 'methods-only'")
    if not isinstance(block, dict) or block.get("delivery") is not False or block.get("gates_skipped") is not True:
        raise Refused(f"methods_only block must have delivery=false and gates_skipped=true, got {block!r}")
    failed = block.get("failed_gates")
    if not isinstance(failed, list) or not all(isinstance(g, str) and g for g in failed) or len(set(failed)) != len(failed):
        raise Refused(f"methods_only.failed_gates must be a list of unique non-empty names, got {failed!r}")
    return block


def ground_reference(bench: dict, readback: Path | None, extra: Path | None, tmp: Path) -> dict:
    """Reference surface of a ground-terrain benchmark: its source FBX read back (sha256 must match), plus its
    placement origin. A missing FBX or sidecar is a reason (null figures); a sha mismatch is an error."""
    src = Path(bench["source"]["local_path"])
    if not src.is_file():
        return {"rb": None, "extra": None, "offset": None, "reason": f"reference FBX missing at {src}"}
    if sha256(src) != bench["source"]["sha256"]:
        raise metrics.MetricError(f"reference {src.name} sha256 differs from benchmarks.json")
    if readback:
        rb = json.loads(readback.read_text(encoding="utf-8"))
    else:
        from twinqa.scene import readback as scene_readback

        rb = scene_readback(src)
        rb["source_sha256"] = bench["source"]["sha256"]  # computed from this verified file in this run (#1954)
    if not rb.get("readback_ok"):
        raise metrics.MetricError(f"reference readback failed: {rb.get('error')}")
    if extra:
        ex = json.loads(extra.read_text(encoding="utf-8"))
    elif readback:
        ex = None
    else:
        (tmp / "ref").mkdir()
        ex = run_extra(src, tmp / "ref")
    offset, reason = metrics.placement_offset(src)
    return {"rb": rb, "extra": ex, "offset": offset, "reason": reason, "sha256": bench["source"]["sha256"]}


def fbx_from(path: Path, tmp: Path) -> Path:
    if path.suffix.lower() == ".fbx":
        return path
    if path.suffix.lower() != ".zip":
        raise Refused(f"unsupported output {path.name}: expected .fbx or .zip")
    with zipfile.ZipFile(path) as z:
        fbx = [n for n in z.namelist() if n.lower().endswith(".fbx")]
        if len(fbx) != 1:
            raise metrics.MetricError(f"{path.name} holds {len(fbx)} FBX files; expected exactly 1")
        for name in z.namelist():  # textures next to the FBX so the readback sees their size
            target = (tmp / name).resolve()
            if tmp.resolve() not in target.parents:
                raise metrics.MetricError(f"zip member {name!r} escapes the extract folder")
        z.extractall(tmp)
    return tmp / fbx[0]


def run_extra(fbx: Path, tmp: Path, timeout: int = 900) -> dict:
    from dt_ai.core.blender_runner import blender_command   # the one Blender command line (#1378, #1530)

    out = tmp / "extra.json"
    cmd = blender_command(EXTRA, (fbx, out))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if not out.is_file():
        raise metrics.MetricError(f"extra readback wrote nothing (exit {proc.returncode}): {proc.stderr[-400:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def parse_renders(items) -> dict:
    out = {}
    for item in items or []:
        view, sep, path = item.partition("=")
        if not sep or not view or not path:
            raise Refused(f"--render needs view=path, got {item!r}")
        if view in out:
            raise Refused(f"--render view {view!r} given twice")
        if not Path(path).is_file():
            raise Refused(f"render {path} does not exist")
        out[view] = Path(path)
    return out


def references(bench: dict) -> dict:
    refs = {}
    for view, ref in (bench.get("reference_pictures") or {}).items():
        p = Path(ref["local_path"])
        if not p.is_file():
            raise metrics.MetricError(f"reference picture {view} missing at {p}")
        if sha256(p) != ref["sha256"]:
            raise metrics.MetricError(f"reference picture {view} sha256 differs from benchmarks.json")
        refs[view] = p
    return refs


def source_readback(bench: dict) -> dict:
    """Readback of the benchmark source FBX (building-body deviation), sha256-checked against benchmarks.json."""
    src = bench["source"]
    path, want = (Path(src["fbx_local_path"]), src["fbx_sha256"]) if src.get("fbx_local_path") else (
        Path(src["local_path"]), src["sha256"])
    if not path.is_file():
        raise metrics.MetricError(f"benchmark source FBX missing at {path}")
    if sha256(path) != want:
        raise metrics.MetricError(f"benchmark source {path.name} sha256 differs from benchmarks.json")
    from twinqa.scene import readback

    return readback(path)


def git_head() -> str | None:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=30).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def build_row(*, rb: dict, extra: dict | None, output: Path, bench: dict, cls: str, variant: str,
              wall: tuple, renders: dict, refs: dict, measure_s: float | None = None,
              tile_sides: dict | None = None, ground_ref: dict | None = None,
              source_rb: dict | None = None, fbx_sha256: str | None = None) -> dict:
    from twinqa.profiles import load_profiles

    if not rb.get("readback_ok"):
        raise metrics.MetricError(f"readback failed: {rb.get('error')}")
    ucx_unmeasured = None
    if cls == "ucx-collisions":
        if not fbx_sha256:
            raise metrics.MetricError("UCX checks need the measured FBX digest")
        # Matching the digest binds the readback's claim, not the process that produced it.
        if metrics._bound(rb, fbx_sha256, "readback") != metrics.BOUND:
            ucx_unmeasured = "not measured: readback without source_sha256"
        metrics._bound(extra, fbx_sha256, "extra readback")  # check even if there will be no fit
    triangles, objects = metrics.counts(rb)
    if ucx_unmeasured:
        ucx = {"status": "not_run", "checks": None, "reason": ucx_unmeasured}
    elif objects["ucx"]:
        ucx = metrics.ucx_check(rb, load_profiles().profile("vpm"))
    else:
        ucx = {"status": "fail", "checks": {"UCX present": "fail"}, "pieces": 0, "reason": "no UCX mesh"}
    row = {
        "schema": metrics.SCHEMA, "class": cls, "variant": variant, "benchmark": bench["id"],
        "benchmark_source_sha256": bench["source"]["sha256"], "output": output.name,
        "output_sha256": sha256(output), "file_size_bytes": output.stat().st_size,
        "wall_time_s": wall[0], "wall_time_reason": wall[1],
        "triangles": triangles, "objects": objects,
        "xview": metrics.xview(rb, "VPM"),
        "ucx": ucx,
        "texel": metrics.texel(rb, tile_sides),
        "matid": metrics.matid(rb, extra),
        "render_score": metrics.render_score(refs, renders),
        "class_metrics": {},
        "blender": rb.get("blender"),
    }
    if cls == "ucx-collisions":
        row["class_metrics"]["passages"] = PASSAGES_NOT_MEASURED.copy()
        row["class_metrics"]["ucx_fit"] = (
            {"reason": ucx_unmeasured, "model_to_ucx_max_m": None} if ucx_unmeasured
            else metrics.ucx_fit(rb, extra, sha256=fbx_sha256)
        )
    if cls == "windows-glazing":
        row["class_metrics"]["windows"] = metrics.windows_glazing(rb, extra)
    if cls == "ground-terrain":
        if ground_ref is None:
            raise metrics.MetricError("ground-terrain needs the benchmark reference (ground_ref)")
        offset, off_reason = metrics.placement_offset(output)
        row["class_metrics"]["ground"] = metrics.ground_terrain(
            rb, extra, ground_ref["rb"], ground_ref["extra"], offset, ground_ref["offset"],
            sha256=fbx_sha256, ref_sha256=ground_ref.get("sha256"),
            offset_reason=off_reason, ref_reason=ground_ref["reason"])
    if cls == "building-body":
        row["class_metrics"]["body"] = metrics.building_body(rb, source_rb)
    row["measure_time_s"] = measure_s
    return row


def append_not_measured(results: Path, *, benchmark: str, variant: str, reason, drawing_reason: str,
                        cls: str = "building-body") -> int:
    """Append a drawing row with null metrics. A reason that does not name the cause writes nothing.

    The cause has to start with ``not measured:`` and have text after the colon. This never deletes
    ``results`` or any other file; a bad reason raises before ``append_row``.
    """
    if (not isinstance(reason, str) or not reason.startswith("not measured:")
            or not reason[len("not measured:"):].strip()):
        raise ValueError(f"not measured reason must start with 'not measured:' and name the cause, got {reason!r}")
    if not isinstance(drawing_reason, str) or not drawing_reason.strip():
        raise ValueError("drawing_reason is empty")
    if not isinstance(benchmark, str) or not benchmark.strip() or not isinstance(variant, str) or not variant.strip():
        raise ValueError(f"benchmark and variant must be named, got {benchmark!r} / {variant!r}")
    why = reason.strip()
    row = {
        "schema": metrics.SCHEMA, "class": cls, "variant": variant.strip(), "benchmark": benchmark.strip(),
        "synthetic": False, "drawing_reason": drawing_reason.strip(), "not_measured": why,
        "triangles": {"model": None, "ucx": None}, "wall_time_s": None, "wall_time_reason": why,
        "class_metrics": {"body": {"deviation_max_m": None, "deviation_p95_m": None,
                                   "closed_components": None, "components": None, "deviation_reason": why}},
    }
    return append_row(results, row)


def append_row(results: Path, row: dict) -> int:
    """Append by publishing old + row through an exclusive unique temp (safe_write.publish_text); returns the
    1-based row number (= RESULTS.md row id). A pre-existing file of any other name is never touched."""
    check_target(results)
    old = results.read_text(encoding="utf-8") if results.exists() else ""
    if old and not old.endswith("\n"):
        raise metrics.MetricError(f"{results} does not end with a newline (partial write?)")
    lines = [ln for ln in old.splitlines() if ln.strip()]
    row = {"row": f"R{len(lines) + 1}", **row}
    publish_text(results, old + json.dumps(row, ensure_ascii=False, sort_keys=False) + "\n")
    return len(lines) + 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("output", type=Path)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--class", dest="cls", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--variant-report", type=Path)
    ap.add_argument("--wall-time-s", type=float)
    ap.add_argument("--render", action="append")
    ap.add_argument("--results", type=Path)
    ap.add_argument("--benchmarks", type=Path, default=BENCHMARKS)
    ap.add_argument("--readback", type=Path, help="reuse a fbx_readback.py JSON of this output (tests)")
    ap.add_argument("--extra", type=Path, help="reuse an extra_readback_blender.py JSON of this output (tests)")
    ap.add_argument("--reference-readback", type=Path, help="ground-terrain: reuse a readback JSON of the reference")
    ap.add_argument("--reference-extra", type=Path, help="ground-terrain: reuse an extra readback JSON of the reference")
    ap.add_argument("--source-readback", type=Path,
                    help="reuse a fbx_readback.py JSON of the benchmark source (building-body deviation; tests)")
    ap.add_argument("--synthetic", metavar="REASON",
                    help="mark the row synthetic with this reason (building-body mesh contours, [D187])")
    ap.add_argument("--drawing", metavar="REASON",
                    help="mark the row drawing-backed (synthetic false) with this reason")
    a = ap.parse_args(argv)
    try:
        if not a.output.is_file():
            raise Refused(f"no output file {a.output}")
        bench = load_benchmark(a.benchmarks, a.bench, a.cls)
        results = a.results or ROOT / "docs" / "methods" / a.cls / "results.jsonl"
        inputs = [a.output, a.benchmarks] + [p for p in (a.variant_report, a.readback, a.extra, a.source_readback) if p]
        inputs += [Path(bench["source"][k]) for k in ("local_path", "fbx_local_path") if bench["source"].get(k)]
        renders = parse_renders(a.render)
        inputs += list(renders.values())
        inputs += [Path(r["local_path"]) for r in (bench.get("reference_pictures") or {}).values()]
        if a.cls == "ground-terrain":
            ref = Path(bench["source"]["local_path"])
            inputs += [ref, Path(str(ref) + ".placement.json"), Path(str(a.output) + ".placement.json")]
            inputs += [p for p in (a.reference_readback, a.reference_extra) if p]
        elif a.reference_readback or a.reference_extra:
            raise Refused("--reference-readback / --reference-extra apply to ground-terrain only")
        refuse_aliases([results], inputs)
        check_target(results)
        wall = wall_time(a.variant_report, a.wall_time_s)
        built_from = variant_input(a.variant_report)
        methods_only = methods_only_block(a.variant_report, a.variant)
        synthetic = None if a.synthetic is None else a.synthetic.strip()
        drawing = None if a.drawing is None else a.drawing.strip()
        if a.synthetic is not None and not synthetic:
            raise Refused("--synthetic needs a non-blank reason")
        if a.drawing is not None and not drawing:
            raise Refused("--drawing needs a non-blank reason")
        if synthetic and drawing:
            raise Refused("a row cannot be both --synthetic and --drawing")
        if a.cls == "building-body" and not synthetic and not drawing:
            raise Refused("building-body rows must be marked --synthetic REASON or --drawing REASON")
    except (Refused, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"RUN_VARIANT refused: {exc}", file=sys.stderr)
        return 4
    try:
        t0 = time.perf_counter()
        refs = references(bench)
        with tempfile.TemporaryDirectory(prefix="methods_") as tmp:
            fbx = fbx_from(a.output, Path(tmp))
            fbx_sha = sha256(fbx)  # bind Ground and UCX readbacks to the measured FBX
            if a.readback:
                rb = json.loads(a.readback.read_text(encoding="utf-8"))
            else:
                from twinqa.scene import readback

                rb = readback(fbx)
                rb["source_sha256"] = fbx_sha  # computed from this file in this run
            extra = json.loads(a.extra.read_text(encoding="utf-8")) if a.extra else (
                None if a.readback else run_extra(fbx, Path(tmp)))
            sides = metrics.package_tile_sides(tmp) if a.output.suffix.lower() == ".zip" else None
            gref = ground_reference(bench, a.reference_readback, a.reference_extra, Path(tmp)) \
                if a.cls == "ground-terrain" else None
            src_rb = None
            if a.cls == "building-body":
                src_rb = (json.loads(a.source_readback.read_text(encoding="utf-8")) if a.source_readback
                          else source_readback(bench))
            row = build_row(rb=rb, extra=extra, output=a.output, bench=bench, cls=a.cls, variant=a.variant,
                            wall=wall, renders=renders, refs=refs, tile_sides=sides, ground_ref=gref,
                            source_rb=src_rb, fbx_sha256=fbx_sha)
            if a.cls == "ucx-collisions" and sha256(fbx) != fbx_sha:
                raise metrics.MetricError(f"{fbx.name}: FBX changed during readback or measurement")
        if built_from is not None:
            row["input"] = built_from
        if a.cls == "ucx-collisions" and a.variant_report is not None:
            report = json.loads(a.variant_report.read_text(encoding="utf-8"))
            self_report = {}
            seat = report.get("seat")
            if a.variant == "section-boxes" and seat in ("wall", "none"):
                self_report["seat"] = seat
            if (seat_report := report.get("seat_report")) is not None:
                self_report["seat_report"] = seat_report
            if self_report:
                row["builder_self_report"] = self_report
        if methods_only is not None:
            row["methods_only"] = methods_only
        row["measure_time_s"] = round(time.perf_counter() - t0, 3)
        row["measured_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        row["git_commit"] = git_head()
        if synthetic:
            row["synthetic"], row["synthetic_reason"] = True, synthetic
        elif drawing:
            row["synthetic"], row["drawing_reason"] = False, drawing
        n = append_row(results, row)
    except (metrics.MetricError, OSError, RuntimeError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"RUN_VARIANT error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print(f"RUN_VARIANT R{n} {a.cls} {a.variant} {a.bench} -> {results}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
