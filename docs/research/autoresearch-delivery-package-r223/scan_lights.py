"""R223 scan: Light FBX members in the R221 corpus, spot cone angles (stdlib, read-only)."""
import hashlib, json, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools" / "qa")]
import validate_package as vp  # noqa: E402
from twinqa.fbx_header import _iter_nodes, fbx_header  # noqa: E402

EV = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("G:/Мой диск/AGR-evidence")


def lights(data):
    kind, version = fbx_header(data)
    if kind != "binary":
        return {"error": "not binary"}
    top = {n["name"]: n for n in _iter_nodes(data, 27, len(data), version)}
    out = []
    for node in vp._fbx_children(data, top["Objects"], version):
        vals = vp._fbx_props(data, node)
        if node["name"] == "NodeAttribute" and len(vals) >= 3 and vals[2] == "Light":
            p = vp._p70(data, node, version)
            out.append({"type": (p.get("LightType") or [0])[0],
                        "outer": (p.get("OuterAngle") or [None])[0], "cone": (p.get("Cone angle") or [None])[0],
                        "inner": (p.get("InnerAngle") or [None])[0], "hot": (p.get("HotSpot") or [None])[0]})
    return out


def main(corpus, out):
    rows = []
    for rel in Path(corpus).read_text(encoding="utf-8").splitlines():
        z = EV / rel
        if "sokolniki" in rel.lower():
            continue
        if not z.is_file():
            rows.append({"zip": rel, "missing": True}); continue
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                if n.lower().endswith("_light.fbx"):
                    data = zf.read(n)
                    try:
                        ls = lights(data)
                    except Exception as exc:  # noqa: BLE001
                        ls = {"error": repr(exc)}
                    spots = [l for l in ls if isinstance(l, dict) and l.get("type") == 2] if isinstance(ls, list) else []
                    zero = [l for l in spots if (l["outer"] if l["outer"] is not None else (l["cone"] if l["cone"] is not None else 45.0)) == 0]
                    rows.append({"zip": rel, "member": n, "sha256": hashlib.sha256(data).hexdigest(),
                                 "n_lights": len(ls) if isinstance(ls, list) else None, "n_spot": len(spots),
                                 "n_spot_zero_outer": len(zero), "sample": ls[:2] if isinstance(ls, list) else ls})
    Path(out).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    hit = [r for r in rows if r.get("member")]
    print("zips", len({r['zip'] for r in rows}), "missing", sum(1 for r in rows if r.get("missing")),
          "light members", len(hit), "with zero-outer spot", sum(1 for r in hit if r["n_spot_zero_outer"]))
    for r in hit:
        print(r["n_lights"], r["n_spot"], r["n_spot_zero_outer"], r["zip"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
