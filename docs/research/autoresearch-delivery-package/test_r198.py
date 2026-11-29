from r198 import stage_states


def test_stage_metric_counts_only_exact_fails():
    report = {"stages": [
        {"id": "V001", "status": "fail"}, {"id": "V002", "status": "review"},
        {"id": "V003", "status": "not_run"}, {"id": "V004", "status": "pass"},
        {"id": "V010", "status": "fail"},
    ]}
    states = stage_states(report)
    assert states == {"V001": "fail", "V002": "review", "V003": "not_run", "V004": "pass"}
    assert list(states.values()).count("fail") == 1
