from pathlib import Path

import pytest

from flteval.harness.images import DEFAULT_IMAGE_REPOSITORY
from scripts.prepare_dataset import convert_row, make_delimiter
from scripts.validate_dataset import validate_rows


def base_row():
    return {
        "instance_id": "example__flt-0001",
        "repo": "Example/FLT",
        "base_commit": "0" * 40,
        "problem_statement": "Prove it.",
        "patch": "diff --git a/A.lean b/A.lean\n",
        "test_patch": "diff --git a/A.lean b/A.lean\n",
        "FAIL_TO_PASS": ["A.t"],
        "PASS_TO_PASS": [],
        "install_config": {
            "lean_version": "4.12.0",
            "axiom_list": "[]",
        },
    }


def test_make_delimiter_avoids_patch_lines():
    assert make_delimiter("FLTEVAL_STARTUP_PATCH_0\nbody") == "FLTEVAL_STARTUP_PATCH_1"


def test_convert_row_exposes_startup_patch_and_image():
    row = base_row()
    row["install_config"]["startup_patch"] = "diff --git a/A.lean b/A.lean\n"
    row["image_name"] = "example/repo:tag"
    converted = convert_row(row)
    assert converted["startup_patch"].startswith("diff --git")
    assert converted["startup_patch_delimiter"] == "FLTEVAL_STARTUP_PATCH_0"
    assert converted["image_name"] == "example/repo:tag"
    assert converted["docker_image"] == converted["image_name"]


def test_convert_row_defaults_image_when_missing():
    converted = convert_row(base_row())
    assert converted["image_name"] == f"{DEFAULT_IMAGE_REPOSITORY}:example__flt-0001"
    assert converted["docker_image"] == converted["image_name"]


def test_validate_rows_rejects_delimiter_collision():
    row = convert_row(base_row())
    row["startup_patch"] = "FLTEVAL_STARTUP_PATCH_0"
    with pytest.raises(ValueError, match="startup delimiter appears"):
        validate_rows([row])


def test_validate_rows_rejects_cache_rev_without_scope():
    row = convert_row(base_row())
    row["install_config"]["cache_rev"] = "abc"
    with pytest.raises(ValueError, match="cache_scope"):
        validate_rows([row])


def test_mini_swe_agent_config_contains_lean_prompt_and_startup_hooks():
    config = Path("configs/mini-swe-agent/flt.yaml").read_text()
    assert "I've already written core definitions/theorems" in config
    assert (
        "The only allowed axioms are `propext`, `Quot.sound`, and `Classical.choice`"
        in config
    )
    assert ".flteval-targets.txt" not in config
    assert "{{ targets | join('\\n') }}" in config
    assert "cat > /tmp/startup.patch <<'{{ startup_patch_delimiter }}'" in config
    assert "{{ startup_patch }}" in config
