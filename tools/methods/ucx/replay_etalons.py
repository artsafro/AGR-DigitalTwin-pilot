"""Pattern: new-case: replay frozen R241 delivered FBXs through the UCX methods scorer (#2204).

Stage the inputs using the R241 replay. This command reads that bundle without changing it,
uses three fresh Blender readbacks per case, and writes one new JSON receipt after completion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/methods"))

from methods_metrics import ucx_check  # noqa: E402
from twinqa.profiles import load_profiles  # noqa: E402
from twinqa.scene import find_blender, readback  # noqa: E402

# R241 (PR #2199): five cases in the denominator; all other cases are controls/supplementary.
ETALONS = {
    "skolkovo": "aec28a9bb8b075fd7895f97ee38a9879407a9cf695f4cf6717ed570a8c4f8014",
    "mashi": "52d16fb84a89b353c9eb5f459972a43380c70264839fb4ef02a6a1e08e5aabfd",
    "kpp1_v005": "20f64ed4d5dc5d34ac2a146a8c3bf860747b29b347b567539bbab5cb4f308398",
    "ac08_v010": "ca4715a446db660d2c82766d4be8547fac954c4fab1363ef171bde4b99a4277b",
    "tow02_v005": "ff8994dc4b7c05560eedd2b5af0827c03a919ba513b71ef8f60d2788fe28080a",
}
FIXED = {**ETALONS,
         "kpp1_v007": "5b0869a1f989fe9cfc98fb8c89c874f097b42fb7bd3571138a73700941bf6238",
         "K2_tow02_section_boxes": "08c51a3b31110a5aab68f7f0232461ae126fc4c769c7b3bae3022f4dc8cd01f7"}
CASES = (*FIXED, "K0_ac08_null_reexport", "K1_ac08_open_face")
BAD_CONTROLS = {"tow02_v005": "UCX present", "K1_ac08_open_face": "UCX shape",
                "K2_tow02_section_boxes": "UCX triangle budget"}


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="R241 output directory (receipt.json and in/)")
    parser.add_argument("out", type=Path, help="new receipt path outside the input bundle")
    args = parser.parse_args(argv)
    try:
        bundle = args.bundle.resolve(strict=True)
        out = args.out.resolve()
        if out.is_relative_to(bundle) or args.out.exists():
            raise ValueError("output must be a new path outside the input bundle")
        base_path = bundle / "receipt.json"
        base_hash = sha(base_path)
        base = json.loads(base_path.read_bytes())
        if set(base["runs"]) != set(CASES) or set(base["inputs"]) != set(CASES):
            raise ValueError("baseline case inventory differs from R241")
        pins = {cid: base["inputs"][cid]["sha256"] for cid in CASES}
        if any(pins[cid] != digest for cid, digest in FIXED.items()):
            raise ValueError("baseline source pin differs from R241")
        for cid in FIXED:
            source = base["inputs"][cid]
            if source["copy_sha256"] != pins[cid] or source["source_sha256_after"] != pins[cid]:
                raise ValueError(f"{cid}: baseline source/copy parity missing")
        paths = {}
        before = {}
        input_ids = set()
        for cid in CASES:
            files = list((bundle / "in" / cid).glob("*.fbx"))
            if len(files) != 1 or not files[0].resolve().is_relative_to(bundle):
                raise ValueError(f"{cid}: expected one in-bundle FBX")
            path = files[0]
            stat = path.stat()
            identity = (stat.st_dev, stat.st_ino)
            if identity in input_ids or sha(path) != pins[cid]:
                raise ValueError(f"{cid}: duplicate input or digest mismatch")
            input_ids.add(identity)
            paths[cid] = path
            before[cid] = [r["as_is"] for r in base["runs"][cid]]
            if len(before[cid]) != 3 or any(s not in ("open", "pass", "fail") for s in before[cid]):
                raise ValueError(f"{cid}: incomplete baseline")
        blender = find_blender()
        profile = load_profiles().profile("vpm")
        def git_head():
            return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()

        head = git_head()
        after = {}
        blender_versions = set()
        for cid, path in paths.items():
            after[cid] = []
            for i in range(3):
                if sha(path) != pins[cid]:
                    raise ValueError(f"{cid} trial {i + 1}: digest changed before readback")
                rb = readback(path, blender)
                if (rb.get("readback_ok") is not True or sha(path) != pins[cid]
                        or ("source_sha256" in rb and rb["source_sha256"] != pins[cid])):
                    raise ValueError(f"{cid} trial {i + 1}: incomplete or stale readback: {rb.get('error')}")
                blender_versions.add(str(rb.get("blender")))
                # Structural readback does not emit a digest. Bind the exact file just observed,
                # as in run_variant, rather than expecting the separate UV readback envelope.
                row = ucx_check({**rb, "source_sha256": pins[cid]}, profile, etalon_id=cid, fbx_sha256=pins[cid])
                if row["status"] not in ("pass", "fail", "open"):
                    raise ValueError(f"{cid}: unsupported benchmark status")
                if cid in BAD_CONTROLS and (row["status"] != "fail" or row["checks"].get(BAD_CONTROLS[cid]) != "fail"):
                    raise ValueError(f"{cid}: known-bad control lost its failure")
                after[cid].append(row)
                print(cid, i + 1, row["status"], flush=True)
        if sha(base_path) != base_hash or any(sha(path) != pins[cid] for cid, path in paths.items()):
            raise ValueError("input changed during replay")
        if git_head() != head or len(blender_versions) != 1:
            raise ValueError("head or Blender version changed during replay")
        before_counts = [sum(before[c][i] != "pass" for c in ETALONS) for i in range(3)]
        after_counts = [sum(after[c][i]["status"] != "pass" for c in ETALONS) for i in range(3)]
        receipt = {"before_head": base["head"], "after_head": head, "baseline_receipt_sha256": base_hash,
                   "input_sha256": pins, "denominator": list(ETALONS), "blender": next(iter(blender_versions)),
                   "before": before, "after": after,
                   "non_pass": {"before": before_counts, "after": after_counts,
                                "before_median": statistics.median(before_counts),
                                "after_median": statistics.median(after_counts)}}
        # Exclusive create also protects aliases, stale output and competing writers.
        with out.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(receipt, stream, indent=2)
            stream.write("\n")
    except (OSError, TypeError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        print(f"UCX replay refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(receipt["non_pass"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
