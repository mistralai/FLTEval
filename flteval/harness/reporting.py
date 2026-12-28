from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from flteval.harness.constants import (
    KEY_INSTANCE_ID,
    KEY_MODEL,
    KEY_PREDICTION,
    LOG_REPORT,
    RUN_EVALUATION_LOG_DIR,
)


def make_run_report(
    predictions: dict[str, dict[str, str]],
    full_dataset: Sequence[Mapping[str, Any]],
    run_id: str,
    report_dir: Path,
) -> Path:
    completed_ids: set[str] = set()
    resolved_ids: set[str] = set()
    unresolved_ids: set[str] = set()
    error_ids: set[str] = set()
    incomplete_ids: set[str] = set()
    empty_patch_ids: set[str] = set()

    for instance in full_dataset:
        instance_id = instance[KEY_INSTANCE_ID]
        if instance_id not in predictions:
            incomplete_ids.add(instance_id)
            continue
        prediction = predictions[instance_id]
        if prediction.get(KEY_PREDICTION) in ["", None]:
            empty_patch_ids.add(instance_id)
            continue
        report_file = (
            RUN_EVALUATION_LOG_DIR
            / run_id
            / prediction[KEY_MODEL].replace("/", "__")
            / instance_id
            / LOG_REPORT
        )
        if not report_file.exists():
            error_ids.add(instance_id)
            continue
        try:
            report = json.loads(report_file.read_text())
            resolved = report[instance_id]["resolved"]
        except (json.JSONDecodeError, KeyError, TypeError):
            error_ids.add(instance_id)
            continue
        if not isinstance(resolved, bool):
            error_ids.add(instance_id)
            continue
        completed_ids.add(instance_id)
        if resolved:
            resolved_ids.add(instance_id)
        else:
            unresolved_ids.add(instance_id)

    dataset_ids = {instance[KEY_INSTANCE_ID] for instance in full_dataset}
    submitted_ids = set(predictions) & dataset_ids
    report = {
        "total_instances": len(full_dataset),
        "submitted_instances": len(submitted_ids),
        "completed_instances": len(completed_ids),
        "resolved_instances": len(resolved_ids),
        "unresolved_instances": len(unresolved_ids),
        "empty_patch_instances": len(empty_patch_ids),
        "error_instances": len(error_ids),
        "completed_ids": sorted(completed_ids),
        "incomplete_ids": sorted(incomplete_ids),
        "empty_patch_ids": sorted(empty_patch_ids),
        "submitted_ids": sorted(submitted_ids),
        "resolved_ids": sorted(resolved_ids),
        "unresolved_ids": sorted(unresolved_ids),
        "error_ids": sorted(error_ids),
        "schema_version": 1,
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    model_name = next(iter(predictions.values()))[KEY_MODEL].replace("/", "__") if predictions else "unknown"
    report_file = report_dir / f"{model_name}.{run_id}.json"
    report_file.write_text(json.dumps(report, indent=2))

    print(f"Total instances: {report['total_instances']}")
    print(f"Instances submitted: {report['submitted_instances']}")
    print(f"Instances completed: {report['completed_instances']}")
    print(f"Instances resolved: {report['resolved_instances']}")
    print(f"Instances unresolved: {report['unresolved_instances']}")
    print(f"Instances with empty patches: {report['empty_patch_instances']}")
    print(f"Instances with errors: {report['error_instances']}")
    print(f"Report written to {report_file}")
    return report_file
