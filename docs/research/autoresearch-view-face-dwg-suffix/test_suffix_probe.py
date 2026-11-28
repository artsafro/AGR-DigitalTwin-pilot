"""Contract tests for the research-only conjunction."""

import runpy
from pathlib import Path

import pytest

choose = runpy.run_path(str(Path(__file__).with_name("run.py")))["choose"]


@pytest.mark.parametrize(
    ("suffixes", "plan_pick", "expected"),
    [
        (["О_АР_Ф_Южный"] * 2, 270, (270, 270)),
        (["О_АР_Ф_Северный"] * 2, 270, (90, None)),
        (["О_АР_Ф_Южный"], None, (270, None)),
        (["О_АР_Ф_Южный", "О_АР_Ф_Северный"], 270, (None, None)),
        (["О_АР_Ф_Южный copy"], 270, (None, None)),
        (["О_АР_Ф_Южный", ""], 270, (None, None)),
        ([], 270, (None, None)),
    ],
)
def test_project_suffix_requires_exact_plan_confirmation(suffixes, plan_pick, expected):
    assert choose(suffixes, plan_pick) == expected
