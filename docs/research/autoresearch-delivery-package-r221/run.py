"""R221 driver: inventory + frozen preflight predictions + official archive-level validation (OBSERVE).

  python run.py inventory OUT LIST   copy/hash fixtures, write OUT/predictions.json (freeze BEFORE validate)
  python run.py validate OUT         3 fresh official `agr validate --json` runs per arm -> OUT/runs.jsonl
  python run.py summarise OUT        OUT/result.json

LIST = text file of paths relative to G:/Мой диск/AGR-evidence. Originals are only read.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from preflight import NAME_FINDINGS, preflight  # noqa: E402

DRIVE = Path("G:/Мой диск/AGR-evidence")
SCORED = [f"V00{i}" for i in range(1, 8)]
ROUNDS = 3


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def profile_of(name: str) -> str:
    return "vpm" if name.startswith("SM_") else "npm"


def inventory(out: Path, listing: Path):
    fx = out / "fixtures"
    fx.mkdir(parents=True, exist_ok=True)
    seen, items = {}, []
    for rel in sorted(l.strip() for l in listing.read_text(encoding="utf-8").splitlines() if l.strip()):
        src = DRIVE / rel
        h = sha(src)
        key = (h, src.name)
        if key in seen:
            seen[key]["also"].append(rel)
            continue
        dst = fx / h[:12] / src.name
        dst.parent.mkdir(exist_ok=True)
        if not dst.exists():
            shutil.copyfile(src, dst)
        assert sha(dst) == h
        prof = profile_of(src.name)
        item = {"id": f"{h[:12]}/{src.name}", "rel": rel, "also": [], "sha256": h, "size": src.stat().st_size,
                "profile": prof, "pred": preflight(dst, prof)}
        seen[key] = item
        items.append(item)
    # Frozen perturbation rule: first clean VPM and first clean NPM by sha -> inject '-X' suffix.
    for prof in ("vpm", "npm"):
        clean = sorted((i for i in items if i["profile"] == prof and i["pred"]["class"] == "clean"),
                       key=lambda i: i["sha256"])
        if clean:
            clean[0]["inject"] = clean[0]["pred"]["stem"] + "-X"
    (out / "predictions.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(items), "fixtures;", {c: sum(i["pred"]["class"] == c for i in items) for c in ("clean", "candidate", "refuse")})


def arms(item):
    yield "orig", item["pred"]["stem"]
    if item["pred"]["class"] == "candidate":
        yield "canon", item["pred"]["canonical"]
    if item.get("inject"):
        yield "inject", item["inject"]
        yield "restore", item["pred"]["stem"]


def validate(out: Path):
    items = json.loads((out / "predictions.json").read_text(encoding="utf-8"))
    log = out / "runs.jsonl"
    done = set()
    if log.exists():
        done = {(r["id"], r["arm"], r["round"]) for r in map(json.loads, log.read_text(encoding="utf-8").splitlines())}
    t0 = time.time()
    for rnd in range(1, ROUNDS + 1):
        for item in items:
            src = out / "fixtures" / item["id"]
            for arm, stem in arms(item):
                if (item["id"], arm, rnd) in done:
                    continue
                d = out / "runs" / item["sha256"][:12] / f"{arm}-r{rnd}"
                if d.exists():
                    shutil.rmtree(d)
                d.mkdir(parents=True)
                z = d / f"{stem}.zip"
                os.link(src, z)  # same bytes, fresh dir, no sidecars
                t = time.time()
                p = subprocess.run(["uv", "run", "--offline", "--locked", "agr", "validate", str(z),
                                    "--profile", item["profile"], "--json"],
                                   cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
                (d / "stdout.json").write_text(p.stdout, encoding="utf-8")
                (d / "stderr.txt").write_text(p.stderr[-4000:], encoding="utf-8")
                rec = {"id": item["id"], "arm": arm, "round": rnd, "name": z.name, "rc": p.returncode,
                       "sec": round(time.time() - t, 3), "sha_after": sha(z)}
                with open(log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("validate wall", round(time.time() - t0, 1), "s")


def score(stdout: str, prof: str):
    d = json.loads(stdout)
    stages = {s["id"]: s for s in d["stages"]}
    failed = sorted(k for k in SCORED if k in stages and stages[k]["status"] == "fail")
    sig = [(s["id"], s["status"], sorted((f["name"], f["status"]) for f in s.get("findings", [])))
           for s in d["stages"]]
    # NPM "Ground FBX" is name-dependent only when a Ground FBX is present under another stem.
    name_fail = sum(1 for s in d["stages"] for f in s.get("findings", [])
                    if (s["id"], f["name"]) in NAME_FINDINGS[prof] and f["status"] == "fail"
                    and not (f["name"] == "Ground FBX" and "_Ground.fbx" not in str(f.get("observed"))))
    return failed, sig, name_fail


def summarise(out: Path):
    items = {i["id"]: i for i in json.loads((out / "predictions.json").read_text(encoding="utf-8"))}
    runs = [json.loads(l) for l in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    res = {}
    for r in runs:
        it = items[r["id"]]
        d = out / "runs" / it["sha256"][:12] / f"{r['arm']}-r{r['round']}"
        try:
            failed, sig, nf = score((d / "stdout.json").read_text(encoding="utf-8"), it["profile"])
        except Exception as e:  # crash / no JSON -> not measured
            failed, sig, nf = None, None, None
            r["error"] = repr(e)[:200]
        a = res.setdefault(it["id"], {}).setdefault(r["arm"], {"failed": [], "n": [], "name_fail": [], "sig": [],
                                                              "bytes_ok": [], "rc": [], "sec": []})
        a["failed"].append(failed)
        a["n"].append(None if failed is None else len(failed))
        a["name_fail"].append(nf)
        a["sig"].append(json.dumps(sig))
        a["bytes_ok"].append(r["sha_after"] == it["sha256"])
        a["rc"].append(r["rc"])
        a["sec"].append(r["sec"])
    table, conf = [], {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "refuse_fail": 0, "refuse_clean": 0, "not_measured": 0}
    for iid, arms_ in res.items():
        it = items[iid]
        row = {"id": iid, "class": it["pred"]["class"], "profile": it["profile"]}
        for arm, a in arms_.items():
            ns = [n for n in a["n"] if n is not None]
            row[arm] = {"n": a["n"], "median": statistics.median(ns) if len(ns) == ROUNDS else None,
                        "name_fail": a["name_fail"], "stable": len(set(a["sig"])) == 1,
                        "bytes_ok": all(a["bytes_ok"]), "failed": a["failed"][0], "sec": a["sec"]}
        o = row["orig"]
        if o["median"] is None:
            conf["not_measured"] += 1
        else:
            pos = statistics.median(x for x in o["name_fail"]) > 0
            c = it["pred"]["class"]
            if c == "candidate":
                conf["tp" if pos else "fp"] += 1
            elif c == "clean":
                conf["fn" if pos else "tn"] += 1
            else:
                conf["refuse_fail" if pos else "refuse_clean"] += 1
        if "canon" in row and row["canon"]["median"] is not None and o["median"] is not None:
            row["paired"] = [b - a for a, b in zip(o["n"], row["canon"]["n"])]
            row["new_fail_stages"] = sorted(set(row["canon"]["failed"]) - set(o["failed"]))
        if "inject" in row:
            row["inject_paired"] = [b - a for a, b in zip(o["n"], row["inject"]["n"])]
            row["restore_equals_orig"] = (row["restore"]["stable"] and res[iid]["restore"]["sig"][0] == res[iid]["orig"]["sig"][0])
        table.append(row)
    m_orig = sum(r["orig"]["median"] for r in table if r["orig"]["median"] is not None)
    m_canon = sum((r.get("canon") or r["orig"])["median"] for r in table if r["orig"]["median"] is not None)
    out_doc = {"fixtures": len(table), "confusion": conf, "M1_orig_sum": m_orig, "M1_canon_sum": m_canon,
               "runs": len(runs), "wall_sec": round(sum(r["sec"] for r in runs), 1), "table": table}
    (out / "result.json").write_text(json.dumps(out_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out_doc.items() if k != "table"}, ensure_ascii=False))


if __name__ == "__main__":
    cmd, out = sys.argv[1], Path(sys.argv[2])
    {"inventory": lambda: inventory(out, Path(sys.argv[3])), "validate": lambda: validate(out),
     "summarise": lambda: summarise(out)}[cmd]()
