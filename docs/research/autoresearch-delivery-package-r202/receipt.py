"""Summarize observed rounds without promoting incomplete lanes to a pass."""
import json
from pathlib import Path
from statistics import median
import sys

from run import CASES, digest, write


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def collect(folder):
    result = {}
    rays_path = folder / 'rays.json'
    rays = load(rays_path) if rays_path.is_file() else {}
    for tag in ('controls', *CASES):
        rows = []
        for i in range(1, 4):
            p = folder / f'{tag}-{i}.json'
            if p.is_file():
                rows.append((i, load(p), digest(p)))
        values = [row['rows'] for _, row, _ in rows]
        walls = [round(row['wall_s'], 3) for _, row, _ in rows]
        result[tag] = {'repeats': [i for i, _, _ in rows], 'wall_s': walls,
                       'median_s': median(walls) if len(walls) == 3 else None,
                       'spread_s': round(max(walls) - min(walls), 3) if len(walls) == 3 else None,
                       'blender': sorted({row['blender'] for _, row, _ in rows}),
                       'identical_verdict_and_geometry_3_of_3': len(values) == 3 and values[0] == values[1] == values[2],
                       'findings_per_run': values if values and any(v != values[0] for v in values) else None,
                       'first_findings': values[0] if values else None,
                       'repeat_report_sha256': [sha for _, _, sha in rows],
                       'ray_readback': rays.get(tag)}
    return {'inputs': load(folder / 'inputs.json'), 'cases': result,
            'series_finished': load(folder / 'finished.json') if (folder / 'finished.json').is_file() else None}


if __name__ == '__main__':
    output = Path(sys.argv[1])
    inputs = [Path(d) for d in sys.argv[2:]]
    write(output, {d.name: collect(d) for d in inputs})
