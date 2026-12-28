from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flteval.harness.constants import KEY_INSTANCE_ID, KEY_MODEL, KEY_PREDICTION
from flteval.harness.dataset import load_flt_dataset


def normalize_prediction(prediction: dict[str, Any], instance_id: str | None = None) -> dict[str, str]:
    pred = dict(prediction)
    if instance_id is not None:
        if KEY_INSTANCE_ID in pred and str(pred[KEY_INSTANCE_ID]) != str(instance_id):
            raise ValueError(f"Prediction key {instance_id!r} conflicts with its instance_id")
        pred.setdefault(KEY_INSTANCE_ID, instance_id)
    if KEY_INSTANCE_ID not in pred:
        raise ValueError("Prediction is missing instance_id")

    if KEY_PREDICTION not in pred:
        submission = pred.get("submission")
        if isinstance(submission, dict) and "artifact" in submission:
            pred[KEY_PREDICTION] = submission["artifact"]
        elif "artifact" in pred:
            pred[KEY_PREDICTION] = pred["artifact"]
        elif "patch" in pred:
            pred[KEY_PREDICTION] = pred["patch"]
        else:
            raise ValueError(f"Prediction {pred[KEY_INSTANCE_ID]} is missing model_patch")

    pred.setdefault(KEY_MODEL, "unknown")
    if pred[KEY_PREDICTION] is not None and not isinstance(pred[KEY_PREDICTION], str):
        raise ValueError(f"Prediction {pred[KEY_INSTANCE_ID]} model_patch must be a string or null")
    return {
        KEY_INSTANCE_ID: str(pred[KEY_INSTANCE_ID]),
        KEY_MODEL: str(pred[KEY_MODEL]),
        KEY_PREDICTION: pred[KEY_PREDICTION],
    }


def load_predictions(
    predictions_path: str,
    dataset_name: str,
    split: str = "test",
) -> list[dict[str, str]]:
    if predictions_path == "gold":
        return [
            {
                KEY_INSTANCE_ID: row[KEY_INSTANCE_ID],
                KEY_MODEL: "gold",
                KEY_PREDICTION: row["patch"],
            }
            for row in load_flt_dataset(dataset_name, split)
        ]

    path = Path(predictions_path)
    if path.suffix == ".json":
        data = json.loads(path.read_text())
        if isinstance(data, dict):
            predictions = [
                normalize_prediction(value, instance_id=key)
                for key, value in data.items()
                if isinstance(value, dict)
            ]
            if len(predictions) != len(data):
                raise ValueError("Prediction JSON dict values must be objects")
            return predictions
        if isinstance(data, list):
            return [normalize_prediction(item) for item in data]
        raise ValueError("Prediction JSON must be a list or a dict keyed by instance_id")

    if path.suffix == ".jsonl":
        return [
            normalize_prediction(json.loads(line))
            for line in path.read_text().splitlines()
            if line.strip()
        ]

    raise ValueError("Predictions path must be .json, .jsonl, or gold")


def predictions_by_id(
    predictions_path: str,
    dataset_name: str,
    split: str = "test",
) -> dict[str, dict[str, str]]:
    predictions = load_predictions(predictions_path, dataset_name, split)
    by_id = {pred[KEY_INSTANCE_ID]: pred for pred in predictions}
    if len(by_id) != len(predictions):
        raise ValueError("Duplicate instance_id values found in predictions")
    return by_id
