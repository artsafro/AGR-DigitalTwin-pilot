"""new-case: #2252 smoothing autoresearch scorer - observe Max smoothing groups, score baselines and the rule.

Pure Python on the Max dump (tools/max/maf_smoothing_max.py -> meshes.jsonl):

  uv run python tools/research/smoothing_score.py observe MESHES.jsonl
  uv run python tools/research/smoothing_score.py score MESHES.jsonl --out DIR [--param k=v ...] [--split dev|holdout|all]

Instances are scored once (first name of the instance group). Split: sha256(name) % 4 == 0 -> HOLDOUT.
Truth = edges whose two faces share no Max smoothing bit (face group 0 = flat). Methods:
  angle30/45/60   Blender smooth by angle;
  maxauto45       Max auto smooth 45 equivalent: angle 45 hard set closed through smoothing groups
                  (hard edges inside one smooth region are lost, like Max);
  rule            dt_ai.geometry.smoothing_rule.classify_rule with the given parameters;
  member          dt_ai.geometry.smoothing_rule.classify_member (round 5, the tool default).
Reference smoothing from a merged NPM mesh (Artem's groundel_npm_v002, #2252 truth):
  uv run python tools/research/smoothing_score.py truthmap TRUTH.jsonl --objects OBJ.jsonl --out MAPPED.jsonl
  (TRUTH/OBJ from tools/blender/smoothing_truth_dump.py; rows carry truth_hard instead of sg.)
Metric per method: hard-edge precision / recall / F1, per-edge agreement, and curve_hard = hard edges the
method puts on truth-smooth edges sharper than 20 deg (curves that must stay smooth).
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from dt_ai.geometry import smoothing_rule as sr  # noqa: E402

CURVE_DEG = 20.0
CURVE_MAX_DEG = 50.0
VISIBLE_DEG = 1.0  # hard/smooth on a (near-)coplanar edge does not change shading: not scored, counted


def load(path):
    rows, seen = [], set()
    with Path(path).open(encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            for key in ("name", "verts", "faces"):
                if key not in row:
                    raise ValueError(f"{path}:{n}: record without {key!r}")
            if ("sg" in row) == ("truth_hard" in row):
                raise ValueError(f"{path}:{n}: record needs exactly one truth: 'sg' (Max groups) or 'truth_hard'")
            if "sg" in row and len(row["sg"]) != len(row["faces"]):
                raise ValueError(f"{path}:{n}: {row['name']}: {len(row['sg'])} groups for {len(row['faces'])} faces")
            key = (row.get("instances") or [row["name"]])[0]
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
    if not rows:
        raise ValueError(f"{path}: no meshes")
    return rows


def split_of(name):
    return "holdout" if int(hashlib.sha256(name.encode("utf-8")).hexdigest(), 16) % 4 == 0 else "dev"


def kind_of(sg):
    s = set(sg)
    if s == {0}:
        return "none (all 0)"
    if len(s) == 1:
        return "single group"
    return "varied"


def observe(rows):
    kinds = Counter(kind_of(r["sg"]) for r in rows)
    faces = sum(len(r["faces"]) for r in rows)
    groups = Counter(g for r in rows for g in r["sg"])
    per = []
    for r in rows:
        m = prepare(r)
        sharp = [e for e, a in m["angle"].items() if a > 80.0]
        leak = sum(1 for e in sharp if e not in m["truth"])
        frac = leak / len(sharp) if sharp else 0.0
        per.append({"name": r["name"], "faces": len(r["faces"]), "kind": kind_of(r["sg"]),
                    "groups": len(set(r["sg"])), "edges_over_80": len(sharp), "smooth_over_80": leak,
                    "default_like": kind_of(r["sg"]) != "varied" or frac > 0.2})
    return {"objects": len(rows), "faces": faces, "kinds": dict(kinds),
            "default_like_objects": sum(p["default_like"] for p in per),
            "groups_top": groups.most_common(10), "distinct_groups": len(groups), "per_object": per}


def truth_from_hard(raw_faces, keep, remap, manifold, raw_hard):
    """Welded manifold edges that are hard in a reference mesh: the raw edge is in raw_hard, or the two faces do
    not share that raw edge (vertices split = rendered hard)."""
    raw_hard = {sr.edge_key(*e) for e in raw_hard}
    out = set()
    for e, (i, j) in manifold.items():
        fi, fj = raw_faces[keep[i]], raw_faces[keep[j]]
        ej = set(sr.face_edges(fj))
        shared = [k for k in sr.face_edges(fi) if k in ej and sr.edge_key(remap[k[0]], remap[k[1]]) == e]
        if not shared or any(k in raw_hard for k in shared):
            out.add(e)
    return out


def _cell(p, q):
    return tuple(int(math.floor(c / q)) for c in p)


def map_truth(truth, objects, tol=0.002, instances=None):
    """Split one merged reference mesh (truth row: verts, faces, hard) into the objects it was merged from
    (object rows: name, world verts, faces). A truth face goes to the object holding all its vertex positions
    (within tol); several candidates -> the one whose face centroid is nearest; none -> dropped with the reason.
    Returns (rows with truth_hard in each row's own truth sub-mesh indices, report)."""
    q = tol
    vgrid = {}
    for oi, o in enumerate(objects):
        for v in o["verts"]:
            vgrid.setdefault(_cell(v, q), set()).add(oi)

    def owners(p):
        c = _cell(p, q)
        out = set()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    out |= vgrid.get((c[0] + dx, c[1] + dy, c[2] + dz), set())
        return out

    def centroid(vs, f):
        return [sum(vs[k][a] for k in f) / len(f) for a in range(3)]

    fgrid = {}
    for oi, o in enumerate(objects):
        for f in o["faces"]:
            fgrid.setdefault(_cell(centroid(o["verts"], f), q * 50), set()).add(oi)
    tv = truth["verts"]
    vown = [owners(p) for p in tv]
    assign = defaultdict(list)
    drops = Counter()
    ambiguous_resolved = 0
    for fi, f in enumerate(truth["faces"]):
        cand = set.intersection(*(vown[k] for k in f))
        if len(cand) > 1:
            c = _cell(centroid(tv, f), q * 50)
            near = cand & fgrid.get(c, set())
            ambiguous_resolved += 1
            cand = near if len(near) == 1 else cand
        if len(cand) != 1:
            drops["no object holds all vertices" if not cand else "several objects (overlap)"] += 1
            continue
        assign[next(iter(cand))].append(fi)
    hard = {sr.edge_key(*e) for e in truth["hard"]}
    rows = []
    for oi, o in enumerate(objects):
        fis = assign.get(oi, [])
        if not fis:
            drops["object without truth faces"] += 1
            continue
        vmap, verts, faces = {}, [], []
        for fi in fis:
            g = []
            for k in truth["faces"][fi]:
                if k not in vmap:
                    vmap[k] = len(verts)
                    verts.append(tv[k])
                g.append(vmap[k])
            faces.append(g)
        th = sorted({sr.edge_key(vmap[a], vmap[b]) for a, b in hard if a in vmap and b in vmap})
        inst = (instances or {}).get(o["name"]) or [o["name"]]
        rows.append({"name": o["name"], "instances": inst, "verts": verts, "faces": faces, "truth_hard": th,
                     "object_faces": len(o["faces"])})
    rep = {"truth_faces": len(truth["faces"]), "assigned_faces": sum(len(v) for v in assign.values()),
           "objects": len(objects), "objects_mapped": len(rows), "drops": dict(drops),
           "ambiguous_resolved": ambiguous_resolved, "tol_m": tol}
    return rows, rep


def prepare(row, weld=1e-5):
    raw_faces = [tuple(f) for f in row["faces"]]
    verts, faces, remap = sr.weld(row["verts"], raw_faces, weld)
    keep = [i for i, f in enumerate(faces) if len(f) >= 3]
    dropped_faces = len(faces) - len(keep)
    faces = [faces[i] for i in keep]
    manifold, dropped, normals = sr.topology(verts, faces)
    if "truth_hard" in row:
        truth = truth_from_hard(raw_faces, keep, remap, manifold, row["truth_hard"])
    else:
        truth = sr.hard_edges_from_groups([row["sg"][i] for i in keep], manifold)
    angle = {e: sr.dihedral(normals, pr) for e, pr in manifold.items()}
    return {"verts": verts, "faces": faces, "manifold": manifold, "truth": truth, "angle": angle,
            "dropped_edges": len(dropped), "dropped_faces": dropped_faces}


def predict(m, method, params):
    if method.endswith("_fbx"):  # what an FBX smoothing-group export keeps: open hard edges closed (round 3)
        hard = predict(m, method[:-4], params)
        return sr.close_hard_edges(m["faces"], hard, m["manifold"])[0]
    if method.startswith("angle"):
        return sr.classify_angle(m["verts"], m["faces"], float(method[5:]))[0]
    if method == "maxauto45":
        hard = sr.classify_angle(m["verts"], m["faces"], 45.0)[0]
        groups, _ = sr.smoothing_groups(m["faces"], hard, m["manifold"])
        return sr.hard_edges_from_groups(groups, m["manifold"])
    if method == "rule":
        return sr.classify_rule(m["verts"], m["faces"], params)[0]
    if method == "member":
        return sr.classify_member(m["verts"], m["faces"])[0]
    raise ValueError(f"unknown method {method!r}")


def score(rows, methods, params, split="dev", exclude=frozenset()):
    totals = {k: Counter() for k in methods}
    per_obj = []
    names = {r["name"] for r in rows}
    unknown = set(exclude) - names
    if unknown:
        raise ValueError(f"excluded objects not in the dump: {sorted(unknown)}")
    for row in rows:
        if row["name"] in exclude:
            per_obj.append({"name": row["name"], "skipped": "excluded (truth not deliberate)"})
            continue
        if split != "all" and split_of(row["name"]) != split:
            continue
        m = prepare(row, params.weld)
        if not m["manifold"]:
            per_obj.append({"name": row["name"], "skipped": "no manifold edges"})
            continue
        visible = {e for e in m["manifold"] if m["angle"][e] > VISIBLE_DEG}
        if not visible:
            per_obj.append({"name": row["name"], "skipped": f"no edge sharper than {VISIBLE_DEG} deg"})
            continue
        truth = m["truth"] & visible
        curve = {e for e in visible - truth if CURVE_DEG < m["angle"][e] <= CURVE_MAX_DEG}
        rec = {"name": row["name"], "edges": len(visible), "truth_hard": len(truth), "curve_edges": len(curve),
               "coplanar_ignored": len(m["manifold"]) - len(visible)}
        for k in methods:
            pred = predict(m, k, params) & visible
            met = sr.edge_metric(pred, truth, visible)
            met["curve_hard"] = len(pred & curve)
            rec[k] = {x: met[x] for x in ("tp", "fp", "fn", "f1", "curve_hard")}
            for x in ("edges", "tp", "fp", "fn", "curve_hard"):
                totals[k][x] += met[x]
            totals[k]["objects_exact"] += int(met["fp"] == 0 and met["fn"] == 0)
        per_obj.append(rec)
    table = {}
    for k, t in totals.items():
        tp, fp, fn = t["tp"], t["fp"], t["fn"]
        p = tp / (tp + fp) if tp + fp else 1.0
        r = tp / (tp + fn) if tp + fn else 1.0
        table[k] = {"precision": round(p, 4), "recall": round(r, 4),
                    "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
                    "agreement": round(1 - (fp + fn) / t["edges"], 4) if t["edges"] else None,
                    "curve_hard": t["curve_hard"], "objects_exact": t["objects_exact"], "fp": fp, "fn": fn}
    return {"split": split, "objects": sum(1 for o in per_obj if "skipped" not in o), "params": asdict(params),
            "table": table, "per_object": per_obj}


def sheet(rows, names, params, out_dir, title, truth_label="эталон (группы Max)", tool_method="member"):
    """Render truth | angle30 | tool for the named objects (one Blender process) and compose a PNG sheet with
    Russian captions; returns per-object pixel differences vs the truth render."""
    from PIL import Image, ImageChops, ImageDraw, ImageFont

    from dt_ai.core.blender_runner import run_blender

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=False)
    by_name = {r["name"]: r for r in rows}
    missing = [n for n in names if n not in by_name]
    if missing:
        raise ValueError(f"objects not in the dump: {missing}")
    labels = {"truth": truth_label, "angle30": "автосглаживание 30°", "rule": f"инструмент ({tool_method})"}
    spec = []
    for n in names:
        m = prepare(by_name[n], params.weld)
        sets = {"truth": sorted(m["truth"]), "angle30": sorted(predict(m, "angle30", params)),
                "rule": sorted(predict(m, tool_method, params))}
        spec.append({"name": n, "verts": m["verts"], "faces": m["faces"], "sets": sets})
    spec_path = out_dir / "render_spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    renders = out_dir / "renders"
    pngs = [renders / f"{i:03d}_{k}.png" for i in range(len(spec)) for k in labels]
    run_blender(ROOT / "tools" / "blender" / "smoothing_render.py", [spec_path, renders], outputs=pngs,
                timeout=1800, log_path=out_dir / "render.log")
    font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 15)
    cell, head = 320, 40
    img = Image.new("RGB", (cell * 3, head + len(spec) * (cell + 22)), "white")
    draw = ImageDraw.Draw(img)
    draw.text((8, 4), title, fill="black", font=font)
    for j, k in enumerate(labels):
        draw.text((j * cell + 8, 22), labels[k], fill="black", font=font)
    diffs = []
    for i, item in enumerate(spec):
        y = head + i * (cell + 22)
        base = Image.open(renders / f"{i:03d}_truth.png").convert("L")
        row = {"name": item["name"]}
        for j, k in enumerate(labels):
            im = Image.open(renders / f"{i:03d}_{k}.png").convert("RGB")
            img.paste(im, (j * cell, y + 22))
            hist = ImageChops.difference(base, im.convert("L")).histogram()
            changed = sum(hist[9:]) / max(1, sum(hist))
            row[k] = round(changed, 4)
            hard = len(item["sets"][k])
            draw.text((j * cell + 8, y + 3), f"{item['name'][:28]}  жёстких рёбер {hard}  Δ {changed:.1%}",
                      fill="black", font=font)
        diffs.append(row)
    img.save(out_dir / "sheet.png")
    return diffs


def _norm_midpoints(verts, edges):
    lo = [min(v[k] for v in verts) for k in range(3)]
    hi = [max(v[k] for v in verts) for k in range(3)]
    diag = max(1e-12, sum((hi[k] - lo[k]) ** 2 for k in range(3)) ** 0.5)
    out = set()
    for a, b in edges:
        out.add(tuple(round(((verts[a][k] + verts[b][k]) / 2 - lo[k]) / diag, 4) for k in range(3)))
    return out


def max_readback_check(blender_dump, max_dump):
    """Hard edges assigned in Blender vs hard edges Max derives from the imported FBX smoothing groups.
    Coordinates are compared bbox-normalised (Max may convert units/axes); every Blender object must exist."""
    want, nverts = {}, {}
    with Path(blender_dump).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                want[r["name"]] = {tuple(sorted(e)) for e in r["hard"]}
                nverts[r["name"]] = len(r["verts"])
    got = {}
    for row in load_all(max_dump):
        if nverts.get(row["name"]) != len(row["verts"]):
            got[row["name"]] = None  # vertex list changed: index comparison impossible, reported as an error
            continue
        m = prepare(row, weld=0)  # same vertex order as the FBX: compare raw index pairs
        got[row["name"]] = {e for e in m["truth"] if m["angle"][e] > VISIBLE_DEG}
    rows = []
    for name, w in want.items():
        g = got.get(name)
        if g is None:
            why = "missing in Max readback" if name not in got else "vertex count changed in Max"
            rows.append({"name": name, "equal": False, "error": why})
            continue
        rows.append({"name": name, "equal": g == w, "hard_blender": len(w), "hard_max": len(g),
                     "lost": len(w - g), "invented": len(g - w)})
    return rows


def load_all(path):
    """Every record (instances not collapsed) - for readback comparison."""
    rows = []
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    if not rows:
        raise ValueError(f"{path}: no meshes")
    return rows


def parse_params(pairs):
    kw = {}
    for pair in pairs or []:
        k, _, v = pair.partition("=")
        kw[k] = int(v) if k == "min_segments" else float(v)
    p = sr.RuleParams(**kw)
    p.validate()
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("observe", "score", "sheet", "maxcheck", "truthmap"))
    ap.add_argument("meshes")
    ap.add_argument("--max-dump", help="maxcheck: Max readback meshes.jsonl")
    ap.add_argument("--objects", help="truthmap: per-object world meshes (smoothing_truth_dump of the scene FBX)")
    ap.add_argument("--instances", help="truthmap: Max meshes.jsonl carrying the instance groups")
    ap.add_argument("--out")
    ap.add_argument("--names", help="sheet: comma-separated object names")
    ap.add_argument("--title", default="Сглаживание МАФ: эталон | автосглаживание 30° | инструмент")
    ap.add_argument("--truth-label", default="эталон (группы Max)")
    ap.add_argument("--split", default="dev", choices=("dev", "holdout", "all"))
    ap.add_argument("--methods", default="angle30,angle45,angle60,maxauto45,rule")
    ap.add_argument("--param", action="append")
    ap.add_argument("--exclude", help="score: comma-separated objects whose truth is not deliberate")
    a = ap.parse_args(argv)
    if a.cmd == "maxcheck":
        if not a.max_dump:
            raise SystemExit("maxcheck needs --max-dump")
        res = max_readback_check(a.meshes, a.max_dump)
        bad = [r for r in res if not r["equal"]]
        print(json.dumps({"objects": len(res), "equal": len(res) - len(bad), "bad": bad[:10]}, ensure_ascii=False))
        if a.out:
            Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
        return 1 if bad else 0
    if a.cmd == "truthmap":
        if not a.objects or not a.out:
            raise SystemExit("truthmap needs --objects OBJ.jsonl and --out MAPPED.jsonl")
        paths = {Path(p).resolve() for p in (a.meshes, a.objects, a.instances) if p}
        out = Path(a.out).resolve()
        if out in paths or out.exists():
            raise SystemExit(f"refusing output {out}: it exists or is an input")
        truths = load_all(a.meshes)
        if len(truths) != 1:
            raise SystemExit(f"{a.meshes}: expected one merged reference mesh, got {len(truths)}")
        inst = {}
        if a.instances:
            for r in load_all(a.instances):
                inst[r["name"]] = r.get("instances") or [r["name"]]
        rows, rep = map_truth(truths[0], load_all(a.objects), instances=inst)
        tmp = out.with_name(out.name + ".partial")
        with tmp.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        tmp.replace(out)
        print(json.dumps(rep, ensure_ascii=False))
        return 0
    rows = load(a.meshes)
    if a.cmd == "sheet":
        if not a.out or not a.names:
            raise SystemExit("sheet needs --out DIR and --names")
        diffs = sheet(rows, a.names.split(","), parse_params(a.param), a.out, a.title, a.truth_label)
        (Path(a.out) / "pixel_diff.json").write_text(json.dumps(diffs, indent=1, ensure_ascii=False), encoding="utf-8")
        for d in diffs:
            print(d)
        return 0
    if a.cmd == "observe":
        res = observe(rows)
        print(json.dumps({k: v for k, v in res.items() if k != "per_object"}, ensure_ascii=False))
    else:
        res = score(rows, a.methods.split(","), parse_params(a.param), a.split,
                    exclude=set(a.exclude.split(",")) if a.exclude else set())
        for k, v in res["table"].items():
            print(f"{k:10s} " + " ".join(f"{x}={y}" for x, y in v.items()))
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            raise SystemExit(f"refusing to overwrite {out}")
        out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
