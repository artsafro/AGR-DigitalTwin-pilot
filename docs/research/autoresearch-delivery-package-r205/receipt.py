"""Round 205 receipt: scoped failing V001-V007 counts (official vs OBSERVE V006-bytes overlay) + hashes.

Usage: uv run --offline --locked python docs/research/autoresearch-delivery-package-r205/receipt.py OUT RECEIPT
"""
from __future__ import annotations

import hashlib
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import FIXTURES, SCOPE  # noqa: E402


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    out, dst = Path(sys.argv[1]), Path(sys.argv[2])
    rb = json.loads((out / "readback.json").read_text(encoding="utf-8"))
    rec = {"card": "t_ebe6b7bc", "round": 205, "scope": SCOPE, "fixtures": {}, "files": {}}
    for fid, (src, want) in FIXTURES.items():
        byte_fail = sum(len(v["byte_rule_fail"]) for k, v in rb.items() if k.startswith(fid + "/"))
        runs = []
        for r in (1, 2, 3):
            rep = json.loads((out / f"official_{fid}_r{r}.json").read_text(encoding="utf-8"))
            if rep["target_sha256"] != want:
                raise SystemExit(f"{fid} r{r}: report target {rep['target_sha256']} != pinned")
            st = {s["id"]: s["status"] for s in rep["stages"]}
            v6 = [(f["status"], f["name"]) for s in rep["stages"] if s["id"] == "V006" for f in s.get("findings", [])]
            official = sorted(k for k in SCOPE if st.get(k) == "fail")
            overlay = sorted(set(official) | ({"V006"} if byte_fail else set()))
            runs.append({"wall_s": rep["_r205"]["wall_s"], "statuses": {k: st.get(k, "absent") for k in SCOPE},
                         "official_fail": official, "overlay_fail": overlay, "v006_findings": v6})
        rec["fixtures"][fid] = {
            "zip": src, "zip_sha256": want, "byte_rule_fail_images": byte_fail,
            "official_count_median": statistics.median(len(r["official_fail"]) for r in runs),
            "overlay_count_median": statistics.median(len(r["overlay_fail"]) for r in runs),
            "official_wall_s": [r["wall_s"] for r in runs],
            "deterministic_statuses": all(r["statuses"] == runs[0]["statuses"] for r in runs),
            "runs": runs,
            "extraction": {k.split("/", 1)[1]: {kk: v[kk] for kk in ("extracted", "parity_readback", "parity_detail")}
                           | ({"parity_tex_dir": v["parity_tex_dir"]} if "parity_tex_dir" in v else {})
                           for k, v in rb.items() if k.startswith(fid + "/")},
        }
    fixes = [json.loads((out / f"fix_r{r}.json").read_text(encoding="utf-8"))["images"] for r in (1, 2, 3)]
    rec["fix_W"] = {n: {k: v.get(k) for k in ("bytes_in", "lossless_bytes", "encoding", "colours", "rmse",
                                              "max_channel_error", "out_bytes", "out_sha256", "out_color_type",
                                              "changed_pixel_fraction", "pixel_identical", "out_byte_rule",
                                              "pillow_optimize_bytes", "distinct_colours")}
                    | {"deterministic_3": all(f[n]["out_sha256"] == v["out_sha256"] for f in fixes)}
                    for n, v in fixes[0].items()}
    lossless = sum(1 for v in rec["fix_W"].values() if v["pixel_identical"])
    rec["fix_W_summary"] = {"images_over_limit": len(rec["fix_W"]), "pixel_identical_fix": lossless,
                            "lossy_only": len(rec["fix_W"]) - lossless}
    rec["perturb"] = json.loads((out / "perturb.json").read_text(encoding="utf-8"))
    for p in sorted(out.glob("*.json")) + sorted(out.glob("*.log")):
        rec["files"][p.name] = sha(p)
    dst.write_text(json.dumps(rec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    for fid, v in rec["fixtures"].items():
        print(fid, "official", v["official_count_median"], "overlay", v["overlay_count_median"],
              "byte fails", v["byte_rule_fail_images"], "det", v["deterministic_statuses"])
    print("fix", rec["fix_W_summary"], "receipt", sha(dst))


if __name__ == "__main__":
    main()
