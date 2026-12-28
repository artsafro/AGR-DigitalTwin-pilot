"""new-case: Shared world-space plan projection for scene and evidence panels."""


def plan_image(census, size, only=None, box=None, highlight=None, *, coverage=None, locator=None, ghost=False, clip=False):
    """Plan fallback: source footprints when supplied, otherwise object bboxes.

    `highlight` keeps the flagged layer colour over grey context. `ghost` draws
    all context as outlines. `locator` outlines the exact close-up XY box;
    `clip` restricts drawing to the world box, including in a letterboxed panel.
    """

    from PIL import Image, ImageDraw
    col = {la["id"]: tuple(la["color"]) for la in census["layers"]}
    objs = [o for o in census["objects"] if only is None or o["layer"] in only]
    hot = highlight is not None
    if hot and box is None:  # crop to the flagged objects + 10 m of context
        mine_bb = [o["bbox"] for o in objs if o.get("flag") == highlight] or [o["bbox"] for o in objs]
        box = [min(b[0] for b in mine_bb) - 10, min(b[1] for b in mine_bb) - 10,
               max(b[3] for b in mine_bb) + 10, max(b[4] for b in mine_bb) + 10]
    if box is None:
        box = [min(o["bbox"][0] for o in objs), min(o["bbox"][1] for o in objs),
               max(o["bbox"][3] for o in objs), max(o["bbox"][4] for o in objs)]
    w, h = size
    s = min((w - 20) / max(box[2] - box[0], 1e-6), (h - 20) / max(box[3] - box[1], 1e-6))
    img = Image.new("RGB", size, (255, 255, 255))
    d = ImageDraw.Draw(img)

    def pixel(x, y):
        return 10 + (x - box[0]) * s, h - 10 - (y - box[1]) * s

    for o in sorted(objs, key=lambda o: (hot and o.get("flag") == highlight, o["bbox"][5])):
        b = o["bbox"]
        x0, y0 = pixel(b[0], b[4])
        x1, y1 = pixel(b[3], b[1])
        mine = hot and o.get("flag") == highlight
        rect = [x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)]
        if coverage is not None and rect[0] < w and rect[2] >= 0 and rect[1] < h and rect[3] >= 0:
            coverage["highlighted" if mine else "context"].append(o["name"])
            if mine and min(x1 - x0, y1 - y0) <= 4:
                coverage["small"].append(o["name"])
        fill, outline = (None, (200, 200, 200)) if (hot or ghost) and not mine else (
            col[o["layer"]], (230, 0, 0) if mine else None)
        if o.get("hull"):
            d.polygon([pixel(x, y) for x, y in o["hull"]], fill=fill, outline=outline)
        else:
            d.rectangle(rect, fill=fill, outline=outline)
    if locator is not None:
        lx0, ly0, lx1, ly1 = locator
        d.rectangle([pixel(lx0, ly1), pixel(lx1, ly0)], outline=(230, 0, 0), width=2)
    if clip:
        left, top = pixel(box[0], box[3])
        right, bottom = pixel(box[2], box[1])
        rect = (round(left), round(top), round(right) + 1, round(bottom) + 1)
        clipped = Image.new("RGB", size, (255, 255, 255))
        clipped.paste(img.crop(rect), rect[:2])
        return clipped
    return img
