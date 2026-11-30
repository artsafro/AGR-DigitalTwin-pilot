"""new-case: AC09-only offline OBSERVE replay for the shared finish painter (#2144)."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
JOB = REPO / 'jobs/TEC26-OKS/AC09'

PROMPTS = {'window': 'window', 'glazing': 'glass pane', 'curtain_wall': 'curtain wall',
           'blue_finish': 'blue wall cladding', 'door': 'grey door', 'plinth': 'grey plinth'}
MATERIALS = {'window': 3, 'glazing': 6, 'blue_finish': 2, 'door': 4, 'plinth': 1}
CAPTIONS = {'window': 'Окно', 'glazing': 'Стекло окна', 'curtain_wall': 'Витраж',
            'blue_finish': 'Синяя отделка', 'door': 'Дверь', 'plinth': 'Цоколь'}
COLORS = dict(zip(PROMPTS, ('#f9d955', '#20edff', '#ff55b9', '#3263ff', '#ff7f33', '#969999'), strict=True))
INPUTS = {
    'slide53.png': '718b225fb167a2f580972de5bd5ba8b939a6a4d768a7fe9e836ea00996e773da',
    'max-dump-009.json': 'cf81961285d3813b2c774f62dd676e0cf81b703ea494084348462dbb38d3d010',
    'geometry-173.json': 'ce6fd49309266e1b7f3ff22ab529d89fcdbdd42bb941c0bfa333ae87af387c75',
    'geometry-369.json': 'c2c54938c8f97573bcc307d5a1499939307784c6db06b1dd46bfae1814565abd',
}
DINO_THRESHOLD = 0.50


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def snapshot(paths, *, expected=None):
    hashes, identities = {}, set()
    for path in paths:
        with path.open('rb') as f:
            stat = os.fstat(f.fileno())
            identity = stat.st_dev, stat.st_ino
            if identity in identities:
                raise ValueError(f'duplicate evidence file: {path}')
            identities.add(identity)
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        if expected is not None and expected.get(path) != digest:
            raise ValueError(f'changed or unpinned evidence: {path}')
        hashes[path] = digest
    if expected is not None and expected != hashes:
        raise ValueError('partial evidence inventory')
    return hashes


def reserve_output(root, name):
    if not re.fullmatch(r'run-v[0-9]{3,}', name):
        raise ValueError('output must be a new run-vNNN directory')
    path = root.resolve(strict=True) / name
    path.mkdir(exist_ok=False)
    return path


def rasterize(triangles, shape):
    """Nearest source-face index per pixel centre, largest depth towards viewer."""
    height, width = shape
    owner = np.full(shape, -1, dtype=np.int32)
    depth = np.full(shape, -np.inf)
    for idx, verts in triangles:
        if verts.shape != (3, 3) or not np.isfinite(verts).all():
            raise ValueError(f'nonfinite or malformed projected face {idx}')
        x, y, d = verts.T
        x0, y0 = max(0, int(np.floor(x.min()))), max(0, int(np.floor(y.min())))
        x1, y1 = min(width, int(np.ceil(x.max()))), min(height, int(np.ceil(y.max())))
        det = (x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])
        if x1 <= x0 or y1 <= y0 or abs(det) < 1e-10:
            continue
        gy, gx = np.ogrid[y0:y1, x0:x1]
        dx, dy = gx + 0.5 - x[0], gy + 0.5 - y[0]
        u = (dx * (y[2] - y[0]) - dy * (x[2] - x[0])) / det
        v = (dy * (x[1] - x[0]) - dx * (y[1] - y[0])) / det
        dz = d[0] + u * (d[1] - d[0]) + v * (d[2] - d[0])
        zbuf, ids = depth[y0:y1, x0:x1], owner[y0:y1, x0:x1]
        pick = (u >= -1e-10) & (v >= -1e-10) & (u + v <= 1 + 1e-10)
        pick &= (dz > zbuf + 1e-8) | ((dz >= zbuf - 1e-8) & (idx < ids))
        zbuf[pick], ids[pick] = dz[pick], idx
    return owner


def load_faces(inputs):
    nodes = {n['handle']: n for n in read_json(inputs / 'max-dump-009.json')['nodes']}
    keys, mids, triangles = [], [], []
    for handle in (173, 369):
        node, tri = nodes[handle], read_json(inputs / f'geometry-{handle}.json')
        if node['vertices'] != tri['vertices']:
            raise ValueError(f'{handle}: source polygon and triangle vertex inventory differs')
        vertices = np.asarray(node['vertices'], dtype=float)
        lookup = list(zip(map(set, node['faces']), node['mat_ids'], strict=True))
        matched = set()
        for corners, mid in zip(tri['triangles'], tri['material_ids'], strict=True):
            ids = [i for i, (f, m) in enumerate(lookup) if m == mid and set(corners) <= f]
            if len(ids) != 1:
                raise ValueError(f'{handle}: no unique source polygon for triangle {corners}')
            matched.add(ids[0])
            triangles.append((len(keys) + ids[0], vertices[corners]))
        if matched != set(range(len(lookup))):
            raise ValueError(f'{handle}: partial source face coverage in triangulation')
        keys.extend(f'{handle}:{i}' for i in range(len(lookup)))
        mids.extend(node['mat_ids'])
    return keys, np.array(mids), triangles, np.array(nodes[173]['vertices'])


def project_view(data, triangles, main_vertices, shape):
    bx0, _, bx1, base = data['body']
    cx, cy = data['crop'][:2]
    nx, ny = data['outward']
    right = np.array([-ny, nx])
    across = main_vertices[:, :2] @ right
    origin = (across.max() + across.min()) / 2
    ppm = (bx1 - bx0) / data['width_m']
    # Slide ±0 datum, outward axis and body width are frozen before inference.
    # In particular, do not stretch the 2.567 m source roof to the slide top.
    projected = []
    for idx, v in triangles:
        x = (v[:, :2] @ right - origin) * ppm + (bx0 + bx1) / 2 - cx
        y = base - cy - v[:, 2] * ppm
        z = v[:, :2] @ [nx, ny]
        projected.append((idx, np.stack((x, y, z), axis=1)))
    return rasterize(projected, shape)


def manual_masks(view, shape):
    x, y = view['crop'][:2]
    for key in ('window', 'glazing', 'door', 'plinth', 'body'):
        boxes = [view[key]] if key == 'body' else view[key]
        for l, t, r, b in boxes:
            if not (0 <= l - x < r - x <= shape[1] and 0 <= t - y < b - y <= shape[0]):
                raise ValueError(f'{key}: annotation outside explicit crop')
    masks = {key: np.zeros(shape, dtype=bool) for key in PROMPTS}
    for key in ('window', 'glazing', 'door', 'plinth'):
        for l, t, r, b in view[key]:
            masks[key][t-y:b-y, l-x:r-x] = True
    l, t, r, b = view['body']
    masks['blue_finish'][t-y:b-y, l-x:r-x] = True
    masks['blue_finish'] &= ~(masks['window'] | masks['door'] | masks['plinth'])
    return masks


def current_reading(owner, mids, view):
    visible_ids = np.where(owner >= 0, mids[owner], 0)
    above_zero = (np.arange(owner.shape[0])[:, None] + 0.5) < view['body'][3] - view['crop'][1]
    return {'window': np.isin(visible_ids, (3, 5, 6)), 'glazing': visible_ids == 6,
            'curtain_wall': np.zeros_like(owner, dtype=bool),
            'blue_finish': (visible_ids == 2) | ((visible_ids == 1) & above_zero),
            'door': visible_ids == 4, 'plinth': (visible_ids == 1) & ~above_zero}


def mask_panel(size, layers, colors):
    """Flat evidence image: the customer raster is never an input to publication."""
    result = Image.new('RGB', size, '#f8f9fa')
    overlaps = np.zeros((size[1], size[0]), dtype=np.int32)
    yy, xx = np.ogrid[:size[1], :size[0]]
    for key, mask in layers.items():
        if key == 'window' and 'glazing' in layers:
            mask = mask & ~layers['glazing']
        result.paste(Image.new('RGB', size, colors[key]), mask=Image.fromarray(mask))
        overlaps += mask
    result.paste('#311529', (0, 0, *size), mask=Image.fromarray((overlaps > 1) & ((xx + yy) % 6 < 2)))
    return result


def png_bytes(image):
    out = io.BytesIO()
    image.save(out, format='PNG')
    return out.getvalue()


def comparison_sheet(rows, font_path=None):
    width = max(row[1][0].width for row in rows)
    font = ImageFont.truetype(str(font_path) if font_path else 'DejaVuSans.ttf', 16)
    headings = ['Ручная разметка слайда 53', 'Текущие ID модели', 'DINO + SAM2', 'Предложение ID']
    page = Image.new('RGB', (4 * (width + 8), 112 + sum(29 + panels[0].height for _, panels in rows)), '#eef2f6')
    draw = ImageDraw.Draw(page)
    draw.text((8, 5), 'АС.09 · Только наблюдение: модели не изменены', fill='black', font=font)
    for i, title in enumerate(headings):
        draw.text((i * (width + 8) + 4, 30), title, fill='black', font=font)
    y = 56
    for label, panels in rows:
        draw.text((6, y), label, fill='black', font=font)
        for i, panel in enumerate(panels):
            page.paste(panel, (i * (width + 8) + 4, y + 22))
        y += 29 + panels[0].height
    for i, key in enumerate(PROMPTS):
        x = i * (page.width // len(PROMPTS)) + 6
        draw.rectangle((x, y + 7, x + 14, y + 21), fill=COLORS[key])
        suffix = f' / ID {MATERIALS[key]}' if key in MATERIALS else ' / нет ID'
        draw.text((x + 19, y + 4), CAPTIONS[key] + suffix, fill='black', font=font)
    draw.text((6, y + 26), 'Штриховка: пересечение классов; пусто в предложении: нет уверенного ID.',
              fill='black', font=font)
    return page


def dump(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')


def merge_proposals(views):
    if not views:
        raise ValueError('empty view inventory')

    def identity(row):
        return row['face'], row['source_material_id']

    inventory = list(map(identity, next(iter(views.values()))))
    if not inventory or len({key for key, _ in inventory}) != len(inventory) or any(
        list(map(identity, rows)) != inventory for rows in views.values()
    ):
        raise ValueError('inconsistent source face inventory across views')
    result = []
    for i, (face, mid) in enumerate(inventory):
        votes = {view: rows[i]['material_id'] for view, rows in views.items() if rows[i]['material_id'] is not None}
        unique = set(votes.values())
        if len(unique) == 1:
            candidate, reason = next(iter(unique)), None
        elif unique:
            candidate, reason = None, 'conflicting_views'
        else:
            candidate = None
            reason = ('insufficient_exclusive_support' if any(rows[i]['visible_pixels'] for rows in views.values())
                      else 'not_visible')
        result.append(dict(face=face, source_material_id=mid, material_id=candidate, reason=reason, votes=votes))
    return result


def run(root, name, font_path=None):
    sys.path.insert(0, str(REPO))
    from tools.derive import finish_painter as painter

    root = root.resolve(strict=True)
    if root.is_relative_to(REPO) or not re.fullmatch(r'run-v[0-9]{3,}', name):
        raise ValueError('use a new run-vNNN output under an external staging root')
    if os.path.lexists(root / name):
        raise FileExistsError(root / name)
    inputs = root / 'inputs'
    lock_file = JOB / 'facade_mask_models.json'
    ref_file = JOB / 'facade_mask_reference.json'
    recipe = snapshot([lock_file, ref_file])
    lock = read_json(lock_file)
    expected = {inputs / filename: digest for filename, digest in INPUTS.items()}
    for model, spec in lock.items():
        directory = root / 'models' / model
        extras = {p.name for p in directory.iterdir()} - spec['files'].keys() - {'.cache'}
        if extras:
            raise ValueError(f'{model}: unpinned files {sorted(extras)}')
        expected.update({directory / filename: sha for filename, (_, sha) in spec['files'].items()})
    expected.update(recipe)
    snapshot(expected, expected=expected)
    reference = read_json(ref_file)
    if reference['slide_sha256'] != INPUTS['slide53.png']:
        raise ValueError('reference is bound to a different slide')
    source = Image.open(inputs / 'slide53.png').convert('RGB')
    keys, mids, tris, verts = load_faces(inputs)

    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
    import torch
    torch.set_num_threads(4)
    start = time.perf_counter()
    predict = painter.load_facade_mask_predictor(root / 'models/dino', root / 'models/sam')
    records, files, by_view, sheet_rows = {}, {}, {}, []
    for label, view in reference['views'].items():
        crop = source.crop(view['crop'])
        shape = (crop.height, crop.width)
        roi = np.ones(shape, dtype=bool)
        reference_masks = manual_masks(view, shape)
        predicted, boxes = predict(crop, PROMPTS, threshold=DINO_THRESHOLD)
        owner = project_view(view, tris, verts, shape)
        metric = painter.facade_mask_metrics
        material_masks = {key: predicted[key] for key in MATERIALS}
        # The window envelope includes its glazing; do not count pane pixels as frame evidence.
        material_masks['window'] = predicted['window'] & ~predicted['glazing']
        faces = painter.observe_facade_materials(owner, keys, material_masks, MATERIALS)
        for face, mid in zip(faces, mids, strict=True):
            face['source_material_id'] = int(mid)
        predicted_ids = np.array([row['material_id'] or 0 for row in faces])
        per_pixel = np.where(owner >= 0, predicted_ids[owner], 0)
        colored = {key: per_pixel == mid for key, mid in MATERIALS.items()}
        baseline = current_reading(owner, mids, view)
        sheet_rows.append((view['label'], [mask_panel(crop.size, m, COLORS)
                                          for m in (reference_masks, baseline, predicted, colored)]))
        for prefix, masks in (('prediction', predicted), ('reference', reference_masks)):
            for key, mask in masks.items():
                files[f'{prefix}-{label}-{key}.png'] = png_bytes(Image.fromarray(mask).convert('L'))
        files[f'faces-{label}.json'] = dump(faces)
        by_view[label] = faces
        records[label] = dict(crop=view['crop'], registration={k: view[k] for k in ('body', 'outward', 'width_m')},
                              metrics=metric(predicted, reference_masks, roi), boxes=boxes,
                              baseline=metric(baseline, reference_masks, roi))
        print(f'{label}: {len(boxes)} boxes; {sum(row["material_id"] is not None for row in faces)}/{len(faces)} proposed',
              flush=True)
        if label == 'south':
            mirrored, _ = predict(crop.transpose(Image.Transpose.FLIP_LEFT_RIGHT), PROMPTS, threshold=DINO_THRESHOLD)
            partial_x = (crop.width + 1) // 2
            part, _ = predict(crop.crop((0, 0, partial_x, crop.height)), PROMPTS, threshold=DINO_THRESHOLD)
            records[label]['stress'] = {
                'mirror_undone_for_scoring': metric({k: v[:, ::-1] for k, v in mirrored.items()}, reference_masks, roi),
                'untitled_partial_left': metric(part, {k: v[:, :partial_x] for k, v in reference_masks.items()},
                                                roi[:, :partial_x]),
                'projection': 'withheld: no independent orientation/identity on transformed inputs',
            }
    files['proposal.png'] = png_bytes(comparison_sheet(sheet_rows, font_path))
    files['faces-combined.json'] = dump(merge_proposals(by_view))
    files['metrics.json'] = dump(dict(mode='observe', schema=1, source_size=source.size, source_sha256=INPUTS['slide53.png'],
                                      prompts=PROMPTS, material_id_candidates=MATERIALS,
                                      omitted_from_projection={'curtain_wall': 'no approved source material ID'},
                                      dino_threshold=DINO_THRESHOLD, inputs=INPUTS, models=lock,
                                      reference_sha256=recipe[ref_file], model_lock_sha256=recipe[lock_file],
                                      runtime_seconds=time.perf_counter()-start, views=records))
    snapshot(expected, expected=expected)
    out = reserve_output(root, name)
    sums = ''.join(f'{hashlib.sha256(raw).hexdigest()}  {file}\n' for file, raw in sorted(files.items()))
    for file, raw in [*files.items(), ('SHA256SUMS.txt', sums.encode('ascii'))]:
        with (out / file).open('xb') as f:
            f.write(raw)
    print(out, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('version')
    parser.add_argument('--font', type=Path, help='explicit Cyrillic TrueType font path')
    args = parser.parse_args()
    run(args.root, args.version, args.font)


if __name__ == '__main__':
    main()
