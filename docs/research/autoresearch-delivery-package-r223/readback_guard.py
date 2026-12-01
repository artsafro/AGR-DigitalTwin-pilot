"""R223 OBSERVE candidate: the official tools/blender/fbx_readback.py, run unchanged, with one importer guard.

Blender 5.1.2 (and 4.4) `io_scene_fbx.import_fbx.blen_read_light` computes `1 - InnerAngle / OuterAngle` for a Spot;
a Spot with OuterAngle 0 (3ds Max photometric spots, accepted ELV #1104: 29/29) raises ZeroDivisionError and the
whole FBX import fails, so the validator leaves the _Light FBX's scene stages `not_run`.
The guard substitutes the importer's own default (45 deg) only for a zero OuterAngle / Cone angle of a Spot, inside
that one function call, and records every substitution in the readback report under `light_guard` (observable, never
silent). No check, tolerance or other importer path changes. Run by Blender exactly like fbx_readback.py.
"""
import json
import runpy
import sys
from pathlib import Path

OFFICIAL = Path(__file__).resolve().parents[3] / "tools" / "blender" / "fbx_readback.py"
HITS = []


def install():
    from io_scene_fbx import import_fbx
    if getattr(import_fbx.blen_read_light, "_r223_guard", False):
        return
    orig_read, orig_get = import_fbx.blen_read_light, import_fbx.elem_props_get_number

    def guarded(fbx_tmpl, fbx_obj, settings):
        name = fbx_obj.props[1].decode("utf-8", "replace").split("\x00")[0] if len(fbx_obj.props) > 1 else "?"

        def get(props, key, default):
            value = orig_get(props, key, default)
            if key in (b"OuterAngle", b"Cone angle") and value == 0:
                HITS.append({"light": name, "key": key.decode(), "value": value, "used": 45.0})
                return 45.0
            return value

        import_fbx.elem_props_get_number = get
        try:
            return orig_read(fbx_tmpl, fbx_obj, settings)
        finally:
            import_fbx.elem_props_get_number = orig_get

    guarded._r223_guard = True
    import_fbx.blen_read_light = guarded


install()
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
try:
    runpy.run_path(str(OFFICIAL), run_name="__main__")
finally:
    # add the guard record to the official report (written with open('x') by the official script)
    if len(argv) >= 2 and Path(argv[1]).is_file():
        out = Path(argv[1])
        rep = json.loads(out.read_text(encoding="utf-8"))
        rep["light_guard"] = {"candidate": "r223-spot-zero-outer", "substituted": len(HITS), "hits": HITS[:100]}
        out.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
