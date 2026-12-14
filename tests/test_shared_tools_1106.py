"""#1106: `dt derive` / `dt ground` route to one shared tool each; parity with the job scripts; fail-closed inputs.

Pattern: n/a | new-case: parity and fail-closed tests of the #1106 shared tools.
"""
import base64
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.usefixtures("admitted_writer_fixture")
sys.path.insert(0, str(ROOT / "src"))
from dt_ai.cli import shared_tools  # noqa: E402
from dt_ai.cli.main import parser  # noqa: E402
from dt_ai.core import blender_runner  # noqa: E402

PKG_TOOL = ROOT / "tools/derive/package_vpm.py"
ATLAS_TOOL = ROOT / "tools/derive/npm_atlas.py"
TEC26_NOTE = "GeoJSON deferred by the user (2026-10-07, KPP; TEC26 card #559 out of scope) [D224]"


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=ROOT,
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"), **kw)


def snapshot(d):
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(Path(d).rglob("*")) if p.is_file()}


# ---- CLI routing
@pytest.mark.parametrize("kind,step,rel", [("derive", "atlas", "tools/derive/npm_atlas.py"),
                                           ("derive", "package", "tools/derive/package_vpm.py"),
                                           ("ground", "v015", "tools/ground/build_ground_v015.py")])
def test_cli_routes_each_step_to_its_one_shared_tool(kind, step, rel):
    ns = parser().parse_args([kind, step, "--", "a", "--flag"])
    argv = shared_tools.command(ROOT, ns.command, ns.step, ns.args)
    assert argv == [sys.executable, str(ROOT / rel), "a", "--flag"]


def test_npm_step_runs_blender_and_fails_closed_without_it(tmp_path):
    with pytest.raises(ValueError, match="needs Blender"):
        shared_tools.command(ROOT, "derive", "npm", ["m"], None)
    with pytest.raises(ValueError, match="not found"):
        shared_tools.command(ROOT, "derive", "npm", ["m"], str(tmp_path / "no-blender.exe"))
    fake = tmp_path / "blender.exe"
    fake.write_bytes(b"")
    argv = shared_tools.command(ROOT, "derive", "npm", ["m", "s"], str(fake))
    assert argv[0] == str(fake) and "--python-exit-code" in argv
    assert argv[argv.index("--python") + 1] == str(ROOT / "tools/derive/export_npm.py")
    assert argv[-3:] == ["--", "m", "s"]


@pytest.fixture
def fake_blender(tmp_path):
    exe = tmp_path / "fake blender.exe"
    exe.write_bytes(b"not a real executable")
    return str(exe)


@pytest.mark.parametrize("value", [None, "0.25", "900", "1500"])
def test_npm_dispatches_through_runner(monkeypatch, fake_blender, value):
    calls = []

    def runner(script, args, **kw):
        calls.append((script, args, kw))
        return {"stdout": "EXPORT-NPM synthetic\n"}

    monkeypatch.setattr(shared_tools, "run_blender", runner, raising=False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("bypassed run_blender"))
    options = ["--timeout", value] if value is not None else []
    ns = parser().parse_args(["derive", "--blender", fake_blender, *options, "npm", "--", "master", "master"])
    assert shared_tools.run(ROOT, ns) == 0
    (_, args, kw), = calls
    assert args[-2:] == ["master", "master"]
    assert kw["executable"] == fake_blender
    assert kw["timeout"] == (float(value) if value is not None else 900)
    assert Path(kw["cwd"]) == ROOT


@pytest.mark.parametrize("kind", ["exception", "timeout", "nonzero_exit", "stale_json"])
def test_npm_runner_failure_is_one_error_line(monkeypatch, fake_blender, capsys, kind):
    def runner(*args, **kw):
        raise blender_runner.BlenderRunError({"code": kind, "log": "test.log", "message": "first\nsecond"})

    monkeypatch.setattr(shared_tools, "run_blender", runner, raising=False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("bypassed run_blender"))
    monkeypatch.delenv("PYTHONPATH", raising=False)
    ns = parser().parse_args(["derive", "--blender", fake_blender, "npm"])
    assert shared_tools.run(ROOT, ns) == 1
    assert "PYTHONPATH" not in os.environ
    [error] = capsys.readouterr().err.splitlines()
    assert error.startswith("ERROR: ") and kind in error and "test.log" in error


@pytest.mark.parametrize("value", ["", "-1", "0", "nan", "inf", "1e999", "unknown"])
def test_invalid_blender_timeout_is_an_argument_error(value):
    with pytest.raises(SystemExit) as exc:
        parser().parse_args(["derive", f"--timeout={value}", "npm"])
    assert exc.value.code == 2


@pytest.mark.parametrize("kind,step", [("derive", "atlas"), ("ground", "site"), ("place", "site")])
def test_python_steps_keep_plain_subprocess(monkeypatch, kind, step):
    script_args = ["--timeout", "inner"]
    ns = parser().parse_args([kind, step, "--", *script_args])
    expected = shared_tools.command(ROOT, kind, step, script_args)
    monkeypatch.setenv("PYTHONPATH", "inherited")
    monkeypatch.setattr(shared_tools, "run_blender", lambda *a, **kw: pytest.fail("Python used Blender"), raising=False)

    def invoke(argv, **kw):
        assert argv == expected
        assert set(kw) == {"cwd", "env"}
        assert kw["cwd"] == str(ROOT)
        assert kw["env"]["PYTHONPATH"].split(os.pathsep) == [str(ROOT / "src"), "inherited"]
        return SimpleNamespace(returncode=17)

    monkeypatch.setattr(subprocess, "run", invoke)
    assert shared_tools.run(ROOT, ns) == 17
    assert os.environ["PYTHONPATH"] == "inherited"


@pytest.mark.parametrize("mode", ["--help", "--dry-check", "failure", "argument-error", "no-receipt", "receipt-alias"])
def test_blender_child_receives_src_and_isolated_config(monkeypatch, tmp_path, capsys, mode):
    # Run a real Python child through the canonical runner, replacing only the
    # Blender executable/flags at its argv seam. No DCC or delivered assets.
    tool = tmp_path / "tools/derive/export_npm.py"
    tool.parent.mkdir(parents=True)
    tool.write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "if sys.argv[-1] == 'failure': raise SystemExit('synthetic failure')\n"
        "if sys.argv[-1] == 'argument-error': raise SystemExit(2)\n"
        "keys = ('BLENDER_USER_CONFIG', 'BLENDER_USER_SCRIPTS', 'BLENDER_USER_DATAFILES')\n"
        "assert all(Path(os.environ[key]).is_dir() for key in keys)\n"
        "print(json.dumps({'args': sys.argv[sys.argv.index('--') + 1:], "
        "'path': os.environ['PYTHONPATH'], 'dirs': [os.environ[key] for key in keys]}))\n"
        "if sys.argv[-1] == '--help': raise SystemExit(0)\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv("PYTHONPATH", "inherited")
    monkeypatch.setenv("BLENDER_USER_CONFIG", "do not use")

    def command(script, args, **kw):
        if mode == "no-receipt":
            return [sys.executable, "-c", "pass"]
        if mode == "receipt-alias":
            os.link(tool, args[0])
        return [sys.executable, str(script), "--", *map(str, args)]

    monkeypatch.setattr(blender_runner, "blender_command", command)
    ns = parser().parse_args(["derive", "--blender", sys.executable, "npm", "--", mode])
    before = tool.read_bytes()
    status = shared_tools.run(tmp_path, ns)
    stdout, stderr = capsys.readouterr()
    assert tool.read_bytes() == before
    assert os.environ["PYTHONPATH"] == "inherited"
    assert os.environ["BLENDER_USER_CONFIG"] == "do not use"
    if mode not in {"--help", "--dry-check"}:
        assert status == (2 if mode == "argument-error" else 1) and not stdout
        assert ("missing_json" if mode == "no-receipt" else "nonzero_exit") in stderr
    else:
        assert status == 0 and not stderr
        payload = json.loads(stdout)
        assert payload["args"] == [mode]
        assert payload["path"].split(os.pathsep) == [str(tmp_path / "src"), "inherited"]
        assert len(set(payload["dirs"])) == 3 and all(not Path(d).exists() for d in payload["dirs"])


def test_fresh_process_reports_blender_launch_failure(tmp_path, fake_blender):
    r = subprocess.run([sys.executable, "-m", "dt_ai.cli.main", "derive", "--blender", fake_blender, "npm"],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 1
    [error] = r.stderr.splitlines()
    assert error.startswith("ERROR: exception:") and "(log: " in error
    log = Path(error.split("(log: ", 1)[1][:-1])
    assert log.is_file()


@pytest.mark.parametrize("kind,step", [("derive", "uv"), ("ground", "v014"), ("other", "atlas")])
def test_unknown_step_is_an_error_naming_it(kind, step):
    with pytest.raises(ValueError, match=step):
        shared_tools.command(ROOT, kind, step, [])


def test_fresh_process_cli_help_and_job_shim():
    r = run([sys.executable, "-m", "dt_ai.cli.main", "ground", "v015", "--help"])
    assert r.returncode == 0 and "--job-dir" in r.stdout, r.stderr
    shim = run([sys.executable, ROOT / "jobs/VATUTINO-SITE/build_ground_v015.py", "--help"])
    assert shim.returncode == 0 and "--job-dir" in shim.stdout, shim.stderr
    r = run([sys.executable, "-m", "dt_ai.cli.main", "derive", "nope"])
    assert r.returncode != 0


# ---- package: byte parity with the job script + fail-closed
def make_pkg(base, address="Nku_1"):
    pkg = base / f"SM_{address}"
    pkg.mkdir(parents=True)
    fbx = pkg / f"SM_{address}.fbx"
    fbx.write_bytes(b"FBX synthetic")
    thumb = base / "thumbnail_256.jpg"
    thumb.write_bytes(b"\xff\xd8synthetic")
    (base / "export_meta.json").write_text(json.dumps({
        "address": address, "h_otn_model_max_z_m": 3.5, "thumbnail": str(thumb),
        "exported_files": [fbx.name], "exported_sha256": {fbx.name: hashlib.sha256(fbx.read_bytes()).hexdigest()},
    }))
    return pkg


def make_tex(d, address="Nku_1"):
    d.mkdir()
    for n in ("Diffuse_1.1001", "ERM_1.1001", "Normal_1.1001"):
        (d / f"T_{address}_{n}.png").write_bytes(n.encode())
    (d / "T_Other_Diffuse_1.1001.png").write_bytes(b"not ours")
    return d


def test_package_zip_is_byte_identical_to_the_tec26_job_script(tmp_path):
    tex = make_tex(tmp_path / "tex")
    a, b = make_pkg(tmp_path / "job"), make_pkg(tmp_path / "dt")
    for p in (a, b):
        os.utime(p / "SM_Nku_1.fbx", (1_700_000_000, 1_700_000_000))
    rj = run([sys.executable, ROOT / "jobs/TEC26-OKS/scripts/package_vpm.py", a, tex, "--no-geojson"])
    rd = run([sys.executable, PKG_TOOL, b, tex, "--no-geojson", "--deferred-note", TEC26_NOTE])
    assert rj.returncode == 0 and rd.returncode == 0, rj.stderr + rd.stderr
    assert (tmp_path / "job/SM_Nku_1.zip").read_bytes() == (tmp_path / "dt/SM_Nku_1.zip").read_bytes()
    ra = json.loads((tmp_path / "job/package_report.json").read_text(encoding="utf-8"))
    rb = json.loads((tmp_path / "dt/SM_Nku_1.zip.delivery.json").read_text(encoding="utf-8"))  # #1682 sidecar
    ra.pop("zip"), rb.pop("zip")
    payload = (tmp_path / 'dt/SM_Nku_1.zip').read_bytes()
    assert rb.pop('delivered') == {'file': 'SM_Nku_1.zip', 'sha256': hashlib.sha256(payload).hexdigest(),
                                  'size': len(payload)}
    assert rb.pop('summary_ru').count('delivered: SM_Nku_1.zip sha256=') == 1
    assert rb.pop('passed') is False
    assert rb.pop('status') == 'packaged_not_validated'
    binding = rb.pop('export_binding')
    assert binding['records'] == [str(b.parent / 'export_meta.json')]
    with zipfile.ZipFile(tmp_path / 'dt/SM_Nku_1.zip') as packed:
        sha = hashlib.sha256(packed.read('SM_Nku_1.fbx')).hexdigest()
    assert binding['members'] == [{'name': 'SM_Nku_1.fbx', 'recorded_sha256': sha, 'zip_sha256': sha,
                                   'status': 'match', 'recorded_in': binding['records']}]
    assert ra == rb
    names = zipfile.ZipFile(tmp_path / "dt/SM_Nku_1.zip").namelist()
    assert "T_Other_Diffuse_1.1001.png" not in names and len(names) == 4


@pytest.mark.parametrize('address,foreign', [
    ('Nku_1', 'Other'), ('Nku_1', 'Nku_1_Annex'),
    ('Nku_1_Ground', 'Nku_1'), ('Nku_1_Ground', 'Nku_1_Annex_Ground'),
])
def test_package_refuses_foreign_staged_png_before_writes(tmp_path, monkeypatch, address, foreign):
    from tools.derive import package_vpm

    pkg = make_pkg(tmp_path / 'p', address)
    tex = make_tex(tmp_path / 'tex', address)
    (pkg / f'T_{address}_Diffuse_1.1002.png').write_bytes(b'local staged map')
    offending = f'T_{foreign}_Diffuse_1.1002.png'
    (pkg / offending).write_bytes(b'foreign staged map')
    before = snapshot(tmp_path)

    def read_only_open(path, mode='r', **kwargs):
        assert mode in ('r', 'rb'), f'opened output before refusal: {path}'
        return open(path, mode, **kwargs)

    monkeypatch.setattr(package_vpm, 'open', read_only_open, raising=False)
    monkeypatch.setattr(package_vpm.package_core, '_write_zip',
                        lambda *args, **kwargs: pytest.fail('called ZIP writer before refusal'))
    with pytest.raises(ValueError, match=f'foreign VPM texture {offending}'):
        package_vpm.main([str(pkg), str(tex), '--no-geojson'])

    for _ in range(2):
        r = run([sys.executable, '-m', 'dt_ai.cli.agr', 'package-vpm', pkg, tex, '--no-geojson'])
        print(f'{offending}: exit={r.returncode}; {r.stderr.strip()}; '
              f'new files={sorted(set(snapshot(tmp_path)) - set(before))}')
        assert r.returncode == 1 and 'foreign' in r.stderr and offending in r.stderr
        assert snapshot(tmp_path) == before


@pytest.mark.parametrize('malformed', [
    None, 'T_Nku_1_Diffuse_2.png', 'T_Nku_1_diffuse_1.1002.png', 'T_Nku_1_Diffuse_1.100.png',
], ids=['clean', 'missing-udim', 'wrong-map-case', 'truncated-udim'])
def test_package_keeps_matching_staged_png_and_non_png_member(tmp_path, malformed):
    from twinqa.png import vpm_texture_findings

    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    decoy = 'T_Nku_1_Annex_Diffuse_1.1002.png'
    (tex / decoy).write_bytes(b'different address with a common prefix')
    if malformed:
        (tex / malformed).write_bytes(b'local malformed map name')
    # Use a distinct UDIM so the name-case probe doesn't alias this file on Windows.
    staged = 'T_Nku_1_Diffuse_1.1003.png'
    (pkg / staged).write_bytes(b'local staged map')
    non_png = 'T_Other_Diffuse_1.1002.txt'
    (pkg / non_png).write_bytes(b'unrelated non-PNG member')
    before = snapshot(tmp_path)
    r = run([sys.executable, '-m', 'dt_ai.cli.agr', 'package-vpm', pkg, tex, '--no-geojson'])
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(pkg.parent / 'SM_Nku_1.zip') as archive:
        print(f'package members: {archive.namelist()}')
        expected = {
            'SM_Nku_1.fbx', staged, non_png,
            *(f'T_Nku_1_{kind}_1.1001.png' for kind in ('Diffuse', 'ERM', 'Normal')),
        }
        if malformed:
            expected.add(malformed)
        assert set(archive.namelist()) == expected
        assert archive.read(staged) == b'local staged map'
        assert archive.read(non_png) == b'unrelated non-PNG member'
        if malformed:
            assert archive.read(malformed) == b'local malformed map name'
            pngs = {name: archive.read(name) for name in archive.namelist() if name.endswith('.png')}
            profile = {'textures': {'allowed_square_sizes_px': [16], 'flat_placeholder': {'size_px': 32}}}
            findings, _ = vpm_texture_findings(pngs, profile, 'T_Nku_1')
            naming = [(f.status, f.name, f.observed) for f in findings if f.name.startswith('texture ')]
            print(f'V007 naming findings: {naming}')
            assert naming == [('fail', 'texture name', malformed)]
    after = snapshot(tmp_path)
    assert {path: after[path] for path in before} == before


@pytest.mark.parametrize('case,diagnostic', [
    ('changed', 'file changed after export'), ('legacy', 'records no exported FBX'),
    ('no_metadata', 'export_meta.json'), ('extra', 'SM_Extra.fbx: FBX in the package is not recorded'),
    ('missing_member', 'SM_Missing.fbx: recorded in'), ('no_hash', 'no recorded SHA-256'),
    ('partial_hashes', 'must map exactly'), ('conflict', 'different SHA-256'),
])
def test_package_export_binding_refuses_without_writes(tmp_path, case, diagnostic):
    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    fbx = pkg / 'SM_Nku_1.fbx'
    meta_path = pkg.parent / 'export_meta.json'
    meta = json.loads(meta_path.read_text())
    if case == 'changed':
        fbx.write_bytes(b'FBX modified!')  # same length as the recorded bytes
    elif case == 'extra':
        (pkg / 'SM_Extra.fbx').write_bytes(fbx.read_bytes())
    elif case == 'missing_member':
        meta['exported_files'].append('SM_Missing.fbx')
        meta['exported_sha256']['SM_Missing.fbx'] = meta['exported_sha256'][fbx.name]
    elif case in ('legacy', 'no_hash', 'partial_hashes'):
        del meta['exported_sha256']
        if case == 'legacy':
            del meta['exported_files']
        elif case == 'partial_hashes':
            meta['exported_sha256'] = {}
    elif case == 'conflict':
        meta_path = meta_path.rename(pkg / meta_path.name)  # canonical record wins address selection
        other = meta | {'exported_sha256': {fbx.name: '0' * 64}}
        fbx.with_suffix('.fbx.export_meta.json').write_text(json.dumps(other))
    if case == 'no_metadata':
        meta_path.unlink()
    else:
        meta_path.write_text(json.dumps(meta))
    before = snapshot(tmp_path)
    r = run([sys.executable, PKG_TOOL, pkg, tex, '--no-geojson'])
    assert (r.returncode, r.stdout) == (1, '') and diagnostic in r.stderr, (r.stdout, r.stderr)
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize('case', ['match', 'stale', 'duplicate'])
def test_package_binds_light_sidecar_without_using_its_address(tmp_path, case):
    from adapters.max.agr_tools.export_meta import record_export

    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    main = pkg / 'SM_Nku_1.fbx'
    main.with_suffix('.fbx.export_meta.json').write_bytes((pkg.parent / 'export_meta.json').read_bytes())
    (pkg.parent / 'export_meta.json').unlink()
    light = pkg / 'SM_Nku_1_Light.fbx'
    if case == 'duplicate':
        os.link(main, light)
    else:
        light.write_bytes(b'synthetic light')
    record_export(light, source='synthetic fixture')
    if case == 'stale':
        light.write_bytes(b'modified light')
    before = snapshot(tmp_path)
    r = run([sys.executable, '-m', 'dt_ai.cli.agr', 'package-vpm', pkg, tex, '--no-geojson'])
    if case == 'stale':
        assert r.returncode == 1 and f'{light.name}: SHA-256' in r.stderr, (r.stdout, r.stderr)
        assert snapshot(tmp_path) == before
    elif case == 'duplicate':
        assert r.returncode == 1 and f'duplicated input file: {light.name}' in r.stderr, (r.stdout, r.stderr)
        after = snapshot(tmp_path)
        assert all(after[name] == data for name, data in before.items())
        assert not any(name.endswith(('.zip', '.partial', '.delivery.json')) for name in after)
    else:
        assert r.returncode == 0, r.stderr
        report = json.loads((pkg.parent / 'SM_Nku_1.zip.delivery.json').read_text(encoding='utf-8'))
        with zipfile.ZipFile(pkg.parent / 'SM_Nku_1.zip') as packed:
            assert packed.read(light.name) == light.read_bytes()
            assert not any(name.endswith('.export_meta.json') for name in packed.namelist())
        assert [(row['name'], row['status']) for row in report['export_binding']['members']] == [
            (main.name, 'match'), (light.name, 'match'),
        ]


def test_package_rejects_fbx_changed_at_writer_handoff(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(PKG_TOOL.parent))  # also supports the pre-fix script import
    from tools.derive import package_vpm

    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    fbx = pkg / 'SM_Nku_1.fbx'
    write_zip = package_vpm.package_core._write_zip

    def change_then_write(*args, **kwargs):
        fbx.write_bytes(b'FBX modified!')
        return write_zip(*args, **kwargs)

    monkeypatch.setattr(package_vpm.package_core, '_write_zip', change_then_write)
    with pytest.raises(ValueError, match='changed between the export_meta check and the ZIP'):
        package_vpm.main([str(pkg), str(tex), '--no-geojson'])
    assert not any((pkg.parent / name).exists() for name in ('SM_Nku_1.zip', 'SM_Nku_1.zip.partial', 'SM_Nku_1.zip.delivery.json'))


def test_package_binding_rejects_each_single_byte_mutation(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(PKG_TOOL.parent))
    from tools.derive import package_vpm

    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    fbx = pkg / 'SM_Nku_1.fbx'
    original = fbx.read_bytes()
    args = [str(pkg), str(tex), '--no-geojson']
    for offset, value in enumerate(original):
        fbx.write_bytes(original[:offset] + bytes([value ^ 1]) + original[offset + 1:])
        before = snapshot(tmp_path)
        with pytest.raises(ValueError, match='file changed after export'):
            package_vpm.main(args)
        assert snapshot(tmp_path) == before, offset
    fbx.write_bytes(original)
    assert package_vpm.main(args) == 0


def make_package_object(obj):
    obj.write_text(json.dumps({"name": "Test OKS", "placement": {
        "coordinate_system": "SYNTHETIC_LOCAL", "project_zero_m": 170.5,
        "height_system": "unknown", "height_source": {"file": "synthetic", "locator": "test datum"},
        "project_zero_fbx_z_m": 0, "project_zero_fbx_source": {"file": "synthetic", "locator": "FBX origin"},
        "source": {"kind": "synthetic", "reference": "test"}, "status": "proposed"}}), encoding="utf-8")
    return obj


@pytest.mark.parametrize('failure, error, diagnostic', [
    pytest.param('size', ValueError, 'archive exceeds 1 bytes', id='zip-size-limit'),
    pytest.param('hash', ValueError, 'input changed during packaging: SM_Nku_1.fbx', id='zip-member-hash'),
    pytest.param('copy', OSError, 'injected short copy', id='partial-png'),
    pytest.param('geojson', OSError, 'injected short GeoJSON write', id='partial-geojson'),
    pytest.param('receipt', OSError, 'injected receipt failure', id='after-zip-publication'),
])
def test_package_failure_restores_working_copy_and_allows_retry(tmp_path, monkeypatch, failure, error, diagnostic):
    from tools.derive import package_vpm

    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    obj = make_package_object(tmp_path / 'object.json')
    if failure == 'size':
        # copystat propagates the read-only attribute, which prevents unlink on Windows.
        (tex / 'T_Nku_1_Diffuse_1.1001.png').chmod(stat.S_IREAD)
    unrelated = pkg / 'notes.txt'
    unrelated.write_bytes(b'pre-existing notes\r\n')
    before = snapshot(tmp_path)
    listing = sorted(p.name for p in pkg.iterdir())
    args = [str(pkg), str(tex), '--object', str(obj)]
    zip_path = pkg.parent / 'SM_Nku_1.zip'
    report_path = zip_path.with_suffix('.zip.delivery.json')

    def corrupt_archived_fbx(archive, filename, arcname):
        if arcname == 'SM_Nku_1.fbx':
            archive.writestr(arcname, b'different staged bytes')
        else:
            write(archive, filename, arcname)

    def fail_copy(src, dst):
        if dst.name.endswith('ERM_1.1001.png'):
            dst.write(src.read(1))
            raise OSError('injected short copy')
        copy(src, dst)

    def fail_geojson(_body, stream, **_kwargs):
        stream.write('{')
        raise OSError('injected short GeoJSON write')

    def fail_receipt(target, _body):
        assert Path(target).is_file()
        raise OSError('injected receipt failure')

    write = zipfile.ZipFile.write
    copy = package_vpm.shutil.copyfileobj
    with monkeypatch.context() as m:
        if failure == 'size':
            m.setitem(package_vpm.package_core.LIMITS, 'vpm_oks', 1)
        elif failure == 'hash':
            m.setattr(zipfile.ZipFile, 'write', corrupt_archived_fbx)
        elif failure == 'copy':
            m.setattr(package_vpm.shutil, 'copyfileobj', fail_copy)
        elif failure == 'geojson':
            m.setattr(package_vpm.json, 'dump', fail_geojson)
        else:
            m.setattr(package_vpm.package_core, 'write_delivery_report', fail_receipt)
        with pytest.raises(error, match=diagnostic):
            package_vpm.main(args)

    assert sorted(p.name for p in pkg.iterdir()) == listing
    assert snapshot(tmp_path) == before  # includes all inputs; no ZIP, report or .partial anywhere
    assert package_vpm.main(args) == 0  # same version, no manual cleanup
    with zipfile.ZipFile(zip_path) as packed:
        assert packed.read(unrelated.name) == b'pre-existing notes\r\n'
        assert packed.read('SM_Nku_1.geojson') == (pkg / 'SM_Nku_1.geojson').read_bytes()
    assert report_path.is_file()


def test_package_rollback_preserves_target_it_could_not_create(tmp_path, monkeypatch):
    from tools.derive import package_vpm

    pkg = make_pkg(tmp_path / 'p')
    tex = make_tex(tmp_path / 'tex')
    foreign = pkg / 'T_Nku_1_ERM_1.1001.png'
    before = snapshot(tmp_path)
    copy = package_vpm.shutil.copyfileobj

    def create_competing_file(src, dst):
        copy(src, dst)
        if dst.name.endswith('Diffuse_1.1001.png'):
            foreign.write_bytes(b'competing writer')

    monkeypatch.setattr(package_vpm.shutil, 'copyfileobj', create_competing_file)
    with pytest.raises(FileExistsError, match=foreign.name):
        package_vpm.main([str(pkg), str(tex), '--no-geojson'])
    assert snapshot(tmp_path) == before | {str(foreign.relative_to(tmp_path)): b'competing writer'}


def test_package_geojson_takes_object_values_not_job_constants(tmp_path):
    tex = make_tex(tmp_path / "tex")
    pkg = make_pkg(tmp_path / "p")
    obj = make_package_object(tmp_path / "object.json")
    r = run([sys.executable, PKG_TOOL, pkg, tex, "--object", obj])
    assert r.returncode == 0, r.stderr
    geo = json.loads((pkg / "SM_Nku_1.geojson").read_text(encoding="utf-8"))
    props = geo["features"][0]["properties"]
    assert props["name"] == "Test OKS" and props["h_relief"] == 170.5 and props["h_abs"] == 174.0
    assert props["imageBase64"] == base64.b64encode(b"\xff\xd8synthetic").decode()
    assert geo["features"][0]["geometry"]["coordinates"] == [None, None]


@pytest.mark.parametrize("case", ["no_object", "nan", "inf", "bool", "unknown_key", "missing_name", "empty_name",
                                  "stale_geojson", "existing_zip", "existing_report", "tex_alias", "no_textures",
                                  "no_fbx", "zip_input_alias", "report_input_alias", "foreign_partial"])
def test_package_fails_closed_and_writes_nothing(tmp_path, case):
    tex = make_tex(tmp_path / "tex")
    pkg = make_pkg(tmp_path / "p")
    obj = tmp_path / "object.json"
    data = {"name": "X", "h_relief": 1.0}
    args = ["--object", obj]
    if case == "no_object":
        args = []
    elif case in ("nan", "inf"):
        obj.write_text('{"name": "X", "h_relief": %s}' % ("NaN" if case == "nan" else "Infinity"))
    elif case == "bool":
        data["h_relief"] = True
    elif case == "unknown_key":
        data["h_relif"] = 1.0
    elif case == "missing_name":
        del data["name"]
    elif case == "empty_name":
        data["name"] = " "
    elif case == "stale_geojson":
        (pkg / "SM_Nku_1.geojson").write_text("{}")
        args = ["--no-geojson"]
    elif case == "existing_zip":
        (tmp_path / "p/SM_Nku_1.zip").write_bytes(b"old")
    elif case == "existing_report":
        (tmp_path / "p/SM_Nku_1.zip.delivery.json").write_text("{}")
    elif case in ("zip_input_alias", "report_input_alias", "foreign_partial"):
        target = {"zip_input_alias": "SM_Nku_1.zip", "report_input_alias": "SM_Nku_1.zip.delivery.json",
                  "foreign_partial": "SM_Nku_1.zip.partial"}[case]
        os.link(pkg / "SM_Nku_1.fbx", pkg.parent / target)
        args = ["--no-geojson"]
    elif case == "tex_alias":
        tex = pkg
        args = ["--no-geojson"]
    elif case == "no_textures":
        for f in tex.glob("T_Nku_1_*"):
            f.unlink()
    elif case == "no_fbx":
        (pkg / "SM_Nku_1.fbx").unlink()
    if not obj.exists():
        obj.write_text(json.dumps(data))
    before = snapshot(tmp_path)
    r = run([sys.executable, PKG_TOOL, pkg, tex, *args])
    assert r.returncode != 0 and "refused" in r.stderr, (r.stdout, r.stderr)
    assert snapshot(tmp_path) == before


# ---- atlas: byte parity on an accepted job spec + fail-closed
# Keep workstation assets read-only; stage verified bytes beside the temporary spec.
DRIVE_TEXTURES = Path("G:/Мой диск/AGR-evidence/tec26-oks/user-textures")


def atlas_parity_spec(spec, stage, drive_root=DRIVE_TEXTURES):
    import hashlib

    data = json.loads(spec.read_text(encoding="utf-8"))
    stage.mkdir()
    for index, finish in enumerate(data["finishes"].values()):
        source = finish.get("source_texture")
        if source is None:
            continue
        local = Path(source["path"])
        drive = drive_root / local.name
        selected = local if local.is_file() else drive
        try:
            raw = selected.read_bytes()
        except FileNotFoundError:
            pytest.skip(f"missing atlas asset {local.name}: local={local}; drive_copy={drive}")
        assert hashlib.sha256(raw).hexdigest() == source["sha256"], f"sha256 mismatch: {selected}"
        target = stage / f"source-{index}.png"
        target.write_bytes(raw)
        source["path"] = str(target)
    target_spec = stage / "spec.json"
    target_spec.write_text(json.dumps(data), encoding="utf-8")
    return target_spec


def test_atlas_parity_uses_verified_drive_copy_after_local_rename(tmp_path):
    import hashlib

    local = tmp_path / "panel.png"
    local.write_bytes(b"synthetic texture bytes; resolver does not decode")
    drive = tmp_path / "drive"
    drive.mkdir()
    raw = local.read_bytes()
    (drive / local.name).write_bytes(raw)
    local.rename(tmp_path / "panel.renamed.png")
    spec = tmp_path / "input.json"
    spec.write_text(json.dumps({"finishes": {"Panel": {"source_texture": {
        "path": str(local), "sha256": hashlib.sha256(raw).hexdigest(),
    }}}}), encoding="utf-8")
    prepared = atlas_parity_spec(spec, tmp_path / "stage", drive)
    source = json.loads(prepared.read_text())["finishes"]["Panel"]["source_texture"]
    assert Path(source["path"]).read_bytes() == raw
    assert not local.exists()
    assert (drive / local.name).read_bytes() == raw


@pytest.mark.parametrize("local_state,drive_state", [
    (local, drive) for local in ("missing", "valid", "bad", "empty")
    for drive in ("missing", "valid", "bad", "empty")
])
def test_atlas_parity_asset_availability_matrix(tmp_path, local_state, drive_state):
    import hashlib

    raw = b"synthetic verified source"
    local, drive = tmp_path / "local/panel.png", tmp_path / "drive/panel.png"
    for path, state in ((local, local_state), (drive, drive_state)):
        path.parent.mkdir()
        if state != "missing":
            path.write_bytes(raw if state == "valid" else b"" if state == "empty" else b"corrupt")
    spec = tmp_path / "input.json"
    spec.write_text(json.dumps({"finishes": {"Panel": {"source_texture": {
        "path": str(local), "sha256": hashlib.sha256(raw).hexdigest(),
    }}, "Solid": {"kind": "solid"}}}), encoding="utf-8")
    before = snapshot(tmp_path)
    selected = local_state if local_state != "missing" else drive_state
    if selected == "missing":
        with pytest.raises(pytest.skip.Exception, match="missing atlas asset panel.png") as exc:
            atlas_parity_spec(spec, tmp_path / "stage", drive.parent)
        assert str(local) in str(exc.value) and str(drive) in str(exc.value)
    elif selected != "valid":
        with pytest.raises(AssertionError, match="sha256 mismatch"):
            atlas_parity_spec(spec, tmp_path / "stage", drive.parent)
    else:
        prepared = atlas_parity_spec(spec, tmp_path / "stage", drive.parent)
        source = json.loads(prepared.read_text())["finishes"]["Panel"]["source_texture"]
        # Changes to the original after preparation cannot change the CLI's private input.
        (local if local_state != "missing" else drive).write_bytes(b"changed after read")
        assert Path(source["path"]).read_bytes() == raw
        (local if local_state != "missing" else drive).write_bytes(raw)
    assert all((tmp_path / name).read_bytes() == value for name, value in before.items())


def test_atlas_preserves_tec26_ac08_recipe_with_d278_padding(tmp_path):
    from PIL import Image
    import numpy as np

    spec = atlas_parity_spec(ROOT / "jobs/TEC26-OKS/AC08/vpm_textures.json", tmp_path / "inputs")
    rj = run([sys.executable, ROOT / "jobs/TEC26-OKS/scripts/make_npm_atlas.py", spec, tmp_path / "job"])
    master = tmp_path / "inputs/master.blend"  # synthetic master bytes: the atlas is bound to its hash (#1505)
    master.write_bytes(b"synthetic master revision A")
    reference = ROOT / "jobs/KPP1/scripts/vpm_textures.json"
    rd = run([sys.executable, ATLAS_TOOL, spec, tmp_path / "dt", "--master", master, "--kpp-spec", reference])
    assert rj.returncode == 0 and rd.returncode == 0, rj.stderr + rd.stderr
    old = json.loads((tmp_path / 'job/npm_atlas.json').read_text())
    new = json.loads((tmp_path / 'dt/npm_atlas.json').read_text())
    import hashlib
    assert new['master'] == {'name': 'master.blend', 'sha256': hashlib.sha256(master.read_bytes()).hexdigest(),
                             'udims': sorted(r['udim'] for r in new['finishes'].values())}
    assert (old['pad'], new['pad']) == (6, 16)  # old delivery recipe intentionally untouched
    assert (old['region'], new['region']) == (397, 377)
    assert old['finishes'].keys() == new['finishes'].keys()
    source = json.loads(spec.read_text())
    for name, region in new['finishes'].items():
        assert region['udim'] == old['finishes'][name]['udim']
        finish = source['finishes'][name]
        assert region['px_per_m'] == (round(377/finish['S'], 1) if finish['kind'] == 'full' else None)
        if finish['kind'] == 'placeholder':
            with Image.open(tmp_path / 'dt/T_Nku_1_001_Main_d_1.png') as image:
                x = round(region['u0']*2048)
                y = round((1-region['v0']-region['size'])*2048)
                assert np.all(np.asarray(image)[y:y+377, x:x+377] == finish['rgb'])
    check = run([sys.executable, ATLAS_TOOL, '--check', tmp_path / 'dt/npm_atlas.json',
                 tmp_path / 'dt/T_Nku_1_001_Main_d_1.png', tmp_path / 'dt/T_Nku_1_001_Main_o_1.png'])
    assert check.returncode == 0, check.stderr
    assert json.loads(check.stdout)['per_side_padding_px'] == 16
    assert sorted(snapshot(tmp_path / "dt")) == ["T_Nku_1_001_Main_d_1.png", "T_Nku_1_001_Main_o_1.png", "npm_atlas.json"]


@pytest.mark.parametrize("case", ["existing_out", "out_is_spec", "out_inside_recipe", "index_zero", "index_big"])
def test_atlas_fails_closed_and_writes_nothing(tmp_path, case):
    spec = tmp_path / "spec.json"
    spec.write_bytes((ROOT / "jobs/TEC26-OKS/AC08/vpm_textures.json").read_bytes())
    out, extra = tmp_path / "out", []
    if case == "existing_out":
        out.mkdir()
    elif case == "out_is_spec":
        out = spec
    elif case == "out_inside_recipe":
        recipe = tmp_path / "external-recipe"
        recipe.mkdir()
        (recipe / "make_textures.py").write_text(
            "def make_full(*args):\n    raise AssertionError('painted before alias check')\n", encoding="utf-8")
        out = recipe / "new-atlas"
        extra = ["--recipe-dir", recipe]
    elif case == "index_zero":
        extra = ["--index", "0"]
    else:
        extra = ["--index", "1000"]
    before = snapshot(tmp_path)
    master = ROOT / "jobs/TEC26-OKS/AC08/vpm_textures.json"  # any existing file: each case must refuse on its own
    reference = ROOT / "jobs/KPP1/scripts/vpm_textures.json"
    r = run([sys.executable, ATLAS_TOOL, spec, out, "--master", master, "--kpp-spec", reference, *extra])
    assert r.returncode != 0 and "refused" in r.stderr, (r.stdout, r.stderr)
    assert snapshot(tmp_path) == before
    if case == "out_inside_recipe":
        assert "aliases input" in r.stderr and not out.exists()


@pytest.mark.parametrize("job", ["TEC26", "ELV"])
@pytest.mark.parametrize("case", ["repeat", "empty", "normal", "partial", "address_meta", "fbx_meta", "report_partial"])
def test_job_vpm_archives_are_exclusive_and_complete(tmp_path, job, case):
    if job == "TEC26":
        address = "Nku_1"
        pkg = make_pkg(tmp_path)
        script = ROOT / "jobs/TEC26-OKS/scripts/package_vpm.py"
        cmd = [sys.executable, script, pkg, make_tex(tmp_path / "tex"), "--no-geojson"]
    else:
        address = "Elevatornaya_Vl_1_A_001"
        pkg = tmp_path / "package"
        pkg.mkdir()
        (pkg / f"SM_{address}.fbx").write_bytes(b"synthetic FBX")
        (tmp_path / "thumbnail_256.jpg").write_bytes(b"synthetic preview")
        script = ROOT / "jobs/elv-tc-vpm/scripts/package_vpm_v006.py"
        cmd = [sys.executable, script, tmp_path, make_tex(tmp_path / "tex", address)]
    target = tmp_path / f"SM_{address}.zip"
    if case == "address_meta":
        (pkg / "export_meta.json").write_bytes(b"{}")
    elif case == "fbx_meta":
        (pkg / f"SM_{address}.fbx.export_meta.json").write_bytes(b"{}")
    elif case == "report_partial":
        name = "package_report.json" if job == "TEC26" else "package_report_v006.json"
        (tmp_path / (name + ".partial")).write_bytes(b"concurrent report")
    elif case == "repeat":
        target.write_bytes(b"existing ZIP")
    elif case == "partial":
        target.with_suffix(".zip.partial").write_bytes(b"another writer")
    elif case == "empty":
        (pkg / f"SM_{address}.fbx").write_bytes(b"")
    before = snapshot(tmp_path)
    result = run(cmd)
    if case != "normal":
        assert result.returncode != 0
        assert before == snapshot(tmp_path)
        return
    assert result.returncode == 0, result.stderr
    with zipfile.ZipFile(target) as archive:
        assert archive.namelist() == sorted(f.name for f in pkg.iterdir())
        assert all(archive.read(f.name) == f.read_bytes() for f in pkg.iterdir())
        assert len(archive.namelist()) == (5 if job == "ELV" else 4)
        if job == "ELV":
            props = json.loads(archive.read(f"SM_{address}.geojson"))["features"][0]["properties"]
            assert (props["okrug"], props["ZU_area"]) == ("ЮАО", 1.0386)


def test_tec26_stale_export_can_be_corrected_and_retried(tmp_path):
    pkg = make_pkg(tmp_path)
    tex = make_tex(tmp_path / "tex")
    meta = tmp_path / "export_meta.json"
    valid = meta.read_bytes()
    data = json.loads(valid)
    data["fbx_records"] = {"SM_Nku_1.fbx": {"fbx_sha256": "f" * 64}}
    data.pop("exported_sha256")
    meta.write_text(json.dumps(data))
    cmd = [sys.executable, ROOT / "jobs/TEC26-OKS/scripts/package_vpm.py", pkg, tex]
    before = snapshot(tmp_path)
    assert run(cmd).returncode != 0
    assert snapshot(tmp_path) == before
    meta.write_bytes(valid)
    assert run(cmd).returncode == 0
    assert (tmp_path / "SM_Nku_1.zip").is_file()
