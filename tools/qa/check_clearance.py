"""Near-parallel face overlap check on a faces JSON or an FBX (via background Blender).

    py -3 tools/qa/check_clearance.py <faces.json | model.fbx> <report.json> [--profile vpm|npm] [--tolerance-m 0.005]

Exit 0 when neither pairs nor unmeasurable faces are found, 1 otherwise (measured pairs
still need classifying: deliberate embeds vs defects), 2 on input errors.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from twinqa.clearance import near_parallel_overlaps, summary  # noqa: E402
from twinqa.profiles import load_profiles  # noqa: E402
from dt_ai.core.blender_runner import run_blender  # noqa: E402

EXPORT_FACES = Path(__file__).resolve().parents[1] / "blender" / "export_faces.py"


def faces_from_fbx(fbx: Path) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "faces.json"
        return run_blender(EXPORT_FACES, [str(fbx), str(out)], output_json=out, timeout=900)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path)
    ap.add_argument("report", type=Path)
    ap.add_argument("--profile", choices=["npm", "vpm"], default="vpm")
    ap.add_argument("--tolerance-m", type=float, help="default: geometry.near_coplanar_spacing_m.min of the profile")
    args = ap.parse_args(argv)
    if not args.source.is_file():
        print(f"Error: {args.source} does not exist", file=sys.stderr)
        return 2
    if args.report.resolve() == args.source.resolve() or (
        args.report.exists() and args.report.samefile(args.source)
    ):
        print(f"Error: report aliases source: {args.report}", file=sys.stderr)
        return 2
    tol = args.tolerance_m or load_profiles().profile(args.profile)["geometry"]["near_coplanar_spacing_m"]["min"]
    faces = faces_from_fbx(args.source) if args.source.suffix.lower() == ".fbx" else json.loads(args.source.read_text(encoding="utf-8"))
    if not isinstance(faces, list) or not faces:
        print(f"Error: expected a nonempty list of faces from {args.source}", file=sys.stderr)
        return 2
    pairs, unmeasurable = [], []
    for record in near_parallel_overlaps(faces, tol):
        (unmeasurable if "face" in record else pairs).append(record)
    result = summary(pairs, tol, len(faces))
    if unmeasurable:
        result["unmeasurable_face_count"] = len(unmeasurable)
    report = {**result, "source": str(args.source), "pairs": pairs}
    if unmeasurable:
        report["unmeasurable_faces"] = unmeasurable
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 1 if pairs or unmeasurable else 0


if __name__ == "__main__":
    sys.exit(main())
