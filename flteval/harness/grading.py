from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from flteval.harness.constants import (
    APPLY_PATCH_FAIL,
    END_TEST_OUTPUT,
    FAIL_TO_FAIL,
    FAIL_TO_PASS,
    KEY_INSTANCE_ID,
    KEY_PREDICTION,
    PASS_TO_FAIL,
    PASS_TO_PASS,
    RESET_FAILED,
    START_TEST_OUTPUT,
    TESTS_ERROR,
    TESTS_TIMEOUT,
    EvalType,
    ResolvedStatus,
    TestStatus,
)
from flteval.harness.lean import LeanTestSpec
from flteval.harness.log_parsers import MAP_PARSER_BY_NAME

_TIMING_NORMALIZE_RES = [
    re.compile(r"\s*\[\s*\d+(?:\.\d+)?\s*(?:ms|s)\s*\]\s*$", re.IGNORECASE),
    re.compile(r"\s+in\s+\d+(?:\.\d+)?\s+(?:msec|sec)\b", re.IGNORECASE),
    re.compile(r"\s*\(\s*\d+(?:\.\d+)?\s*(?:ms|s)\s*\)\s*$", re.IGNORECASE),
]


def _normalize_test_name(name: str) -> str:
    for pattern in _TIMING_NORMALIZE_RES:
        name = pattern.sub("", name)
    return name.strip()


def test_passed(case: str, status_map: dict[str, str]) -> bool:
    return case in status_map and status_map[case] in [
        TestStatus.PASSED,
        TestStatus.XFAIL,
        TestStatus.PASS,
    ]


def get_logs_eval(test_spec: LeanTestSpec, log_fp: str | Path) -> tuple[dict[str, str], bool]:
    with open(log_fp) as handle:
        content = handle.read()
    bad_codes = [code for code in [APPLY_PATCH_FAIL, RESET_FAILED, TESTS_ERROR, TESTS_TIMEOUT] if code in content]
    if bad_codes:
        return {}, False
    if START_TEST_OUTPUT in content and END_TEST_OUTPUT not in content:
        content = content.split(START_TEST_OUTPUT, maxsplit=1)[1]
        return MAP_PARSER_BY_NAME["safe_verify"](content, test_spec), True
    if not (START_TEST_OUTPUT in content and END_TEST_OUTPUT in content):
        return {}, False
    content = content.split(START_TEST_OUTPUT, maxsplit=1)[1]
    return MAP_PARSER_BY_NAME["safe_verify"](content, test_spec), True


def get_eval_tests_report(
    eval_status_map: dict[str, str],
    gold_results: Mapping[str, Sequence[str]],
    eval_type: EvalType = EvalType.PASS_AND_FAIL,
) -> dict[str, dict[str, list[str]]]:
    eval_status_map = {_normalize_test_name(k): v for k, v in eval_status_map.items()}
    fail_to_pass = [_normalize_test_name(t) for t in gold_results.get(FAIL_TO_PASS, [])]
    pass_to_pass = [_normalize_test_name(t) for t in gold_results.get(PASS_TO_PASS, [])]

    def check_pass_and_fail(test_case: str, success: list[str], failed: list[str]) -> None:
        if test_passed(test_case, eval_status_map):
            success.append(test_case)
        else:
            failed.append(test_case)

    def check_fail_only(test_case: str, success: list[str], failed: list[str]) -> None:
        if eval_status_map.get(test_case) == TestStatus.FAILED:
            failed.append(test_case)
        else:
            success.append(test_case)

    check = check_pass_and_fail if eval_type == EvalType.PASS_AND_FAIL else check_fail_only
    f2p_success: list[str] = []
    f2p_failure: list[str] = []
    for test_case in fail_to_pass:
        check(test_case, f2p_success, f2p_failure)

    p2p_success: list[str] = []
    p2p_failure: list[str] = []
    for test_case in pass_to_pass:
        check(test_case, p2p_success, p2p_failure)

    return {
        FAIL_TO_PASS: {"success": f2p_success, "failure": f2p_failure},
        PASS_TO_PASS: {"success": p2p_success, "failure": p2p_failure},
        FAIL_TO_FAIL: {"success": [], "failure": []},
        PASS_TO_FAIL: {"success": [], "failure": []},
    }


def compute_fail_to_pass(report: dict[str, dict[str, Any]]) -> float:
    total = len(report[FAIL_TO_PASS]["success"]) + len(report[FAIL_TO_PASS]["failure"])
    return 1 if total == 0 else len(report[FAIL_TO_PASS]["success"]) / total


def compute_pass_to_pass(report: dict[str, dict[str, Any]]) -> float:
    total = len(report[PASS_TO_PASS]["success"]) + len(report[PASS_TO_PASS]["failure"])
    return 1 if total == 0 else len(report[PASS_TO_PASS]["success"]) / total


def get_resolution_status(report: dict[str, dict[str, Any]]) -> str:
    f2p = compute_fail_to_pass(report)
    p2p = compute_pass_to_pass(report)
    if f2p == 1 and p2p == 1:
        return ResolvedStatus.FULL
    if 0 < f2p < 1 and p2p == 1:
        return ResolvedStatus.PARTIAL
    return ResolvedStatus.NO


def get_eval_report(
    test_spec: LeanTestSpec,
    prediction: dict[str, str],
    test_log_path: str | Path,
    include_tests_status: bool = True,
) -> dict[str, Any]:
    instance_id = prediction[KEY_INSTANCE_ID]
    report_map: dict[str, Any] = {
        instance_id: {
            "patch_is_None": False,
            "patch_exists": False,
            "patch_successfully_applied": False,
            "resolved": False,
        }
    }
    if prediction.get(KEY_PREDICTION) is None:
        report_map[instance_id]["patch_is_None"] = True
        return report_map
    report_map[instance_id]["patch_exists"] = True

    eval_status_map, found = get_logs_eval(test_spec, test_log_path)
    if not found:
        return report_map
    report_map[instance_id]["patch_successfully_applied"] = True

    eval_ref = {
        FAIL_TO_PASS: test_spec.FAIL_TO_PASS,
        PASS_TO_PASS: test_spec.PASS_TO_PASS,
    }
    report = get_eval_tests_report(eval_status_map, eval_ref)
    report_map[instance_id]["resolved"] = get_resolution_status(report) == ResolvedStatus.FULL
    if include_tests_status:
        report_map[instance_id]["tests_status"] = report
    return report_map
