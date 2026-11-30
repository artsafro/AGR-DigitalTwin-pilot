from pathlib import Path
from zipfile import ZipFile

import pytest

from run import check_sidecars, inventory, restore, sha


@pytest.mark.parametrize('reject', [None, 'survivor', 'donor', 'extra'])
def test_exact_member_recovery(tmp_path: Path, reject):
    missing, donor = 'Ground.geojson', b'customer bytes'
    org = tmp_path / 'original.zip'
    with ZipFile(org, 'x') as z:
        z.writestr('Ground.fbx', b'fixed mesh')
        z.writestr(missing, donor)
    loss = tmp_path / 'missing.zip'
    with ZipFile(loss, 'x') as z:
        z.writestr('Ground.fbx', b'drift' if reject == 'survivor' else b'fixed mesh')
        if reject == 'extra':
            z.writestr('unrelated.png', b'decoy')
    recovered = tmp_path / 'recovered.zip'
    args = (loss, inventory(org), missing, b'wrong' if reject == 'donor' else donor, recovered)
    if reject:
        with pytest.raises(ValueError, match='inventory|donor'):
            restore(*args)
        assert not recovered.exists()
    else:
        restore(*args)
        assert inventory(recovered) == inventory(org)
    assert inventory(org)[missing] == sha(donor)
    assert missing not in inventory(loss)


@pytest.mark.parametrize('sidecar', ['Ground.build.json', 'package_report.json', 'Ground.zip.delivery.json'])
def test_sidecars_must_be_absent_or_pinned(tmp_path, sidecar):
    target = tmp_path / 'Ground.zip'
    check_sidecars(target)
    (tmp_path / sidecar).write_bytes(b'original')
    with pytest.raises(ValueError, match='unpinned'):
        check_sidecars(target)
    if sidecar == 'Ground.zip.delivery.json':
        check_sidecars(target, sha(b'original'))
        with pytest.raises(ValueError, match='mismatch'):
            check_sidecars(target, sha(b'decoy'))
