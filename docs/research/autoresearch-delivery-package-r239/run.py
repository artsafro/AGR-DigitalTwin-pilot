"""R239 driver (OBSERVE): reuse the immutable R237 arm/run blobs with the frozen weld variant.

    uv run --offline --locked python docs/research/autoresearch-delivery-package-r239/run.py NEW_OUT
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = 'a8e1f790eb7cf3b8ac426b3119d28a304fef663e'
PREFIX = 'docs/research/autoresearch-delivery-package-r237'
VARIANT = """if arm in ('C', 'K', 'KC'):
    sys.path.insert(0, {here!r})
    import weld as r239
    if arm in ('K', 'KC'):
        facts['injected'] = r239.inject(bpy.data.objects[f'SM_{{A}}_GroundElGlass'])
    if arm in ('C', 'KC'):
        before_look = render('base')
        facts['weld'] = {{o.name: r239.weld(o, root) for o in meshes}}
        after_look = render('weld')
        facts['look_diff_pct'] = [float((np.abs(pixels(p) - pixels(c)).max(axis=2) > 8 / 255).mean() * 100)
                                  for p, c in zip(before_look, after_look)]

"""


def blob(name):
    return subprocess.check_output(['git', 'show', f'{PRIOR}:{PREFIX}/{name}'], cwd=ROOT).decode()


def replace(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def main():
    out = Path(sys.argv[1]).resolve()
    assert not out.exists()
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True, cwd=ROOT).strip()
    harness = out.with_name(out.name + '-harness')
    harness.mkdir()
    arm = blob('arm.py')
    a, b = arm.index("if arm in ('C', 'K'):"), arm.index("facts['after'] =")
    arm = arm[:a] + VARIANT.format(here=str(HERE)) + arm[b:]
    (harness / 'arm.py').write_text(arm, encoding='utf-8')
    run = blob('run.py')
    run = replace(run, "HEAD_VALIDATOR = 'd12a952b89b5fc9dbdc6af705a0b2492f0ea8e50'", f'HEAD_VALIDATOR = {head!r}')
    run = replace(run, "ARMS = ('O', 'P', 'C', 'K')", "ARMS = ('P', 'C', 'K', 'KC')")
    run = replace(run, "    (out / 'O').mkdir(parents=True)\n    zips['O'] = out / 'O' / f'{NAME}.zip'\n"
                       "    shutil.copyfile(zip_in, zips['O'])\n", "    out.mkdir(parents=True)\n")
    run = replace(run, "for arm in ('P', 'C', 'K'):", "for arm in ARMS:")
    run = replace(run, 'ROOT = Path(__file__).resolve().parents[3]', f'ROOT = Path({str(ROOT)!r})')
    run = replace(run, "'--python', str(Path(__file__).with_name('arm.py')),", f"'-Y', '--python', {str(harness / 'arm.py')!r},")
    (harness / 'driver.py').write_text(run, encoding='utf-8')
    sys.argv[1] = str(out)
    exec(compile(run, str(harness / 'driver.py'), 'exec'), {'__name__': '__main__'})
    receipt = json.loads((out / 'receipt.json').read_text(encoding='utf-8'))
    assert len(receipt['runs']) == 12


if __name__ == '__main__':
    main()
