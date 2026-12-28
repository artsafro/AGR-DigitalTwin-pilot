"""Pattern: new-case. Read-only diagnostic for shared UV edges in a Blender structural readback."""

import argparse
import json
import math
import sys
from pathlib import Path

from dt_ai.core.io import digest, file_sha256, read_diagnostic_json
from dt_ai.geometry.uv_phase import phase_report


def main(argv):
    parser = argparse.ArgumentParser(prog="agr uv-phase", description=__doc__)
    parser.add_argument("readback", type=Path)
    parser.add_argument("mesh")
    parser.add_argument("tex_px", type=int)
    parser.add_argument("--period", type=float, nargs=2, metavar=("U", "V"))
    parser.add_argument("--seam", type=int, nargs=2, action="append", default=[], metavar=("A", "B"))
    parser.add_argument("--tolerance-px", type=float, default=0.5)
    args = parser.parse_args(argv)
    try:
        payload = args.readback.read_bytes()
        sha = digest(payload)
        data = read_diagnostic_json(payload, args.readback.name)
        del payload
        if data["readback_ok"] is not True:
            raise ValueError("unsuccessful FBX readback")
        matches = [m for m in data["meshes"] if m["name"] == args.mesh]
        if len(matches) != 1 or type(matches[0]["uv_channels"]) is not int or matches[0]["uv_channels"] != 1:
            raise ValueError("expected one matching mesh with one UV channel")
        geo = matches[0]["face_geometry"]
        vertices = geo["vertices"]
        if not isinstance(vertices, list) or any(
            not isinstance(p, list)
            or len(p) != 3
            or not all(type(v) in (int, float) and math.isfinite(v) for v in p)
            for p in vertices
        ):
            raise ValueError("expected finite vertex triples")
        faces = geo["polygons"]
        if len(faces) != matches[0].get("polygons", len(faces)) or len(vertices) != matches[0].get(
            "vertices", len(vertices)
        ):
            raise ValueError("incomplete mesh data")
        if any(type(i) != int or not 0 <= i < len(geo["vertices"]) for face in faces for i in face):
            raise ValueError("invalid readback indices")
        materials = geo["polygon_material"]
        if not isinstance(materials, list):
            raise ValueError("expected polygon materials")
        report = phase_report(
            faces,
            geo["polygon_uv"],
            args.tex_px,
            materials=materials,
            seams=args.seam,
            period=args.period,
            tolerance_px=args.tolerance_px,
        )
        if file_sha256(args.readback) != sha:
            raise ValueError("readback changed during inspection")
        report.update(
            readback_sha256=sha,
            mesh=args.mesh,
            tex_px=args.tex_px,
            period=args.period,
            tolerance_px=args.tolerance_px,
            seams=args.seam,
            delivery_passed=False,
        )
        print(json.dumps(report, allow_nan=False))
        return 0 if report["status"] == "pass" else 1
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
        print(f"uv-phase: {exc}", file=sys.stderr)
        return 2
