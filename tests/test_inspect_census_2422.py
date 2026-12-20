"""new-case: inspect consumes Step 0 output without inventing a BuildJob or a decision."""
import json

import pytest

from dt_ai.cli.main import main
from dt_ai.intake import scene_prepare as sp
from test_scene_prepare_1867 import RULES, synthetic_dump


@pytest.mark.parametrize("case", ["valid", "stale", "unbound", "status", "counts", "duplicate", "unknown", "unclassified", "missing"])
def test_inspect_step_zero(tmp_path, capsys, case):
    census = sp.classify(synthetic_dump(), sp.load_rules(RULES))
    if case == "status":
        census["status"] = "accepted"
    if case == "counts":
        census["layers"][0]["count"] += 1
    if case == "duplicate":
        census["objects"][1]["name"] = census["objects"][0]["name"]
    if case == "unknown":
        census["objects"][0]["layer"] = "GHOST"
    if case == "unclassified":
        census["unclassified"].append({"name": "ghost"})
    if case == "missing":
        del census["objects"]
    path = tmp_path / "census.json"
    data = json.dumps(census).encode()
    path.write_bytes(data)
    args = ["inspect", "--manifest", str(path)]
    if case != "unbound":
        args.extend(["--source-sha256", ("1" if case == "stale" else "0") * 64])
    code = main(args)
    assert path.read_bytes() == data and list(tmp_path.iterdir()) == [path]
    if case == "valid":
        assert code == 0
        assert json.loads(capsys.readouterr().out) == {
            "schema": "agr-scene-census/1", "status": "proposed", "source_sha256": "0" * 64,
            "objects": len(census["objects"]), "unclassified": 0,
        }
    else:
        assert code == 1 and capsys.readouterr().err
