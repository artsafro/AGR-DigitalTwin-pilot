"""R257b harness: Flora above-ground height vs the placement band, baseline parity and candidate C1 (OBSERVE).

Pure arithmetic on frozen JSON of the Vatutino NPM placement; no Blender, no writes outside --out.
Contract: docs/research/autoresearch-flora-visible-height.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from pathlib import Path

# Durable hash-identical copies of the t_5e2eb833 place-v004 / checks-v002 files (SHA256SUMS.txt beside them).
ROOT = Path("G:/Мой диск/AGR-evidence/257-flora-visible-height/inputs")
INPUTS = {
    "engine_report": ROOT / "engine_report.json",
    "facts": ROOT / "facts.json",
    "results": ROOT / "results.json",
    "checks": ROOT / "checks-v002-result.json",
}
SINK = 0.10       # [D095]/[D100], twinqa.flora SINK_M and engine SINK_M
TOL = 0.20        # [D099] BAND_TOL
JIT = 0.10        # [D100] SCALE_JITTER
MARGIN = 1e-4     # scene.BAND_MARGIN
EPS = 1e-6


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load():
    d = {k: json.loads(p.read_text(encoding="utf-8")) for k, p in INPUTS.items()}
    meta = d["results"]["variants"]["npm"]["meta"]
    flora = [i for i in d["engine_report"]["instances"] if i["kind"] == "flora"]
    return d, meta, flora


def species(d, meta):
    out = {}
    for lid, m in meta.items():
        if m.get("kind") != "flora":
            continue
        f = d["facts"][lid]
        hb = f["bbox_max"][2] - f["bbox_min"][2]
        out[lid] = {"band": tuple(m["h_m"]), "base": m["base_scale"], "H_baked": hb, "H_raw": hb / m["base_scale"],
                    "crown_baked": max(f["bbox_max"][0] - f["bbox_min"][0], f["bbox_max"][1] - f["bbox_min"][1]),
                    "range": tuple(d["engine_report"]["library"][lid]["scale_range"])}
    return out


def out_of_band(h, lo, hi):
    return not ((1 - TOL) * lo - EPS <= h <= (1 + TOL) * hi + EPS)


def candidate_c1(sp):
    """Sink-aware sizing: band applied to H*s - SINK. Returns (H_baked', (s_lo', s_hi'), base')."""
    lo, hi = sp["band"]
    blo, bhi = (1 - TOL) * lo, (1 + TOL) * hi
    hr_ = sp["H_raw"]
    vis = hr_ - SINK
    if vis < blo:
        base = (blo * (1 + MARGIN) + SINK) / hr_
    elif vis > bhi:
        base = (bhi * (1 - MARGIN) + SINK) / hr_
    else:
        base = 1.0
    hb = hr_ * base
    sched = min(max(hb - SINK, lo), hi)
    s_lo = max(1 - JIT, ((1 - TOL) * sched + SINK) / hb)
    s_hi = min(1 + JIT, ((1 + TOL) * sched + SINK) / hb)
    return hb, (min(s_lo, 1.0), max(s_hi, 1.0)), base


def heights(flora, spc, variant):
    rows = {}
    for inst in flora:
        sp = spc[inst["library_id"]]
        s = inst["scale"]
        if variant == "baseline":
            h_full = sp["H_baked"] * s
        else:
            hb, (nlo, nhi), _ = candidate_c1(sp)
            olo, ohi = sp["range"]
            u = 0.0 if ohi == olo else (s - olo) / (ohi - olo)
            h_full = hb * (nlo + (nhi - nlo) * u)
        rows.setdefault(inst["library_id"], []).append(h_full - SINK)
    return rows


def score(rows, spc):
    per, total, sched_out, mid_fail = {}, 0, 0, 0
    for lid, hs in sorted(rows.items()):
        lo, hi = spc[lid]["band"]
        mid = (lo + hi) / 2
        n_out = sum(out_of_band(h, lo, hi) for h in hs)
        per[lid] = {"n": len(hs), "out_D099_band": n_out, "band": [lo, hi],
                    "in_schedule_band": sum(lo - EPS <= h <= hi + EPS for h in hs),
                    "fail_mid_20pct": sum(abs(h / mid - 1) > TOL + 1e-9 for h in hs),
                    "h_min": round(min(hs), 4), "h_max": round(max(hs), 4)}
        total += n_out
        sched_out += len(hs) - per[lid]["in_schedule_band"]
        mid_fail += per[lid]["fail_mid_20pct"]
    return {"M": total, "outside_schedule_band": sched_out, "fail_mid_20pct": mid_fail, "species": per}


def parity(base_score, checks):
    bad = []
    for row in checks["flora_table"]:
        p = base_score["species"][row["library"]]
        if p["n"] != row["n"] or p["in_schedule_band"] != row["in_band"] \
                or abs(p["h_min"] - row["h_min"]) > 0.0015 or abs(p["h_max"] - row["h_max"]) > 0.0015:
            bad.append({"library": row["library"], "measured": row, "predicted": p})
    return {"rows": len(checks["flora_table"]), "mismatches": bad, "ok": not bad}


def controls(spc):
    lid = "Malus_niedzwetzkyana_NPM"
    lo, hi = spc[lid]["band"]
    cases = {"below_floor_-0.01": (0.8 * lo - 0.01, True), "above_ceiling_+0.01": (1.2 * hi + 0.01, True),
             "at_floor": (0.8 * lo, False), "at_ceiling": (1.2 * hi, False)}
    res = {k: {"h": h, "expected_flag": exp, "flagged": out_of_band(h, lo, hi)} for k, (h, exp) in cases.items()}
    return {"species": lid, "cases": res, "ok": all(v["flagged"] == v["expected_flag"] for v in res.values())}


def run_once(d, meta, flora):
    spc = species(d, meta)
    base = score(heights(flora, spc, "baseline"), spc)
    cand = score(heights(flora, spc, "c1"), spc)
    delta = {}
    for lid, sp in spc.items():
        hb, rng, b = candidate_c1(sp)
        delta[lid] = {"base_scale": [round(sp["base"], 6), round(b, 6)],
                      "scale_range": [[round(x, 6) for x in sp["range"]], [round(x, 6) for x in rng]],
                      "max_height_change_m": round(max(abs(a - c) for a, c in zip(
                          heights(flora, spc, "baseline")[lid], heights(flora, spc, "c1")[lid])), 4),
                      # crown vs the driver's reference (catalogue crown x base scale) deviates only by the jitter s
                      "crown_dev_vs_ref_max": [round(max(abs(x - 1) for x in sp["range"]), 4),
                                               round(max(abs(x - 1) for x in rng), 4)]}
    return {"baseline": base, "c1": cand, "per_species_change": delta,
            "parity": parity(base, d["checks"]), "controls": controls(spc)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--inputs-dir", help="hash-identical copy: <dir>/{engine_report,facts,results,checks-v002-result}.json")
    a = ap.parse_args()
    if a.inputs_dir:
        base = Path(a.inputs_dir)
        INPUTS.update(engine_report=base / "engine_report.json", facts=base / "facts.json",
                      results=base / "results.json", checks=base / "checks-v002-result.json")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=False)
    hashes = {k: sha(p) for k, p in INPUTS.items()}
    runs = []
    for _ in range(3):
        d, meta, flora = load()
        runs.append(run_once(d, meta, flora))
    mb = [r["baseline"]["M"] for r in runs]
    mc = [r["c1"]["M"] for r in runs]
    summary = {"inputs_sha256": hashes, "flora_instances": runs[0]["baseline"]["species"] and
               sum(v["n"] for v in runs[0]["baseline"]["species"].values()),
               "M_baseline": mb, "M_c1": mc, "median_baseline": statistics.median(mb),
               "median_c1": statistics.median(mc), "spread": [max(mb) - min(mb), max(mc) - min(mc)],
               "parity_ok": runs[0]["parity"]["ok"], "controls_ok": runs[0]["controls"]["ok"]}
    (out / "run.json").write_text(json.dumps(runs[0], indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "metric.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
