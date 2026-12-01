"""Compact frozen prediction table from a preflight output: python freeze.py PRE_DIR OUT_JSON."""
import json
import sys
from pathlib import Path

d = json.loads((Path(sys.argv[1]) / 'predictions.json').read_text(encoding='utf-8'))
rows = [{'sha256': r['sha256'], 'rel': r['rel'], 'profile': r['profile'], 'stratum': r['stratum'],
         'class': r['class'], 'totals': r['totals'], 'prediction': r['prediction'],
         'after_sha256': r.get('arms', {}).get('after', [None, None])[1]} for r in d['rows']]
out = {k: d[k] for k in ('fan', 'ownership', 'corpus', 'driver_sha256', 'head')} | {'rows': rows}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
