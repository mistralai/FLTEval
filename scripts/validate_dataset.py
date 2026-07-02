#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flteval.harness.constants import FAIL_TO_PASS, KEY_INSTANCE_ID, PASS_TO_PASS
from flteval.harness.dataset import load_flt_dataset
from flteval.harness.safeverify import load_safeverify_manifest, safeverify_entry


def validate_rows(
    rows: Iterable[Mapping[str, Any]],
    *,
    check_safeverify_resources: bool = False,
) -> None:
    safeverify_manifest = load_safeverify_manifest() if check_safeverify_resources else None

    for row in rows:
        instance_id = row[KEY_INSTANCE_ID]
        if "image_name" not in row and "docker_image" not in row:
            raise ValueError(f"{instance_id} is missing image_name/docker_image")

        for key in ("patch", "test_patch", "problem_statement"):
            if not isinstance(row.get(key), str):
                raise ValueError(f"{instance_id} has invalid or missing {key}")

        if not row.get(FAIL_TO_PASS) and not row.get(PASS_TO_PASS):
            raise ValueError(f"{instance_id} has no FAIL_TO_PASS or PASS_TO_PASS entries")

        install_config = row.get("install_config")
        if not isinstance(install_config, dict):
            raise ValueError(f"{instance_id} is missing install_config")
        for key in ("lean_version", "axiom_list"):
            if key not in install_config:
                raise ValueError(f"{instance_id} install_config is missing {key}")
        if install_config.get("cache_rev") and not install_config.get("cache_scope"):
            raise ValueError(f"{instance_id} install_config.cache_scope is required with cache_rev")

        startup_patch = row.get("startup_patch", "")
        delimiter = row.get("startup_patch_delimiter")
        if startup_patch is not None and not isinstance(startup_patch, str):
            raise ValueError(f"{instance_id} startup_patch must be a string")
        if startup_patch and not delimiter:
            raise ValueError(f"{instance_id} has startup_patch but no startup_patch_delimiter")
        if delimiter:
            if not isinstance(delimiter, str):
                raise ValueError(f"{instance_id} startup_patch_delimiter must be a string")
            if delimiter in str(startup_patch).splitlines():
                raise ValueError(f"{instance_id} startup delimiter appears in startup patch")

        if check_safeverify_resources:
            lean_version = str(install_config["lean_version"]).removeprefix("v")
            try:
                safeverify_entry(lean_version, safeverify_manifest)
            except KeyError as exc:
                raise ValueError(f"{instance_id} missing SafeVerify manifest entry") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate an FLTEval dataset.")
    parser.add_argument("dataset_name")
    parser.add_argument("--split", default="test")
    parser.add_argument(
        "--check-safeverify-resources",
        action="store_true",
        help="Require a pinned SafeVerify manifest entry for every Lean version.",
    )
    args = parser.parse_args()

    rows = load_flt_dataset(args.dataset_name, args.split)
    validate_rows(rows, check_safeverify_resources=args.check_safeverify_resources)
    print(f"Validated {len(rows)} rows")


if __name__ == "__main__":
    main()
