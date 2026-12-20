"""Offline tests with explicit estimates, no vendor credentials or model traffic."""
import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from tools.state import entry_budget as eb
from tools.hooks import swarm


def test_pack_matches_exhaustive_search():
    rng = random.Random(22)
    for n in range(9):
        items = [(rng.randint(1, 12), rng.randint(-20, 30)) for _ in range(n)]
        budget = rng.randint(0, 21)
        chosen = eb.pack(items, budget)
        assert len(set(chosen)) == len(chosen)
        assert sum(items[i][0] for i in chosen) <= budget
        brute = max(sum(v for flag, (_, v) in zip(bits, items) if flag)
                    for bits in itertools.product([0, 1], repeat=n)
                    if sum(w for flag, (w, _) in zip(bits, items) if flag) <= budget)
        assert sum(items[i][1] for i in chosen) == brute


def test_residency_and_mandatory_input(tmp_path, monkeypatch):
    monkeypatch.setattr(eb, "door_path", lambda *a: [("AGENTS.md", "123")])
    for file in ("AGENTS.md", "a.md", "b.md", "c.md"):
        (tmp_path/file).write_text("123")
    request = dict(cell="ground-vpm", stage="ground", turns=4, budget=9,
                   cached_pct=100, load_overhead=1, required=["c.md"], uses={"a.md": 4, "b.md": 3})
    result = eb.plan_context(tmp_path, request, len)
    assert result["pinned"] == ["AGENTS.md", "c.md", "a.md"]
    assert result["on_demand"] == ["b.md"] and result["tokens"] == 9
    assert result["savings_units"] == 4
    for wrong in (dict(budget=5), dict(uses={"./AGENTS.md": 1}), dict(uses={"../a": 2}),
                  dict(uses={"a.md": True}), dict(cached_pct=-1)):
        with pytest.raises(ValueError):
            eb.plan_context(tmp_path, dict(request, **wrong), len)


def test_optional_reservations_and_stop():
    # Payout 0 or 10 with equal chances and cost 2 gives reservation 6.
    trials = {"alternate": {"samples": [0, 10], "cost": 2}}
    assert swarm.next_trial(5, trials)["next"] == "alternate"
    assert swarm.next_trial(6, trials)["next"] is None
    assert swarm.next_trial(0, {})["next"] is None
    with pytest.raises(ValueError):
        swarm.next_trial(0, {"a": {"samples": [], "cost": 1}})


def test_dependency_schedule(tmp_path):
    tasks = {"header": [1, 10, []], "image": [8, 15, []], "mesh": [10, 0, ["image"]]}
    assert swarm.ready_tasks(tasks, [], 1, "screen")["ready"] == ["header"]
    assert swarm.ready_tasks(tasks, [], 1, "throughput")["ready"] == ["image"]
    assert swarm.ready_tasks(tasks, ["header", "image"], 2, "screen")["ready"] == ["mesh"]
    for bad in ({"a":[1, 5, ["b"]]}, {"a":[1, 5, ["a"]]}, {"a":[0, 0, []]}):
        with pytest.raises(ValueError):
            swarm.ready_tasks(bad, [], 1, "screen")
    with pytest.raises(ValueError):
        swarm.ready_tasks(tasks, ["mesh"], 2, "screen")
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(dict(tasks=tasks, completed=[], workers=1, policy="screen",
                                    best=10, trials={})))
    result = subprocess.run([sys.executable, swarm.__file__, "plan", path], capture_output=True)
    assert result.returncode == 0 and json.loads(result.stdout)["ready"] == ["header"]


def test_reservation_uses_entire_distribution_and_cost():
    for samples, cost in [([1, 3, 5], 2), ([0, 0, 1], 5), ([0, 20, 20, 20], 2)]:
        from fractions import Fraction
        value = swarm.next_trial(0, {"task": dict(samples=samples, cost=cost)})
        z = Fraction(value["reservation"]["task"])
        assert sum(max(x - z, 0) for x in samples) == cost * len(samples)


def test_dispatch_and_duplicate_input():
    tasks = {"root": [2, 1, []], "b": [1, 20, ["root"]], "a": [2, 40, ["root"]],
             "join": [3, 1, ["a", "b"]]}
    plan = swarm.ready_tasks(tasks, ["root"], 2, "screen")
    assert plan["ready"] == ["a", "b"] and plan["critical_seconds"]["root"] == 7
    assert swarm.ready_tasks(tasks, list(tasks), 1, "screen")["complete"]
    for module in (swarm, eb):
        with pytest.raises(ValueError):
            json.loads('{"tasks": {}, "tasks": {}}', object_pairs_hook=module._unique_keys)
