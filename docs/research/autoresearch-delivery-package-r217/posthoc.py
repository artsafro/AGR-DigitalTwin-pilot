"""#217 post-hoc transfer (NOT in the frozen contract): census-found UCX n-gon VPM packages, orig vs step.

uv run --offline --locked python docs/research/autoresearch-delivery-package-r217/posthoc.py NEW_EMPTY_DIR
"""
import hashlib, json, shutil, statistics, sys, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fbx_tri as F  # noqa: E402
from run import EV, call, rezip, summarise, mesh, area_volume  # noqa: E402

CASES = {  # zip relative to EV, SHA-256 pinned at first post-hoc run
    'AC04': ('tec26-oks/AC04/build-v003/packages/SM_Los_1.zip', None),
    'AC05': ('562-tec26-oks-ac05-build-v004/package-vpm/SM_Bmpp_1.zip', None),
    'AC07': ('tec26-oks/AC07/build-v006/SM_Prg_2.zip', None),
}


def main(out):
    t0 = time.monotonic()
    out.mkdir(parents=True, exist_ok=False)
    deadline = time.monotonic() + 600
    res = {}
    for key, (rel, _) in CASES.items():
        src = EV / rel
        h = hashlib.sha256(src.read_bytes()).hexdigest()
        zf = zipfile.ZipFile(src)
        member = next(n for n in zf.namelist() if n.lower().endswith('.fbx'))
        orig = zf.read(member)
        fixed, reps = F.triangulate(orig, only=lambda n: n.startswith('UCX_'))
        arms = {}
        for label in ('orig', 'fixed'):
            d = out / key / 'inputs' / label
            d.mkdir(parents=True)
            arms[label] = d / src.name
            shutil.copyfile(src, arms[label]) if label == 'orig' else rezip(src, arms[label], member, fixed)
        mo, mf = mesh(orig), mesh(fixed)
        geo = {n: {'vertices_identical': mo[n][0] == mf[n][0],
                   'area_volume_before': area_volume(*mo[n][:2]), 'area_volume_after': area_volume(*mf[n][:2]),
                   'render_bytes_identical': None if n.startswith('UCX_') else
                   b''.join(b''.join(c.props) for c in mo[n][2].children) == b''.join(b''.join(c.props) for c in mf[n][2].children)}
               for n in mo}
        rounds = []
        for i in range(1, 4):
            row = {}
            for label in ('orig', 'fixed'):
                code, rep, secs = call(['uv', 'run', '--offline', '--locked', 'agr', 'validate', str(arms[label]),
                                        '--scene', '--profile', 'vpm', '--json'], out / key / f'{label}-{i}', deadline)
                row[label] = summarise(rep) | {'exit': code, 'seconds': secs}
            rounds.append(row)
        if hashlib.sha256(src.read_bytes()).hexdigest() != h:
            raise ValueError(f'{rel} changed')
        fails = {k: [r[k]['failed'] for r in rounds] for k in ('orig', 'fixed')}
        res[key] = {'zip': rel, 'sha256': h, 'fixed_zip_sha256': hashlib.sha256(arms['fixed'].read_bytes()).hexdigest(),
                    'step': [(r['geometry'], r['action'], r.get('degrees_before'), r.get('max_off_plane_m'))
                             for r in reps if r['action'] != 'unchanged_all_triangles'],
                    'failed': fails, 'median': {k: statistics.median(v) for k, v in fails.items()},
                    'paired_delta': [b - a for a, b in zip(fails['orig'], fails['fixed'])],
                    'failing_findings': {k: rounds[0][k]['failing_findings'] for k in ('orig', 'fixed')},
                    'stable': len({json.dumps({k: (x[k]['states'], x[k]['failing_findings']) for k in x}, sort_keys=True)
                                   for x in rounds}) == 1,
                    'V004_identical': all(r['orig']['V004'] == r['fixed']['V004'] for r in rounds),
                    'V010_identical': all(r['orig']['V010'] == r['fixed']['V010'] for r in rounds),
                    'geometry': geo}
    res['seconds'] = round(time.monotonic() - t0, 3)
    (out / 'posthoc.json').write_text(json.dumps(res, indent=1, default=str), encoding='utf-8')
    for k in CASES:
        r = res[k]
        print(k, r['median'], r['paired_delta'], r['stable'], r['V004_identical'], r['V010_identical'],
              r['failing_findings'], len(r['step']),
              all(g['vertices_identical'] for g in r['geometry'].values()),
              all(g['render_bytes_identical'] in (None, True) for g in r['geometry'].values()),
              max(abs(g['area_volume_before'][1] - g['area_volume_after'][1]) for g in r['geometry'].values()))
    print('seconds', res['seconds'])


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
