"""#217 collateral census: parse->serialise parity and step outcome on every non-Sokolniki FBX on Drive."""
import hashlib, json, sys, time, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fbx_tri as F

ROOT = Path('G:/Мой диск/AGR-evidence')
CAP = 900.0


def main(out_path):
    t0 = time.monotonic()
    zips = sorted(p for p in ROOT.rglob('*.zip')
                  if 'soko' not in str(p).lower() and 'Scripts from Telegram' not in str(p))
    seen, rows, stopped = {}, [], False
    for z in zips:
        if time.monotonic() - t0 > CAP:
            stopped = True
            break
        try:
            zf = zipfile.ZipFile(z)
            names = [i for i in zf.infolist() if i.filename.lower().endswith('.fbx')]
        except Exception as e:
            rows.append({'zip': str(z.relative_to(ROOT)), 'error': f'zip: {e}'})
            continue
        for info in names:
            data = zf.read(info)
            sha = hashlib.sha256(data).hexdigest()
            row = {'zip': str(z.relative_to(ROOT)), 'fbx': info.filename, 'sha256': sha, 'bytes': len(data)}
            if sha in seen:
                row['duplicate_of'] = seen[sha]
                rows.append(row)
                continue
            seen[sha] = f"{row['zip']}!{info.filename}"
            try:
                doc = F.parse(data)
                row['version'] = doc['version']
                row['parity'] = F.serialise(doc) == data
                new, reps = F.triangulate(data)
                row['changed'] = new != data
                row['geoms'] = [r for r in reps if r['action'] != 'unchanged_all_triangles']
                row['n_geoms'] = len(reps)
            except Exception as e:
                row['error'] = f'{type(e).__name__}: {e}'
            rows.append(row)
    uniq = [r for r in rows if 'duplicate_of' not in r and 'fbx' in r]
    summary = {
        'zips_scanned': len({r['zip'] for r in rows}), 'zips_total': len(zips), 'budget_stop': stopped,
        'unique_fbx': len(uniq), 'parity_ok': sum(1 for r in uniq if r.get('parity')),
        'parse_errors': sum(1 for r in uniq if 'error' in r),
        'with_ngons': sum(1 for r in uniq if r.get('geoms')),
        'triangulated_geoms': sum(1 for r in uniq for g in r.get('geoms', []) if g['action'] == 'triangulated'),
        'refused_geoms': sum(1 for r in uniq for g in r.get('geoms', []) if g['action'].startswith('refused')),
        'seconds': round(time.monotonic() - t0, 3),
    }
    Path(out_path).write_text(json.dumps({'summary': summary, 'rows': rows}, ensure_ascii=False, indent=1),
                              encoding='utf-8')
    print(json.dumps(summary))
    for r in uniq:
        if r.get('geoms') or 'error' in r or not r.get('parity', True):
            print(r['zip'], r['fbx'], r.get('error', ''), r.get('parity'),
                  [(g['geometry'][:40], g['action'], g.get('degrees_before'), round(g.get('max_off_plane_m', 0), 6))
                   for g in r.get('geoms', [])][:4])


if __name__ == '__main__':
    main(sys.argv[1])
