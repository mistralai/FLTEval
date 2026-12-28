import json

import pytest

from flteval.harness.predictions import load_predictions, normalize_prediction


def test_normalize_prediction_accepts_model_patch():
    pred = normalize_prediction(
        {"instance_id": "i", "model_name_or_path": "m", "model_patch": "diff"}
    )
    assert pred["model_patch"] == "diff"


def test_normalize_prediction_accepts_submission_artifact():
    pred = normalize_prediction(
        {
            "instance_id": "i",
            "model_name_or_path": "m",
            "submission": {"type": "patch", "artifact": "diff"},
        }
    )
    assert pred["model_patch"] == "diff"


def test_keyed_predictions_reject_a_conflicting_instance_id(tmp_path):
    path = tmp_path / "preds.json"
    path.write_text(json.dumps({"first": {"instance_id": "second", "model_patch": "diff"}}))
    with pytest.raises(ValueError, match="instance_id"):
        load_predictions(str(path), "unused")


def test_keyed_predictions_compare_ids_as_strings():
    pred = normalize_prediction({"instance_id": 12, "model_patch": "diff"}, instance_id="12")
    assert pred["instance_id"] == "12"


def test_load_predictions_accepts_mini_dict(tmp_path):
    path = tmp_path / "preds.json"
    path.write_text(
        json.dumps(
            {
                "i": {
                    "model_name_or_path": "m",
                    "model_patch": "diff",
                }
            }
        )
    )
    preds = load_predictions(str(path), "unused")
    assert preds == [{"instance_id": "i", "model_name_or_path": "m", "model_patch": "diff"}]
