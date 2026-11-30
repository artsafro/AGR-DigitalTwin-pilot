"""#209 OBSERVE candidate (report-only, not wired): VPM PNG that is exactly one colour but not the 256 px placeholder.

SINTEZ 2.5.3.1 «Заглушки 256х256» flags «одноцветная текстура (UDIM n, Diffuse, 2048x2048)»; our V007 checks only the
reverse (a 256 px map must be one colour). Usage: predicate.py OUT.json ZIP [ZIP ...]  (archive bytes only, no scene)
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

PLACEHOLDER = 256  # standards/VPM_STANDARD.yaml textures.flat_placeholder.size_px


def scan(zp: Path) -> dict:
    hits, n = [], 0
    with zipfile.ZipFile(zp) as z:
        for i in z.infolist():
            if not i.filename.lower().endswith(".png"):
                continue
            n += 1
            im = Image.open(io.BytesIO(z.read(i)))
            one = im.getcolors(1) is not None  # None when more than one colour
            if one and im.size != (PLACEHOLDER, PLACEHOLDER):
                hits.append({"member": i.filename, "size": list(im.size), "mode": im.mode})
    return {"png": n, "would_fail": hits}


def main() -> int:
    out = {}
    for a in sys.argv[2:]:
        p = Path(a)
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        r = scan(p)
        out[a] = {"sha256": h, **r}
        print(h[:12], p.name, r["png"], len(r["would_fail"]), sorted({m["member"].split("_")[3] if m["member"].count("_") >= 3 else m["member"] for m in r["would_fail"]}))
    Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
