"""Reuse immutable R237 FBX export / official validation driver with one isolated variant."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PRIOR = 'a8e1f790eb7cf3b8ac426b3119d28a304fef663e'
PREFIX = 'docs/research/autoresearch-delivery-package-r237'


def blob(name):
    return subprocess.check_output(['git', 'show', f'{PRIOR}:{PREFIX}/{name}'], cwd=ROOT).decode()


def replace(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def main():
    out = Path(sys.argv[1]).resolve()
    assert not out.exists()
    harness = out.with_name(out.name + '-harness')
    harness.mkdir()
    arm = blob('arm.py')
    arm = replace(arm, "if arm in ('C', 'K'):", "if arm in ('B', 'C'):")
    arm = replace(arm, "    before_look = render('P') if arm == 'C' else None\n", '')
    arm = replace(arm, "    flat = ns['flatten_soft_violations'](el, 40)", f"""    flat = ns['flatten_soft_violations'](el, 40)
    sys.path.insert(0, {str(HERE)!r})
    from residual import apply, indexed_hash
    facts['indexed_before'] = indexed_hash(el)
    if arm == 'C':
        before_look = render('B')
        facts['residual'] = apply(el, root)
    facts['indexed_after'] = indexed_hash(el)""")
    (harness / 'arm.py').write_text(arm, encoding='utf-8')
    run = blob('run.py')
    run = replace(run, "ARMS = ('O', 'P', 'C', 'K')", "ARMS = ('O', 'P', 'B', 'C')")
    run = replace(run, "for arm in ('P', 'C', 'K'):", "for arm in ('P', 'B', 'C'):")
    run = replace(run, 'ROOT = Path(__file__).resolve().parents[3]', f'ROOT = Path({str(ROOT)!r})')
    run = replace(run, "'--python', str(Path(__file__).with_name('arm.py')),", f"'-Y', '--python', {str(harness / 'arm.py')!r},")
    (harness / 'driver.py').write_text(run, encoding='utf-8')
    sys.argv[1] = str(out)
    exec(compile(run, str(harness / 'driver.py'), 'exec'), {'__name__': '__main__'})
    receipt = json.loads((out / 'receipt.json').read_text(encoding='utf-8'))
    arms = receipt['arms']
    assert arms['B']['indexed_before'] == arms['B']['indexed_after'] == arms['C']['indexed_before'] == arms['C']['indexed_after']
    assert all(arms['B']['after'][k] == arms['C']['after'][k] for k in arms['B']['after'] if not k.endswith('_GroundEl'))
    assert len(receipt['runs']) == 12


if __name__ == '__main__':
    main()
