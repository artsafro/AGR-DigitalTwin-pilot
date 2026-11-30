"""new-case: shared deterministic finish painting for the atlas and TEC26 replay (#1902)."""
import math

import numpy as np
from PIL import Image


def periodic_noise(n, scale, seed):
    """Tileable noise on an n x n cell: random spectrum low-passed at `scale` px (FFT is periodic)."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((n, n))
    f = np.fft.fftfreq(n)
    fx, fy = np.meshgrid(f, f)
    k = np.exp(-((fx ** 2 + fy ** 2) * (scale ** 2)))
    out = np.real(np.fft.ifft2(np.fft.fft2(w) * k))
    return (out - out.mean()) / (out.std() + 1e-9)


def tile(cell, size):
    reps = -(-size // cell.shape[0])
    return np.tile(cell, (reps, reps))[:size, :size]


def uv_grid(size, S=4.096):
    """Pixel centres in tile metres (u right, v up); S metres per tile (KPP: 4.096 m -> 1 px = 1 mm)."""
    u = (np.arange(size) + 0.5) * S / size
    v = (size - np.arange(size) - 0.5) * S / size
    return np.meshgrid(u, v)


def normal_from_height(h, strength):
    """DirectX normal map from a height field in px units (image rows grow downward)."""
    dhdx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2
    dhdrow = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / 2
    nx, ny_up, nz = -dhdx * strength, dhdrow * strength, np.ones_like(h)  # v up = -row
    ln = np.sqrt(nx ** 2 + ny_up ** 2 + nz ** 2)
    nx, ny_up, nz = nx / ln, ny_up / ln, nz / ln
    rgb = np.stack([(nx * 0.5 + 0.5), (-ny_up * 0.5 + 0.5), (nz * 0.5 + 0.5)], -1)  # DirectX: G = -Y
    return (rgb * 255).round().astype(np.uint8)


def load_user_texture(st):
    """The user's source image as float RGB, after the sha256 in the spec matched (fail-closed otherwise)."""
    import hashlib
    raw = open(st["path"], "rb").read()
    got = hashlib.sha256(raw).hexdigest()
    if got != st["sha256"]:
        raise ValueError(f"source texture {st['path']}: sha256 {got} != spec {st['sha256']}")
    import io
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), float)


def make_user_vjoints(t, size):
    """TEC26 panels ([D169]): VERTICAL joints only, from the user's texture. The tile period is the facade
    rib contract P[0] (finish_map.validate_facades: field / ribs from the colour-solution sheet), in px
    Pp = P[0] * size / S, generally NOT an integer and NOT the source image's own joint spacing (the image gives the
    look of ONE joint plus colour/noise only - Artem: the repeat comes from the sheet). Tile column x takes the source
    column at the same integer offset floor(d) from a source joint centre, d = signed distance of the column centre to
    the nearest tile joint at x = k * Pp; so joints sit at u' = k * P (finish_map.facade_joint_uv), whole-period u
    shifts keep the phase, the joint profile is copied 1:1 (no resampling) and rows are the source rows (no horizontal
    joints). The user's colour, noise and joint profile are kept unchanged: the panel median must already equal the
    spec/KPP RGB within 3 levels and the declared joint columns must be dark, else ValueError. A wider `joint_half_mm`
    (NPM, >= 1.5 px) paints the extra joint width in the source joint median colour."""
    st = t["source_texture"]
    src = load_user_texture(st)
    H, W = src.shape[:2]
    per, (j0, j1) = st["period_px"], st["first_joint_px"]
    Pp = t["P"][0] * size / t["S"]
    if H != size or W < 2 * per:
        raise ValueError(f"source texture {W}x{H}: needs height {size} and >= 2 joint periods")
    if not (math.isfinite(Pp) and Pp >= 4 * (j1 - j0)):
        raise ValueError(f"tile period {Pp} px leaves no panel between {j1 - j0} px joints")
    ce = (j0 + j1) // 2 + per                  # centre (pixel edge) of the second joint: room on both sides
    half = int(math.ceil(Pp / 2)) + 1
    if ce + half > W:
        ce -= per
    if ce - half < 0 or ce + half > W:
        raise ValueError(f"source texture {W} px: no source joint with {half} px of panel on both sides")
    d = (np.arange(size) + 0.5 + Pp / 2) % Pp - Pp / 2           # signed distance (px) to the nearest tile joint
    p = np.floor(d).astype(int)                                # integer source offset (1:1 joint profile)
    col = src[:, ce + p]
    src_joint = (p >= j0 - (j0 + j1) // 2) & (p < j1 - (j0 + j1) // 2)
    panel = col[:, ~src_joint].reshape(-1, 3)
    med = np.median(panel, 0)
    if np.abs(med - np.array(t["rgb"], float)).max() > 3:
        raise ValueError(f"source texture panel median {med.tolist()} != spec rgb {t['rgb']} (> 3 levels)")
    jcol = col[:, src_joint].reshape(-1, 3)
    if not len(jcol) or jcol.mean() >= 0.6 * panel.mean():
        raise ValueError(f"declared joint columns {st['first_joint_px']} are not dark in the source texture")
    jw = t.get("joint_half_mm", 4) * size / (t["S"] * 1000)  # half joint width in px
    joint = np.abs(p + 0.5) < jw
    extra = joint & ~src_joint
    col[:, extra] = np.median(jcol, 0)
    h = np.zeros((size, size))
    h[:, joint] = -3.0
    rough = np.full((size, size), t["rough"])
    rough[:, joint] = 0.9
    oz = t.get("outline_z_m")
    if oz:  # the sheet's thin dark field outline: joint_half_mm inside the field's bottom and top edge (v = world z)
        z = (size - np.arange(size) - 0.5) * t["S"] / size          # world z of each tile row
        w = t.get("joint_half_mm", 4) / 1000
        rows = ((z >= oz[0]) & (z <= oz[0] + w)) | ((z >= oz[1] - w) & (z <= oz[1]))
        col[rows, :] = np.median(jcol, 0)
        h[rows, :] = -3.0
        rough[rows, :] = 0.9
    dif = np.clip(col, 0, 255).round().astype(np.uint8)
    erm = np.stack([np.zeros((size, size)), rough * 255, np.full((size, size), t["metal"] * 255)], -1)
    return dif, None, erm.round().astype(np.uint8), normal_from_height(h, 0.5)


def make_elevations(t, size):
    """Trim sheet of whole window / door elevations (#1925 [D417], windows shown as texture): `cells` maps a name
    to {box: [u0, v0, u1, v1] tile metres (v up), size: [w, h] metres, panes: [[x0, x1, z0, z1], ...] metres from
    the drawing's lower-left}. Everything that is not a pane is profile (frame, mullion, transom, sash, leaf) in
    `rgb`; panes are `glass_rgb`, lighter at the top, with a dark 12 mm gasket line. Deterministic."""
    S = t["S"]
    px = size / S
    rgb = np.array(t["rgb"], float)
    glass = np.array(t["glass_rgb"], float)
    n = tile(periodic_noise(512, 24, 5), size) * 0.012
    col = rgb[None, None, :] * (1 + n[..., None])
    h = np.zeros((size, size))
    rough = np.full((size, size), t["rough"])
    for c in t["cells"].values():
        u0, v0, u1, v1 = c["box"]
        w, hh = c["size"]
        sx, sz = (u1 - u0) / w, (v1 - v0) / hh
        g = max(1, round(t.get("gasket_m", 0.012) * sx * px))
        for x0, x1, z0, z1 in c["panes"]:
            c0, c1 = round((u0 + x0 * sx) * px), round((u0 + x1 * sx) * px)
            r0, r1 = round((S - v0 - z1 * sz) * px), round((S - v0 - z0 * sz) * px)
            if c1 - c0 < 1 or r1 - r0 < 1:
                continue
            ramp = np.linspace(1.18, 0.82, r1 - r0)[:, None, None]       # sky at the top, darker below
            col[r0:r1, c0:c1] = glass[None, None, :] * ramp
            col[r0:r0 + g, c0:c1] = col[r1 - g:r1, c0:c1] = rgb * 0.55
            col[r0:r1, c0:c0 + g] = col[r0:r1, c1 - g:c1] = rgb * 0.55
            h[r0:r1, c0:c1] = -2.0
            rough[r0:r1, c0:c1] = 0.05
    dif = np.clip(col, 0, 255).round().astype(np.uint8)
    erm = np.stack([np.zeros((size, size)), rough * 255, np.full((size, size), t["metal"] * 255)], -1)
    return dif, None, erm.round().astype(np.uint8), normal_from_height(h, 0.5)


def make_full(t, size):
    if t["pattern"] == "elevations":
        return make_elevations(t, size)
    u, v = uv_grid(size, t.get("S", 4.096))
    rgb = np.array(t["rgb"], float)
    h = np.zeros((size, size))
    alpha = None
    rough = np.full((size, size), t["rough"])
    pat = t["pattern"]
    if pat == "user_vjoints":
        return make_user_vjoints(t, size)
    if pat == "tile300":  # porcelain 300x300, 4 mm joints at multiples of 0.3 m (world-aligned)
        jw = t.get("joint_half_mm", 2)
        ju = np.abs(((u * 1000 + jw) % 300) - jw) < jw
        jv = np.abs(((v * 1000 + jw) % 300) - jw) < jw
        joint = ju | jv
        n = tile(periodic_noise(300, 6, 1), size) * 0.025
        col = rgb[None, None, :] * (1 + n[..., None])
        col[joint] = rgb * 0.62
        h[joint] = -1.5
        rough[joint] = 0.85
    elif pat == "asphalt":  # 1.3 m periodic grain + aggregate speckles
        n1 = tile(periodic_noise(1300, 40, 2), size) * 0.06
        n2 = tile(periodic_noise(1300, 2, 3), size)
        col = rgb[None, None, :] * (1 + n1[..., None] + 0.12 * n2[..., None])
        h = n2 * 0.6
    elif pat == "cassette":  # metal cassettes: 8 mm open joints (dark), slight sheen noise
        ph = t.get("phase", [0.0, 0.0])
        jw = t.get("joint_half_mm", 4)
        ju = np.abs((((u - ph[0]) * 1000 + jw) % (t["P"][0] * 1000)) - jw) < jw
        jv = (np.abs((((v - ph[1]) * 1000 + jw) % (t["P"][1] * 1000)) - jw) < jw) if t.get("h_joints") else np.zeros_like(ju)
        joint = ju | jv
        n = tile(periodic_noise(600, 30, 4), size) * 0.015
        col = rgb[None, None, :] * (1 + n[..., None])
        col[joint] = rgb * 0.35
        h[joint] = -3.0
        rough[joint] = 0.9
    elif pat == "perforated":  # perforated cassette 0.6 x 0.6: holes d 50 mm, pitch 120 mm, joints 8 mm
        ph = t.get("phase", [0.0, 0.0])
        uu, vv = (u - ph[0]) % 0.6, (v - ph[1]) % 0.6
        jw = t.get("joint_half_mm", 4) / 1000
        joint = (np.minimum(uu, 0.6 - uu) < jw) | (np.minimum(vv, 0.6 - vv) < jw)
        cu, cv = (uu % 0.12) - 0.06, (vv % 0.12) - 0.06
        hole = (cu ** 2 + cv ** 2 < 0.025 ** 2) & ~joint
        col = np.broadcast_to(rgb, (size, size, 3)).copy().astype(float)
        col[hole] = (60, 62, 66)
        col[joint] = rgb * 0.45
        h[hole | joint] = -2.0
        rough[hole] = 0.95
    elif pat in ("railing", "ladder", "cage"):
        solid = np.zeros((size, size), bool)
        if pat == "railing":  # posts every 0.9 m (40 mm), top rail at 1.2 m (40 mm), 4 guide bars (20 mm)
            base = v - 0.05
            inside = (base >= 0) & (base <= 1.2)
            post = (np.abs(((u * 1000 + 20) % 900) - 20) < 20) & inside
            top = (base >= 1.16) & (base <= 1.2)
            bars = np.zeros_like(solid)
            for hb in (0.25, 0.5, 0.75, 1.0):
                bars |= np.abs(base - hb) < 0.01
            solid = post | top | (bars & inside)
        elif pat == "ladder":  # stiles 50 mm at u 0.04..0.09 / 0.79..0.84, rungs 30 mm every 0.372 m
            within = (u >= 0.04) & (u <= 0.84)
            stile = ((u >= 0.04) & (u <= 0.09)) | ((u >= 0.79) & (u <= 0.84))
            rung = (np.abs(((v * 1000 + 15) % 372) - 15) < 15) & within
            solid = stile | rung
        else:  # cage: vertical ties every 0.46 m (20 mm), hoops every 0.833 m (50 mm)
            tie = np.abs(((u * 1000 + 10) % 460) - 10) < 10
            hoop = np.abs(((v * 1000 + 25) % 833) - 25) < 25
            solid = tie | hoop
        col = np.broadcast_to(rgb, (size, size, 3)).copy()
        if pat == "railing" and "rgb_top" in t:  # handrail RAL 1021 (Revit 'Поручень ... (RAL 1021)', ИД)
            col[top & inside] = t["rgb_top"]
        alpha = np.where(solid, 255, 0).astype(np.uint8)
        h = np.where(solid, 1.0, 0.0)
    else:
        raise ValueError(pat)
    dif = np.clip(col, 0, 255).round().astype(np.uint8)
    erm = np.stack([np.zeros((size, size)), rough * 255, np.full((size, size), t["metal"] * 255)], -1)
    erm = erm.round().astype(np.uint8)
    nrm = normal_from_height(h, 0.5) if pat not in ("railing", "ladder", "cage") else None
    return dif, alpha, erm, nrm


def _mask_stack(masks, shape, classes):
    missing, extra = set(classes) - masks.keys(), masks.keys() - set(classes)
    if missing or extra:
        raise ValueError(f"mask classes: missing {sorted(missing)}, unmapped {sorted(extra)}")
    stack = []
    for name in classes:
        mask = np.asarray(masks[name])
        if mask.dtype != np.bool_ or mask.shape != shape:
            raise ValueError(f"{name}: expected boolean mask with shape {shape}")
        stack.append(mask)
    return np.stack(stack)


def observe_facade_materials(owner, face_keys, masks, material_ids, *, min_fraction=0.65):
    """Report-only projection onto an externally registered, depth-tested face raster.

    ``owner[y, x]`` indexes ``face_keys``; -1 is background. Only exclusive class
    pixels count towards a proposal, and the denominator includes *all* visible
    pixels of that face. Every face gets a row, including invisible faces. Inputs
    are not mutated; no mesh, material, or filesystem object is written.
    """
    owner = np.asarray(owner)
    keys = tuple(face_keys)
    classes = tuple(material_ids)
    if not keys or any(not isinstance(key, str) or not key for key in keys) or len(set(keys)) != len(keys):
        raise ValueError("need unique nonempty source face keys")
    if owner.ndim != 2 or not owner.size or owner.dtype.kind != 'i':
        raise ValueError("owner must be a nonempty 2D signed integer raster")
    if owner.min() < -1 or owner.max() >= len(keys):
        raise ValueError(f"unmapped face index in raster: range [{owner.min()}, {owner.max()}]")
    if not classes or any(not isinstance(name, str) or not name for name in classes):
        raise ValueError("need named material classes")
    for name, mid in material_ids.items():
        if type(mid) is not int or not 1 <= mid <= 35:
            raise ValueError(f"{name}: invalid working-mesh material ID {mid!r}")
    if not math.isfinite(min_fraction) or not 0.5 <= min_fraction < 1:
        raise ValueError("min_fraction must be finite and in [0.5, 1)")
    stack = _mask_stack(masks, owner.shape, classes)
    visible = owner >= 0
    exclusive = (stack.sum(axis=0) == 1) & visible
    total = np.bincount(owner[visible], minlength=len(keys))
    support = np.stack([np.bincount(owner[mask & exclusive], minlength=len(keys)) for mask in stack])
    winners = support.argmax(axis=0)
    rows = []
    for i, key in enumerate(keys):
        count = int(total[i])
        fraction = int(support[winners[i], i]) / count if count else 0.0
        name = classes[winners[i]] if fraction > min_fraction else None
        rows.append(dict(face=key, visible_pixels=count, coverage=fraction, **{'class': name},
                         material_id=material_ids[name] if name else None,
                         reason=None if name else 'insufficient_exclusive_support' if count else 'not_visible'))
    return rows


def facade_mask_metrics(predicted, reference, roi):
    """Pixel-level class scores in an explicit ROI; absent denominators yield None."""
    roi = np.asarray(roi)
    classes = tuple(reference)
    if not classes or roi.ndim != 2 or roi.dtype != np.bool_ or not roi.any():
        raise ValueError("need named classes and a nonempty 2D boolean ROI")
    actual = _mask_stack(predicted, roi.shape, classes)
    expected = _mask_stack(reference, roi.shape, classes)
    scores = {}
    for name, found, truth in zip(classes, actual, expected, strict=True):
        tp = int(np.count_nonzero(found & truth & roi))
        fp = int(np.count_nonzero(found & ~truth & roi))
        fn = int(np.count_nonzero(~found & truth & roi))
        scores[name] = dict(tp=tp, fp=fp, fn=fn, precision=tp / (tp + fp) if tp + fp else None,
                            recall=tp / (tp + fn) if tp + fn else None,
                            iou=tp / (tp + fp + fn) if tp + fp + fn else None)
    return scores


def load_facade_mask_predictor(dino_dir, sam_dir):
    """Load local CPU safetensors; caller must pin/verify the two model directories."""
    from pathlib import Path

    import torch
    from transformers import (AutoModelForZeroShotObjectDetection, AutoProcessor,
                              Sam2Model, Sam2Processor)

    paths = tuple(Path(p).resolve(strict=True) for p in (dino_dir, sam_dir))
    if any(not p.is_dir() or not (p / 'model.safetensors').is_file() for p in paths):
        raise ValueError('expected two local safetensors model directories')
    dino_dir, sam_dir = paths
    load = dict(local_files_only=True, trust_remote_code=False)
    dino_proc = AutoProcessor.from_pretrained(dino_dir, use_fast=False, **load)
    dino = AutoModelForZeroShotObjectDetection.from_pretrained(dino_dir, use_safetensors=True, **load).eval()
    sam_proc = Sam2Processor.from_pretrained(sam_dir, use_fast=False, local_files_only=True)
    # The pinned SAM 2.1 repo has a video config; Transformers extracts its image model.
    sam = Sam2Model.from_pretrained(sam_dir, use_safetensors=True, local_files_only=True).eval()

    @torch.inference_mode()
    def predict(image, prompts, *, threshold=0.25):
        """Union binary SAM masks independently per class; retain every DINO box and score."""
        if image.mode != 'RGB' or not prompts or not 0 < threshold < 1:
            raise ValueError('expected an RGB image, named prompts and a threshold in (0, 1)')
        height, width = image.height, image.width
        masks = {name: np.zeros((height, width), dtype=bool) for name in prompts}
        records = []
        for name, prompt in prompts.items():
            inputs = dino_proc(images=image, text=prompt + '.', return_tensors='pt')
            proposals = dino_proc.post_process_grounded_object_detection(
                dino(**inputs), inputs.input_ids, threshold=threshold, text_threshold=0.25,
                target_sizes=[(height, width)])[0]
            for box, score in zip(proposals['boxes'].tolist(), proposals['scores'].tolist(), strict=True):
                if not all(map(math.isfinite, (*box, score))) or score <= threshold:
                    raise ValueError(f'{name}: invalid detector result')
                x0, y0, x1, y1 = box
                clipped = [max(x0, 0.0), max(y0, 0.0), min(x1, width), min(y1, height)]
                status = 'segmented' if clipped[0] < clipped[2] and clipped[1] < clipped[3] else 'outside_or_empty'
                records.append(dict(label=name, box=box, box_clipped=clipped, score=score, status=status))
        eligible = [r for r in records if r['status'] == 'segmented']
        if len(eligible) > 64:
            raise ValueError('more than 64 boxes in one crop; split the source view explicitly')
        if eligible:
            inputs = sam_proc(images=image, input_boxes=[[r['box_clipped'] for r in eligible]], return_tensors='pt')
            result = sam(pixel_values=inputs.pixel_values, input_boxes=inputs.input_boxes, multimask_output=False)
            if not torch.isfinite(result.pred_masks).all():
                raise ValueError('nonfinite SAM logits')
            segmented = sam_proc.post_process_masks(result.pred_masks, inputs.original_sizes)[0]
            if tuple(segmented.shape) != (len(eligible), 1, height, width):
                raise ValueError('SAM masks are not aligned to detector boxes and image size')
            for row, mask in zip(eligible, segmented[:, 0].numpy(), strict=True):
                row['mask_pixels'] = int(mask.sum())
                masks[row['label']] |= mask
        return masks, records

    return predict
