"""Compact #203 receipt from a finished series folder (+ posthoc.json)."""
import hashlib
import json
from pathlib import Path
import sys

TAGS = ('controls', 'kppnpm', 'starnpm', 'starvpm', 'vatutino')
KEEP = ('mesh', 'geometry_sha256', 'production', 'c1', 'c1_identity', 'witness_counts', 'first_overlap',
        'r202_first_witness', 'overlap_classes', 'closed_riser_faces', 'overlap_dz_max_m')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


folder, dest = Path(sys.argv[1]), Path(sys.argv[2])
finished = json.loads((folder / 'finished.json').read_text(encoding='utf-8'))
receipt = {'finished': finished, 'inputs': json.loads((folder / 'inputs.json').read_text(encoding='utf-8')),
           'cases': {}, 'files_sha256': {}}
for tag in TAGS:
    runs = []
    for repeat in (1, 2, 3):
        path = folder / f'{tag}-{repeat}.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        runs.append({'repeat': repeat, 'wall_s': round(data['wall_s'], 3), 'native_s': round(data['native_s'], 3),
                     'blender': data['blender'], 'rows': [{k: r[k] for k in KEEP} for r in data['rows']]})
        receipt['files_sha256'][path.name] = sha(path)
        receipt['files_sha256'][f'{tag}-{repeat}.facts.json'] = sha(folder / f'{tag}-{repeat}.facts.json')
    walls = sorted(r['wall_s'] for r in runs)
    receipt['cases'][tag] = {'identical_3of3': len({json.dumps(r['rows'], sort_keys=True) for r in runs}) == 1,
                             'wall_median_s': walls[1], 'wall_spread_s': round(walls[2] - walls[0], 3),
                             'rows': runs[0]['rows']}
posthoc = folder / 'posthoc.json'
if posthoc.exists():
    receipt['posthoc_repeat1'] = json.loads(posthoc.read_text(encoding='utf-8'))
    receipt['files_sha256']['posthoc.json'] = sha(posthoc)
dest.write_text(json.dumps(receipt, indent=1, sort_keys=True, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
print(dest, {t: (c['identical_3of3'], c['wall_median_s'], c['wall_spread_s']) for t, c in receipt['cases'].items()})
