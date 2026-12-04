"""new-case: lightweight orthographic wall comparison from native readback, no model writes."""
import numpy as np
from PIL import Image, ImageDraw

from dt_ai.intake.scene_prepare import _font
from tools.methods.body.body_plan_measure import section_segments

BG = (250, 249, 246)
INK = (30, 45, 55)
BODY = (50, 111, 159)
SOURCE = (147, 149, 149)


def _viewport(lo, hi, dims):
    scale = min((np.asarray(dims) - 20) / (hi - lo))

    def pixels(points):
        return (np.asarray(points) - (lo + hi) / 2) * [scale, -scale] + np.asarray(dims) / 2

    return pixels


def _panel(triangles, origin, along, inward, lo, hi, dims, color):
    flat = triangles[:, :, :2] - origin
    uv = np.stack([flat @ along, triangles[:, :, 2]], axis=2)
    depth = flat @ inward
    visible = ((uv.max(axis=1) >= lo) & (uv.min(axis=1) <= hi)).all(axis=1)
    # Limited local elevation. Exclude the far wall on the opposite side of the building.
    visible &= (depth.max(axis=1) >= -1.0) & (depth.min(axis=1) <= 1.25)
    idx = np.flatnonzero(visible)
    canvas = Image.new("RGB", dims, BG)
    draw = ImageDraw.Draw(canvas)
    pts = _viewport(lo, hi, dims)(uv[idx])
    for i in np.argsort(-depth[idx].mean(axis=1), kind="stable"):
        draw.polygon([tuple(v) for v in pts[i]], fill=color)
    return canvas


def draw(wall_geometry, body_geometry, measured, png, *, zone_window=None):
    walls = np.concatenate([np.asarray(x, dtype=float) for x in wall_geometry.values()])
    body = np.asarray(body_geometry, dtype=float)
    ring = np.asarray(measured["contour_xy_m"], dtype=float)
    openings = measured["openings"]
    if not openings:
        raise ValueError("Review needs a measured opening")
    row = next((r for r in openings if r["window"] == zone_window), None) if zone_window else openings[0]
    if row is None:
        raise ValueError(f"Zone A window is not matched: {zone_window}")
    side = row["side"]
    edges = np.roll(ring, -1, axis=0) - ring
    lengths = np.linalg.norm(edges, axis=1)
    along = edges[side] / lengths[side]
    inward = np.array([-along[1], along[0]])
    station = (row["s0"] + row["s1"]) / 2 - lengths[:side].sum()
    origin = ring[side] + station * along
    z0, z1 = measured["floor_m"]
    width = max(row["width_m"] + 2.0, 5.0)
    lo = np.array([-width / 2, z0 - .15])
    hi = np.array([width / 2, z1 + .15])
    dims = (620, 345)
    sheet = Image.new("RGB", (1280, 855), (255, 255, 255))
    text = ImageDraw.Draw(sheet)
    text.text((15, 10), "Тело этажа · проверка, не приёмка", fill=INK, font=_font(28, True))
    text.text((15, 48), f"Проёмы: {measured['matched']}/{measured['window_count']} | "
              f"Макс. расхождение контура на проверенных сечениях: {measured['contour_deviation_mm']:.2f} мм",
              fill=INK, font=_font(20))
    text.text((15, 81), "Обзор в плане: новое тело — синее, контур исходных стен — серый, зона A — метка",
              fill=INK, font=_font(19))
    h = measured["section_checks"][0]["height_m"]
    source_lines, body_lines = section_segments(walls, h), section_segments(body, h)
    if not source_lines or not body_lines:
        raise ValueError("No section readback for the sheet")
    overview = Image.new("RGB", (1250, 292), BG)
    d = ImageDraw.Draw(overview)
    view = _viewport(ring.min(axis=0), ring.max(axis=0), overview.size)
    for segments, color, weight in ((source_lines, SOURCE, 5), (body_lines, BODY, 2)):
        for segment in segments:
            d.line([tuple(p) for p in view(segment)], fill=color, width=weight)
    x, y = view(origin)
    d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(218, 77, 46))
    d.text((x + 9, y - 10), "A", fill=INK, font=_font(18, True))
    sheet.paste(overview, (15, 110))
    for x, title, tris, color in ((15, "Зона A · исходные стены", walls, SOURCE),
                                    (645, "Зона A · новое тело", body, BODY)):
        text.text((x, 414), title, fill=INK, font=_font(21, True))
        sheet.paste(_panel(tris, origin, along, inward, lo, hi, dims, color), (x, 446))
    text.text((15, 805), "Что оценить: контур, уступы, число и положение проёмов. Обе панели — один ракурс и масштаб.",
              fill=INK, font=_font(19))
    text.text((15, 831), "Ответ: принимаю / правки: 1 — … / отклоняю", fill=INK, font=_font(17))
    with png.open("xb") as stream:
        sheet.save(stream, format="PNG")
    return {"projection": "orthographic", "origin_xy_m": origin.tolist(), "tangent_xy": along.tolist(),
            "inward_xy": inward.tolist(), "view_m": [lo.tolist(), hi.tolist()], "zone_window": row["window"]}
