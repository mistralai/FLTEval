from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any, Iterable, cast

from datasets import load_dataset, load_from_disk

from flteval.harness.constants import FAIL_TO_PASS, KEY_INSTANCE_ID, PASS_TO_PASS, FLTInstance


def _parse_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    if isinstance(value, tuple):
        return [str(item) for item in value]
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "":
            return []
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            try:
                parsed = ast.literal_eval(stripped)
            except (SyntaxError, ValueError):
                return [stripped]
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
        return [str(parsed)]
    return [str(value)]


def _records_from_json(path: Path, split: str) -> list[dict[str, Any]]:
    data = json.loads(path.read_text())
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if split in data and isinstance(data[split], list):
            return data[split]
        if all(isinstance(value, dict) for value in data.values()):
            rows = []
            for key, value in data.items():
                row = dict(value)
                row.setdefault(KEY_INSTANCE_ID, key)
                rows.append(row)
            return rows
    raise ValueError(f"Cannot interpret JSON dataset at {path}")


def _records_from_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _load_local_dataset(path: Path, split: str) -> list[dict[str, Any]]:
    if path.suffix == ".json":
        return _records_from_json(path, split)
    if path.suffix == ".jsonl":
        return _records_from_jsonl(path)
    if path.suffix == ".parquet":
        return list(cast(Iterable[dict[str, Any]], load_dataset("parquet", data_files=str(path), split="train")))
    split_jsonl = path / f"{split}.jsonl"
    if split_jsonl.exists():
        return _records_from_jsonl(split_jsonl)
    split_json = path / f"{split}.json"
    if split_json.exists():
        return _records_from_json(split_json, split)
    split_dir = path / split
    if (split_dir / "dataset_info.json").exists():
        return list(cast(Iterable[dict[str, Any]], load_from_disk(str(split_dir))))
    raise ValueError(f"Unsupported local dataset path: {path}")


def normalize_instance(instance: dict[str, Any]) -> FLTInstance:
    row = dict(instance)
    if KEY_INSTANCE_ID not in row:
        raise ValueError("Dataset row is missing instance_id")
    if "problem_statement" not in row:
        raise ValueError(f"{row[KEY_INSTANCE_ID]} is missing problem_statement")
    if "install_config" not in row or row["install_config"] is None:
        raise ValueError(f"{row[KEY_INSTANCE_ID]} is missing install_config")
    row.setdefault("repo", "ImperialCollegeLondon/FLT")
    row.setdefault("language", "lean")
    row[FAIL_TO_PASS] = _parse_list(row.get(FAIL_TO_PASS))
    row[PASS_TO_PASS] = _parse_list(row.get(PASS_TO_PASS))
    if not row[FAIL_TO_PASS] and not row[PASS_TO_PASS]:
        raise ValueError(f"{row[KEY_INSTANCE_ID]} has no FAIL_TO_PASS or PASS_TO_PASS entries")
    return cast(FLTInstance, row)


def load_flt_dataset(
    name: str,
    split: str = "test",
    instance_ids: list[str] | None = None,
) -> list[FLTInstance]:
    path = Path(name)
    if path.exists():
        rows = _load_local_dataset(path, split)
    else:
        rows = list(cast(Iterable[dict[str, Any]], load_dataset(name, split=split)))

    dataset = [normalize_instance(row) for row in rows]
    if instance_ids:
        wanted = set(instance_ids)
        dataset_ids = {row[KEY_INSTANCE_ID] for row in dataset}
        missing = wanted - dataset_ids
        if missing:
            raise ValueError(f"Some instance IDs were not found in dataset: {sorted(missing)}")
        dataset = [row for row in dataset if row[KEY_INSTANCE_ID] in wanted]
    return dataset
