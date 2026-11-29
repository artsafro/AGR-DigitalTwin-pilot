"""Truth-labelling aid (#187): render the 4 titled facade views of the repaired Фасады DXF to PNG (one per title)."""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ezdxf import recover
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

doc, _ = recover.readfile(sys.argv[1])
out = sys.argv[2]
msp = doc.modelspace()
# x windows around the 4 titles (title x: 1'-9 2321705, Г-А 2421319, А-Г 2587229, 9-1' 2717905), y -345k..-262k
WIN = {"1-9": (2255e3, 2390e3), "G-A": (2390e3, 2520e3), "A-G": (2520e3, 2660e3), "9-1": (2660e3, 2800e3)}
for key, (x0, x1) in WIN.items():
    fig = plt.figure(figsize=(16, 10), dpi=120)
    ax = fig.add_axes([0, 0, 1, 1])
    ctx = RenderContext(doc)
    ents = []
    for e in msp:
        try:
            p = e.dxf.insert if e.dxf.hasattr("insert") else (e.dxf.start if e.dxf.hasattr("start") else None)
        except Exception:
            p = None
        if p is not None and x0 <= p.x <= x1 and -345e3 <= p.y <= -258e3:
            ents.append(e)
    Frontend(ctx, MatplotlibBackend(ax)).draw_entities(ents)
    ax.set_xlim(x0, x1)
    ax.set_ylim(-345e3, -258e3)
    ax.set_aspect("equal")
    fig.savefig(f"{out}/drawn_{key}.png")
    plt.close(fig)
    print(key, len(ents))
