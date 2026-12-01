"""Calibration of the de-biased reference judge (#2143) on facades with a known answer. OBSERVE only.

new-case: tools/qa/form_check/calibrate_reference.py - #2143 calibration of the judge.py reference protocol on
accepted vs rejected facade versions (render from the slide camera vs the slide crop).

Config JSON (versioned, no customer files in git; every path is local evidence):
  {"judge": "codex", "objects": {"<id>": {"builder": "<model>", "facades": {"<name>": {"reference": PNG,
     "accepted": PNG, "rejected": {"<label>": PNG, ...}}}}}}
Every facade gives one judge item per image (accepted + each rejected) against the SAME reference, and one ranked
pair per rejected image. Calibration passes only when every pair ranks the rejected image below the accepted one
(an abstain is not a pass). Writes <out>/calls/*.json (raw calls), <out>/calibration.json and <out>/calibration.md.

Slide-camera crops (TEC26): `crop_tec26` reuses jobs/TEC26-OKS/scripts/compare_facades.panel_slide/panel_render -
the same px/m, ±0.000 on one height, the slide's own scale - so the render is seen from the slide camera.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge  # noqa: E402


def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    objs = cfg.get("objects")
    if not isinstance(objs, dict) or not objs:
        raise judge.JudgeError("config has no objects")
    for oid, o in objs.items():
        judge.check_independent(cfg.get("judge"), o.get("builder"))
        if not o.get("facades"):
            raise judge.JudgeError(f"{oid}: no facades")
        for fname, f in o["facades"].items():
            if not f.get("reference"):
                raise judge.JudgeError(f"{oid}/{fname}: reference image required")
            if not f.get("accepted") or not isinstance(f.get("rejected"), dict) or not f["rejected"]:
                raise judge.JudgeError(f"{oid}/{fname}: needs one accepted and at least one rejected image")
    return cfg


def items_and_pairs(cfg):
    items, pairs = [], []
    for oid, o in cfg["objects"].items():
        for fname, f in o["facades"].items():
            base = f"{oid}/{fname}"
            items.append({"id": f"{base}/accepted", "reference": f["reference"], "candidate": f["accepted"]})
            for lab, png in f["rejected"].items():
                items.append({"id": f"{base}/rejected:{lab}", "reference": f["reference"], "candidate": png})
                pairs.append({"object": oid, "facade": fname, "rejected": lab, "kind": f.get("kind", {}).get(lab, "real"),
                              "accepted_item": f"{base}/accepted", "rejected_item": f"{base}/rejected:{lab}"})
    return items, pairs


def check_out(out, cfg):
    r = Path(out).resolve()
    for o in cfg["objects"].values():
        for f in o["facades"].values():
            for p in (f["reference"], f["accepted"], *f["rejected"].values()):
                p = Path(p).resolve()
                if r == p or r in p.parents or p.parent == r:
                    raise judge.JudgeError(f"output {out} overlaps input {p}")
    if r.exists() and any(r.iterdir()):
        raise judge.JudgeError(f"output {out} is not empty; use a new versioned folder")


def table(pairs, cells, records):
    rows = ["| object | facade | rejected (kind) | accepted verdict/score | rejected verdict/score | outcome |",
            "|---|---|---|---|---|---|"]
    fmt = lambda c: f"{c['verdict']} / {c['score']:.1f}" if isinstance(c, dict) else c  # noqa: E731
    for p in pairs:
        rows.append(f"| {p['object']} | {p['facade']} | {p['rejected']} ({p['kind']}) | "
                    f"{fmt(cells[p['accepted_item']])} | {fmt(cells[p['rejected_item']])} | {p['outcome']} |")
    return "\n".join(rows)


def run(cfg_path, out, workers=4):
    cfg = load_config(cfg_path)
    check_out(out, cfg)
    builders = {o["builder"] for o in cfg["objects"].values()}
    items, pairs = items_and_pairs(cfg)
    jl = []
    for b in sorted(builders):
        ids = {f"{oid}/" for oid, o in cfg["objects"].items() if o["builder"] == b}
        jl += judge.reference_jobs([i for i in items if any(i["id"].startswith(x) for x in ids)], cfg["judge"], b)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    recs = judge.run(jl, out / "calls", out / "scratch", workers=workers)
    cells = judge.aggregate_reference(recs)
    for p in pairs:
        p["outcome"] = judge.rank_pair(cells[p["accepted_item"]], cells[p["rejected_item"]])
    by_kind = {}
    for p in pairs:
        by_kind.setdefault(p["kind"], []).append(p["outcome"])
    item_abstain = sum(1 for c in cells.values() if not isinstance(c, dict))
    walls = [r["wall_s"] for r in recs]
    toks = [r["tokens"] for r in recs if r.get("tokens")]
    res = {"judge": cfg["judge"], "builders": sorted(builders), "calls": len(recs), "items": len(cells),
           "item_abstain_or_unmeasured": item_abstain,
           "images_per_call_max": max(len(j["imgs"]) for j in jl),
           "wall_s_per_call_mean": round(sum(walls) / len(walls), 1),
           "tokens_per_call_mean": round(sum(toks) / len(toks)) if toks else None,
           "tokens_measured_calls": len(toks),
           "cost_usd_per_call": None, "cost_note": "codex CLI reports tokens only, no USD (subscription lane)",
           "summary": {k: judge.calibration_summary(v) for k, v in by_kind.items()},
           "summary_all": judge.calibration_summary([p["outcome"] for p in pairs]),
           "cells": cells, "pairs": pairs}
    (out / "calibration.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# #2143 reference-judge calibration (judge {cfg['judge']}, builders {sorted(builders)})", "",
          table(pairs, cells, recs), "", "| kind | pairs | correct | wrong | abstain | accuracy (decided) | "
          "abstain rate | passed |", "|---|---|---|---|---|---|---|---|"]
    for k, s in {**res["summary"], "ALL": res["summary_all"]}.items():
        acc = "n/a" if s["accuracy_decided"] is None else f"{s['accuracy_decided']:.2f}"
        md.append(f"| {k} | {s['pairs']} | {s['correct']} | {s['wrong']} | {s['abstain']} | {acc} | "
                  f"{s['abstain_rate']:.2f} | {s['passed']} |")
    md += ["", f"calls {res['calls']}, max images per call {res['images_per_call_max']}, mean wall "
               f"{res['wall_s_per_call_mean']} s/call, mean tokens {res['tokens_per_call_mean']}/call "
               f"({res['tokens_measured_calls']} calls measured); USD: {res['cost_note']}"]
    (out / "calibration.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return res


def crop_tec26(job_scripts, spec_path, sheet_path, slide_png, slide_box, renders_dir, facade, ground_m, out_dir,
               pxm=200.0):
    """Slide crop + VPM render crop of one TEC26 facade from the slide camera (compare_facades panels)."""
    sys.path.insert(0, str(job_scripts))
    import numpy as np
    from PIL import Image
    import compare_facades as cf  # noqa: E402
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    sheet = json.loads(Path(sheet_path).read_text(encoding="utf-8"))
    meta = json.loads((Path(renders_dir) / "renders.json").read_text(encoding="utf-8"))
    f, key = sheet["facades"][facade], spec["facades"][facade]["normal"]
    view = meta["vpm"]["views"][cf.VIEW[key]]
    axis = 1 if key in ("+x", "-x") else 0
    lo, hi = meta["vpm"]["bbox"][0][axis], meta["vpm"]["bbox"][1][axis]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    slide = np.asarray(Image.open(slide_png).convert("RGB"))
    ref = out_dir / f"slide_{cf.VIEW[key]}.png"
    if not ref.exists():
        cf.panel_slide(slide, tuple(slide_box), f, pxm).save(ref)
    cand = out_dir / f"vpm_{cf.VIEW[key]}.png"
    cf.panel_render(str(Path(renders_dir) / view["png"]), view, key, lo, hi, pxm, ground_m).save(cand)
    return ref, cand


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    try:
        res = run(a.config, a.out, a.workers)
    except judge.JudgeError as e:
        print(f"error: {e}")
        return 2
    print(json.dumps({"summary": res["summary"], "all": res["summary_all"]}, indent=1))
    return 0 if res["summary_all"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
