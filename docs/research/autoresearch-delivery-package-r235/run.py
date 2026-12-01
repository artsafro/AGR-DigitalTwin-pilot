"""R235 replay: official `agr validate` x3 on the Moskovsky site NPM v001 copy + stage/finding ledger.

usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r235/run.py ZIP OUT_DIR [--reuse]

ZIP must hash to PINNED (the Drive original is never opened for writing; copy it first).
--reuse summarises existing OUT_DIR/base{1,2,3}.json instead of running the validator.
"""
from __future__ import annotations

import hashlib
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

PINNED = "ca5b21281d4bdec791695c9d28fd4813dff71793de600b5545aa1f92cdcff14d"
SCOPE = [f"V{n:03d}" for n in range(1, 11)]  # card: V001-V010; stages absent from the npm report are listed, not counted
# Blocker class per non-pass finding (frozen before the series; evidence in the .md):
BLOCKER = {
    ("V001", "FBX count"): "blocked: no source (no OKS FBX for this site job; passport open question)",
    ("V001", "build manifest"): "shared step exists (agr build-manifest build); not measured this round",
    ("V003", "ground footprint coverage"): "blocked: no source (no OKS footprint/area for the school)",
    ("V003", "ground footprint hole coverage"): "decision: ground_site_v003 unhatched.reason 'no hole, cap = Paving' vs hole check",
    ("V003", "ground skirt depth"): "geometry: markings in SM_Ground (R213/R215 refuted fixes)",
    ("V003", "master quads"): "blocked: no Ground quad work FBX for the merged site FBX",
    ("V004", "MAF dimensions vs specification"): "blocked: no package CLI path for maf_sizes (#1716); GroundEl merged",
    ("V006", "UV atlas padding"): "tool scope: npm_atlas.json = one atlas image; site FBX has tiled Ground maps",
}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def summarise(report: dict) -> dict:
    stages = {s["id"]: s for s in report["stages"]}
    vector = {sid: (stages[sid]["status"] if sid in stages else "absent") for sid in SCOPE}
    non_pass = [sid for sid, st in vector.items() if st not in ("pass", "absent")]
    findings = []
    for sid in SCOPE:
        for f in stages.get(sid, {}).get("findings", []):
            if f["status"] != "pass":
                findings.append({"stage": sid, "name": f["name"], "status": f["status"],
                                 "class": BLOCKER.get((sid, f["name"]), "in-scope defect (fixable geometry/data)")})
    return {"target_sha256": report["target_sha256"], "code_commit": report.get("code_commit"),
            "standards_sha256": report.get("standards_sha256"), "passed": report["passed"],
            "vector": vector, "non_pass_count": len(non_pass), "non_pass": non_pass, "findings": findings}


def main(argv: list[str]) -> int:
    zip_path, out = Path(argv[0]), Path(argv[1])
    reuse = "--reuse" in argv
    out.mkdir(parents=True, exist_ok=True)
    if sha(zip_path) != PINNED:
        print(f"input hash mismatch: {zip_path}", file=sys.stderr)
        return 2
    walls = {}
    for i in (1, 2, 3):
        rep = out / f"base{i}.json"
        if not reuse:
            if rep.exists():
                print(f"refusing to overwrite {rep}", file=sys.stderr)
                return 2
            t0 = time.perf_counter()
            with rep.open("w", encoding="utf-8") as fh:
                subprocess.run(["uv", "run", "--offline", "--locked", "agr", "validate", str(zip_path),
                                "--scene", "--profile", "npm", "--json"], stdout=fh, check=False)
            walls[i] = round(time.perf_counter() - t0, 3)
    runs = [summarise(json.loads((out / f"base{i}.json").read_text(encoding="utf-8"))) for i in (1, 2, 3)]
    counts = [r["non_pass_count"] for r in runs]
    receipt = {
        "input_sha256": PINNED,
        "reports_sha256": {f"base{i}.json": sha(out / f"base{i}.json") for i in (1, 2, 3)},
        "walls_s": walls or "reused",
        "counts": counts, "median": statistics.median(counts), "spread": [min(counts), max(counts)],
        "identical_vectors": all(r["vector"] == runs[0]["vector"] for r in runs),
        "identical_findings": all(r["findings"] == runs[0]["findings"] for r in runs),
        "run1": runs[0],
    }
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: receipt[k] for k in ("counts", "median", "spread", "identical_vectors",
                                              "identical_findings")}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
