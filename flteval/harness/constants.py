from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Literal, TypedDict

RUN_EVALUATION_LOG_DIR = Path("logs/run_evaluation")

KEY_INSTANCE_ID: Literal["instance_id"] = "instance_id"
KEY_MODEL: Literal["model_name_or_path"] = "model_name_or_path"
KEY_PREDICTION: Literal["model_patch"] = "model_patch"

FAIL_TO_PASS = "FAIL_TO_PASS"
FAIL_TO_FAIL = "FAIL_TO_FAIL"
PASS_TO_PASS = "PASS_TO_PASS"
PASS_TO_FAIL = "PASS_TO_FAIL"

DOCKER_PATCH = "/tmp/patch.diff"
DOCKER_USER = "root"
DOCKER_WORKDIR = "/testbed"

LOG_REPORT = "report.json"
LOG_INSTANCE = "run_instance.log"
LOG_TEST_OUTPUT = "test_output.txt"
UTF8 = "utf-8"

APPLY_PATCH_FAIL = ">>>>> Patch Apply Failed"
APPLY_PATCH_PASS = ">>>>> Applied Patch"
RESET_FAILED = ">>>>> Reset Failed"
TESTS_ERROR = ">>>>> Tests Errored"
TESTS_TIMEOUT = ">>>>> Tests Timed Out"
START_TEST_OUTPUT = ">>>>> Start Test Output"
END_TEST_OUTPUT = ">>>>> End Test Output"


class ResolvedStatus(str, Enum):
    NO = "RESOLVED_NO"
    PARTIAL = "RESOLVED_PARTIAL"
    FULL = "RESOLVED_FULL"


class TestStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    SKIP = "SKIP"
    NONE = "NONE"
    FAILED = "FAILED"
    PASSED = "PASSED"
    SKIPPED = "SKIPPED"
    ERROR = "ERROR"
    XFAIL = "XFAIL"


class EvalType(str, Enum):
    PASS_AND_FAIL = "pass_and_fail"
    FAIL_ONLY = "fail_only"


class FLTInstance(TypedDict, total=False):
    instance_id: str
    repo: str
    base_commit: str
    patch: str
    test_patch: str
    problem_statement: str
    hints_text: str
    created_at: str
    version: str
    language: str
    FAIL_TO_PASS: str | list[str]
    PASS_TO_PASS: str | list[str]
    install_config: dict
    image_name: str
    docker_image: str
    eval_image: str
    instance_image_tag: str
    startup_patch: str
    startup_patch_delimiter: str
