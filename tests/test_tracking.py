from badil.evaluation import tracking


def test_report_blocks_become_mlflow_metrics():
    block = {"n": 2, "faithfulness": 0.5, "faithfulness_ci95": [0.1, 0.9]}
    report = {"overall": block, "by_kind": {"leaflet": block}, "by_lang": {"fr": block}}
    values = tracking.metric_values(report)
    assert values["overall/faithfulness"] == 0.5
    assert values["kind/leaflet/faithfulness_ci_low"] == 0.1
    assert values["language/fr/faithfulness_ci_high"] == 0.9
