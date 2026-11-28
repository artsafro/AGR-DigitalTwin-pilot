"""#177 view -> face from PDF authoring metadata (OBSERVE). Read-only on the pinned PDFs.

Usage: run.py OUT_DIR [--fixture fixture.json]
Writes OUT_DIR/rows.json, summary.json, receipt.json. Refuses an existing non-empty OUT_DIR and any input hash drift.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
VIEW_NAME = re.compile(r"фасад|фрагмент|разв[её]ртк|elevation|вид", re.I)
AXIS_PAIR = re.compile(r"(?<![\w.])([0-9A-ZА-Я]{1,3}'?)\s*[-–—]\s*([0-9A-ZА-Я]{1,3}'?)(?![\w.])")
CARDINAL = re.compile(r"север|юг|запад|восток|north|south|east|west", re.I)
# Latin -> Cyrillic homoglyph folding (upper case only, after .upper()).
FOLD = str.maketrans("ABCEHKMOPTXY", "АВСЕНКМОРТХУ")


def fold(s: str) -> str:
    return s.upper().translate(FOLD)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def face_token(text: str) -> dict:
    """Frozen token rule: view-name record -> axis pairs / cardinal words."""
    if not VIEW_NAME.search(text or ""):
        return {"view_name": False, "axes": [], "cardinal": False}
    axes = ["-".join(m) for m in AXIS_PAIR.findall(fold(text))]
    return {"view_name": True, "axes": axes, "cardinal": bool(CARDINAL.search(text))}


def score(view: dict, tokens: list[dict]) -> tuple[str, str]:
    named = [t for t in tokens if t["view_name"]]
    if not named:
        return "abstain", "no_view_name_record"
    axes = sorted({a for t in named for a in t["axes"]})
    if not axes:
        return "abstain", "cardinal_only" if any(t["cardinal"] for t in named) else "name_without_face_token"
    if not view.get("axes"):
        return "abstain", "unverifiable_key"
    key = fold(view["axes"])
    if len(axes) > 1:
        return ("wrong" if key not in axes else "abstain"), "conflicting_axis_tokens"
    return ("correct", "axis_pair_match") if axes[0] == key else ("wrong", "axis_pair_mismatch")


def view_rect(view: dict, page: pymupdf.Page) -> pymupdf.Rect:
    if view.get("box"):
        return pymupdf.Rect(view["box"])
    r = page.rect
    mid = (r.y0 + r.y1) / 2
    return pymupdf.Rect(r.x0, r.y0, r.x1, mid) if view["half"] == "top" else pymupdf.Rect(r.x0, mid, r.x1, r.y1)


def page_records(doc: pymupdf.Document) -> dict[int, list[dict]]:
    """All metadata records per 1-based page: bookmarks (with dest point), links, annotations, OCG names."""
    recs: dict[int, list[dict]] = {}
    for item in doc.get_toc(simple=False):
        _lvl, title, pno, dest = item[0], item[1], item[2], item[3] if len(item) > 3 else {}
        if pno < 1:
            continue
        to = dest.get("to") if isinstance(dest, dict) else None
        pt = [round(to.x, 2), round(to.y, 2)] if to is not None and (to.x or to.y) else None
        recs.setdefault(pno, []).append({"channel": "bookmark", "text": title, "point": pt})
    for pno, page in enumerate(doc, start=1):
        for ln in page.get_links():
            txt = ln.get("uri") or ln.get("nameddest") or ln.get("file") or ""
            r = ln.get("from")
            recs.setdefault(pno, []).append({"channel": "link", "text": txt,
                                             "rect": [round(v, 2) for v in r] if r is not None else None})
        for a in page.annots() or []:
            info = a.info or {}
            txt = " ".join(x for x in (info.get("title"), info.get("subject"), info.get("content")) if x)
            recs.setdefault(pno, []).append({"channel": "annot", "text": txt, "rect": [round(v, 2) for v in a.rect]})
    ocg = doc.get_ocgs() or {}
    for pno, page in enumerate(doc, start=1):
        t, props = doc.xref_get_key(page.xref, "Resources/Properties")
        if t != "dict":
            continue
        for x in re.findall(r"(\d+) 0 R", props):
            name = ocg.get(int(x), {}).get("name")
            if name is not None:
                recs.setdefault(pno, []).append({"channel": "ocg", "text": name})
    return recs


def attribute(rec: dict, rect: pymupdf.Rect, single_view_page: bool) -> bool:
    if rec.get("point") is not None:
        return rect.contains(pymupdf.Point(rec["point"]))
    if rec.get("rect") is not None:
        return rect.intersects(pymupdf.Rect(rec["rect"]))
    return single_view_page  # page-level record (no position) only on a one-view page


def evaluate(fixture: dict, docs: dict[str, pymupdf.Document]) -> list[dict]:
    recs = {k: page_records(d) for k, d in docs.items()}
    per_page: dict[tuple[str, int], int] = {}
    for v in fixture["views"]:
        per_page[(v["pdf"], v["page"])] = per_page.get((v["pdf"], v["page"]), 0) + 1
    rows = []
    for v in fixture["views"]:
        page = docs[v["pdf"]][v["page"] - 1]
        rect = view_rect(v, page)
        single = per_page[(v["pdf"], v["page"])] == 1
        att = [r for r in recs[v["pdf"]].get(v["page"], []) if attribute(r, rect, single)]
        toks = [face_token(r["text"]) for r in att]
        named = [r for r, t in zip(att, toks) if t["view_name"]]
        if v["gt_az"] is None:
            outcome, why = "not_scored", "gt_az_null"
        else:
            outcome, why = score(v, toks)
        rows.append({"pdf": v["pdf"], "id": v["id"], "kind": v["kind"], "untitled": v["kind"].startswith("fragment"),
                     "page_records": len(recs[v["pdf"]].get(v["page"], [])), "attributed": len(att),
                     "channels": sorted({r["channel"] for r in att}),
                     "view_name_records": [r["text"] for r in named][:8], "outcome": outcome, "reason": why})
    return rows


def inject(doc: pymupdf.Document, fixture: dict, items: list[dict]) -> None:
    views = {v["id"]: v for v in fixture["views"]}
    toc = doc.get_toc(simple=False)
    for it in items:
        if isinstance(it["at"], str):
            b = pymupdf.Rect(views[it["at"].split(":", 1)[1]]["box"])
            pt = pymupdf.Point((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2)
        else:
            pt = pymupdf.Point(it["at"])
        toc.append([1, it["title"], it["page"], {"kind": pymupdf.LINK_GOTO, "page": it["page"] - 1, "to": pt}])
    doc.set_toc(toc)


def summarise(rows: list[dict]) -> dict:
    def cwa(rs):
        return {k: sum(r["outcome"] == k for r in rs) for k in ("correct", "wrong", "abstain")}
    scored = [r for r in rows if r["outcome"] != "not_scored"]
    return {"scored": len(scored), "all": cwa(scored), "untitled": cwa([r for r in scored if r["untitled"]]),
            "coverage_any_record": sum(r["attributed"] > 0 for r in scored),
            "coverage_view_name": sum(bool(r["view_name_records"]) for r in scored),
            "by_pdf": {p: cwa([r for r in scored if r["pdf"] == p]) for p in sorted({r["pdf"] for r in scored})},
            "reasons": {k: sum(r["reason"] == k for r in scored) for k in sorted({r["reason"] for r in scored})}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--fixture", default=str(HERE / "fixture.json"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        print(f"refuse: {out} exists and is not empty", file=sys.stderr)
        return 2
    fx_path = Path(a.fixture)
    fixture = json.loads(fx_path.read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    inputs = {}
    for k, p in fixture["pdfs"].items():
        path = Path(p["path"])
        if not path.exists():
            print(f"refuse: missing input {k} {path}", file=sys.stderr)
            return 3
        h = sha256(path)
        if h != p["sha256"]:
            print(f"refuse: hash drift {k} {h}", file=sys.stderr)
            return 3
        inputs[k] = {"path": str(path), "sha256": h}
    docs = {k: pymupdf.open(v["path"]) for k, v in inputs.items()}
    meta = {k: {"producer": d.metadata.get("producer"), "creator": d.metadata.get("creator"),
                "pages": d.page_count, "toc": len(d.get_toc()), "ocg": len(d.get_ocgs() or {}),
                "tagged": "StructTreeRoot" in d.xref_object(d.pdf_catalog())} for k, d in docs.items()}
    clean = evaluate(fixture, docs)
    elv = pymupdf.open(stream=Path(inputs["ELV"]["path"]).read_bytes(), filetype="pdf")
    inject(elv, fixture, fixture["injected"])
    injected = evaluate(fixture, {**docs, "ELV": elv})
    expect = {vid: o for it in fixture["injected"] for vid, o in it["expect"].items()}
    changed = [b["id"] for a_, b in zip(clean, injected) if a_ != b]
    inj_check = {"expected": expect, "got": {r["id"]: r["outcome"] for r in injected if r["id"] in expect},
                 "changed_rows": changed,
                 "pass": all(next(r for r in injected if r["id"] == k)["outcome"] == o for k, o in expect.items())
                 and sorted(changed) == sorted(expect)}
    out.mkdir(parents=True, exist_ok=True)
    files = {"rows.json": {"clean": clean, "injected": injected},
             "summary.json": {"meta": meta, "clean": summarise(clean), "injected": summarise(injected),
                              "injected_check": inj_check}}
    for name, obj in files.items():
        (out / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    receipt = {"card": fixture["card"], "inputs": inputs, "fixture_sha256": sha256(fx_path),
               "runner_sha256": sha256(Path(__file__)), "pymupdf": pymupdf.VersionBind,
               "outputs": {n: sha256(out / n) for n in files}, "wall_s": round(time.perf_counter() - t0, 3),
               "status": "finished"}
    (out / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"clean": files["summary.json"]["clean"]["all"], "untitled": files["summary.json"]["clean"]["untitled"],
                      "injected_pass": inj_check["pass"], "wall_s": receipt["wall_s"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
