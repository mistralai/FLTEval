import json

from flteval.harness.constants import KEY_MODEL, KEY_PREDICTION, LOG_REPORT, RUN_EVALUATION_LOG_DIR
from flteval.harness.reporting import make_run_report


def test_malformed_reports_are_errors_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    payloads = {
        "missing": {"missing": {}},
        "null": None,
        "string": {"string": {"resolved": "false"}},
        "valid": {"valid": {"resolved": False}},
    }
    predictions = {}
    for key, payload in payloads.items():
        predictions[key] = {KEY_MODEL: "demo", KEY_PREDICTION: "diff"}
        path = RUN_EVALUATION_LOG_DIR / "run" / "demo" / key
        path.mkdir(parents=True)
        (path / LOG_REPORT).write_text(json.dumps(payload))

    instances = [{"instance_id": key} for key in payloads]
    report = json.loads(make_run_report(predictions, instances, "run", tmp_path).read_text())
    assert report["error_ids"] == ["missing", "null", "string"]
    assert report["completed_ids"] == ["valid"]
    assert report["unresolved_ids"] == ["valid"]
    assert report["resolved_ids"] == []


def test_make_run_report_handles_empty_predictions(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    report_path = make_run_report(
        predictions={},
        full_dataset=[{"instance_id": "i"}],
        run_id="run",
        report_dir=tmp_path,
    )
    report = json.loads(report_path.read_text())
    assert report_path.name == "unknown.run.json"
    assert report["total_instances"] == 1
    assert report["submitted_instances"] == 0
    assert report["incomplete_ids"] == ["i"]


def test_make_run_report_counts_resolved_and_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    predictions = {
        "resolved": {"instance_id": "resolved", KEY_MODEL: "model/name", KEY_PREDICTION: "diff"},
        "empty": {"instance_id": "empty", KEY_MODEL: "model/name", KEY_PREDICTION: ""},
        "other": {"instance_id": "other", KEY_MODEL: "model/name", KEY_PREDICTION: "diff"},
    }
    report_dir = RUN_EVALUATION_LOG_DIR / "run" / "model__name" / "resolved"
    report_dir.mkdir(parents=True)
    (report_dir / LOG_REPORT).write_text(json.dumps({"resolved": {"resolved": True}}))

    report_path = make_run_report(
        predictions=predictions,
        full_dataset=[{"instance_id": "resolved"}, {"instance_id": "empty"}],
        run_id="run",
        report_dir=tmp_path,
    )
    report = json.loads(report_path.read_text())
    assert report_path.name == "model__name.run.json"
    assert report["completed_ids"] == ["resolved"]
    assert report["resolved_ids"] == ["resolved"]
    assert report["empty_patch_ids"] == ["empty"]
    assert report["submitted_ids"] == ["empty", "resolved"]
