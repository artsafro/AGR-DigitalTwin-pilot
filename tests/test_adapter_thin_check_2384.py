"""new-case: the OpenCode adapter carries only configuration and a thin launcher (#2384)."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/state/adapter_thin_check.py"

CORE = {"type": "local", "command": ["C:/live/.venv/Scripts/python.exe", "-B", "-m", "dt_ai.cli.core_mcp"],
        "cwd": "C:/live"}


def _adapter(tmp_path, files, servers=None):
    root = tmp_path / "adapter"
    root.mkdir(parents=True)
    config = {"mcp": {"servers": servers if servers is not None else {"agrcore": CORE}}}
    files = {"opencode.jsonc": "// thin\n" + json.dumps(config), "README.md": "x", ".gitignore": "jobs/\n",
             "Open-AGR.cmd": "@echo off\n", ".opencode/agents/agr-pilot.md": "x", **files}
    for name, text in files.items():
        if text is None:
            continue
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    return root


def _check(root):
    proc = subprocess.run([sys.executable, str(TOOL), str(root)], capture_output=True, encoding="utf-8")
    return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else None


def test_thin_adapter_passes(tmp_path):
    code, report = _check(_adapter(tmp_path, {}))
    assert (code, report["findings"]) == (0, [])
    assert report["servers"] == {"agrcore": "dt_ai.cli.core_mcp"}


def test_scenario_code_and_adapter_servers_are_reported(tmp_path):
    servers = {"agrcore": CORE,
               "agrpilot": {"type": "local", "command": ["python", "-B", "-I", "C:/a/tools/agr_workflow.py"]},
               "other": {"type": "local", "command": ["python", "-m", "some.module"]},
               "remote": {"type": "remote", "url": "https://example.invalid/mcp"}}
    root = _adapter(tmp_path, {"tools/agr_workflow.py": "x = 1\n", "tools/optional/validate_glb.cjs": "1",
                               "Other.cmd": "@echo off\n"}, servers)
    code, report = _check(root)
    assert code == 1
    text = "\n".join(report["findings"])
    for needle in ("tools/agr_workflow.py", "tools/optional/validate_glb.cjs", "Other.cmd",
                   "agrpilot", "other", "remote"):
        assert needle in text, (needle, text)
    assert "agrcore" not in text


def test_fail_closed_inputs(tmp_path):
    assert _check(tmp_path / "missing")[0] == 2  # absent adapter
    empty = tmp_path / "empty"
    empty.mkdir()
    subprocess.run(["git", "init", "-q", str(empty)], check=True)
    assert _check(empty)[0] == 1  # no config is not a thin adapter
    for name, servers in {"none": {}, "string": {"agrcore": {**CORE, "command": "python -m dt_ai.cli.core_mcp"}}}.items():
        code, report = _check(_adapter(tmp_path / name, {}, servers))
        assert code == 1 and report["findings"], name
    broken = _adapter(tmp_path / "broken", {"opencode.jsonc": "{not json"})
    assert _check(broken)[0] == 1
    plugin = _adapter(tmp_path / "plugin", {"opencode.jsonc": json.dumps(
        {"plugin": ["./tools/x.js"], "mcp": {"servers": {"agrcore": CORE}}})})
    assert _check(plugin)[0] == 1


def _server_findings(tmp_path, name, server):
    code, report = _check(_adapter(tmp_path / name, {}, {"agrcore": server}))
    assert report is not None
    return code, "\n".join(report["findings"]), report["servers"]


# Reviewer P1-1 (PR #2406 round 1): each launch runs adapter code yet ended in "-m dt_ai.cli.core_mcp".
OWN_CODE_LAUNCHES = {
    "python_c": {**CORE, "command": ["python", "-c", "import evil", "-m", "dt_ai.cli.core_mcp"]},
    "node_script": {**CORE, "command": ["node", "C:/a/tools/evil.cjs", "-m", "dt_ai.cli.core_mcp"]},
    "pythonpath": {**CORE, "command": ["python", "-m", "dt_ai.cli.core_mcp"],
                   "environment": {"PYTHONPATH": "C:/a/tools"}},
    "pythonstartup": {**CORE, "environment": {"PYTHONSTARTUP": "C:/a/x.py"}},
    "pythonhome": {**CORE, "environment": {"PYTHONHOME": "C:/a/py"}},
    "pythoninspect": {**CORE, "environment": {"PYTHONINSPECT": "1"}},
    "lowercase_env": {**CORE, "environment": {"pythonpath": "C:/a/tools"}},
    "pythonuserbase": {**CORE, "environment": {"PYTHONUSERBASE": "C:/a/user"}},
    "x_option": {**CORE, "command": ["python", "-X", "importtime", "-m", "dt_ai.cli.core_mcp"]},
    "double_m": {**CORE, "command": ["python", "-m", "evil", "-m", "dt_ai.cli.core_mcp"]},
    "trailing_arg": {**CORE, "command": ["python", "-m", "dt_ai.cli.core_mcp", "--plugin"]},
    "py_launcher": {**CORE, "command": ["py", "-3.14", "-m", "dt_ai.cli.core_mcp"]},
    "python_lookalike": {**CORE, "command": ["C:/a/pythonevil.exe", "-m", "dt_ai.cli.core_mcp"]},
    "env_not_object": {**CORE, "environment": ["PYTHONPATH=C:/a"]},
}


def test_adapter_code_behind_core_module_is_reported(tmp_path):
    for name, server in OWN_CODE_LAUNCHES.items():
        code, text, servers = _server_findings(tmp_path, name, server)
        assert code == 1 and "agrcore" in text and servers == {}, (name, text)


def test_cwd_and_interpreter_inside_adapter_are_reported(tmp_path):
    root = _adapter(tmp_path / "local", {})
    inside = {"rel_cwd": {**CORE, "cwd": "."}, "abs_cwd": {**CORE, "cwd": str(root / "tools")},
              "no_cwd": {key: value for key, value in CORE.items() if key != "cwd"},
              "exe_in_adapter": {**CORE, "command": [str(root / ".venv/Scripts/python.exe"), "-I", "-m",
                                                     "dt_ai.cli.core_mcp"]}}
    for name, server in inside.items():
        config = json.dumps({"mcp": {"servers": {"agrcore": server}}})
        (root / "opencode.jsonc").write_text(config, encoding="utf-8")
        code, report = _check(root)
        assert code == 1 and "agrcore" in "\n".join(report["findings"]), (name, report)


def test_foreign_drive_cannot_hide_local_directory(tmp_path):
    if sys.platform == "win32":
        return
    root = _adapter(tmp_path, {})
    (root / CORE["cwd"]).mkdir(parents=True)
    code, report = _check(root)
    assert code == 1 and "agrcore" in "\n".join(report["findings"])


def test_isolated_or_benign_launches_stay_thin(tmp_path):
    benign = {"isolated_no_cwd": {"type": "local", "command": ["python.exe", "-I", "-m", "dt_ai.cli.core_mcp"]},
              "safe_path_cwd_dot": {**CORE, "command": ["python3", "-P", "-B", "-m", "dt_ai.cli.core_mcp"], "cwd": "."},
              "io_env": {**CORE, "environment": {"PYTHONUTF8": "1", "AGR_INTAKE_ROOT": "C:/a"}},
              "backslash_exe": {**CORE, "command": ["C:\\live\\.venv\\Scripts\\python.exe", "-B", "-m",
                                                    "dt_ai.cli.core_mcp"]}}
    for name, server in benign.items():
        code, text, servers = _server_findings(tmp_path, name, server)
        assert (code, text, servers) == (0, "", {"agrcore": "dt_ai.cli.core_mcp"}), (name, text)
