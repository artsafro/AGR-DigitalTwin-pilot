"""new-case: observe Gate 1 at the writer boundary, with no live DCC call."""
import sys
import subprocess

from dt_ai.cli import agr


STOP = "Gate 1 не подтверждён: предъяви перечень партов и первый фрагмент"


def test_external_body_without_job(tmp_path, monkeypatch, capsys):
    output = tmp_path / "outside-jobs" / "body"
    launches = []
    monkeypatch.setattr(agr.subprocess, "run", lambda *args, **kw: launches.append(args) or subprocess.CompletedProcess([], 0))
    monkeypatch.setenv("TWINQA_BLENDER", sys.executable)
    assert agr.main(["body", str(tmp_path / "PLAN.json"), str(output)]) != 0
    assert STOP in capsys.readouterr().err
    assert not output.exists()
    assert not launches


def test_package_requires_gate(tmp_path):
    output = tmp_path / "out.zip"
    result = subprocess.run([sys.executable, "-X", "utf8", "-m", "dt_ai.cli.agr", "package", "triangulate",
                             "--in", str(tmp_path / "input.zip"), "--out", str(output)],
                            capture_output=True, encoding="utf-8", check=False)
    assert result.returncode != 0
    assert STOP in result.stderr
    assert not output.exists()


def test_inspect_help_does_not_require_gate():
    assert agr.main(["inspect", "--help"]) == 0
