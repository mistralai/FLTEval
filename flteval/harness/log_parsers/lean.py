from __future__ import annotations

import dataclasses
import logging
import re

from flteval.harness.constants import TestStatus
from flteval.harness.lean import LeanTestSpec

logger = logging.getLogger(__name__)

AXIOM_LIST_REGEX = re.compile(r"\[(.*)\]")
LAKE_BUILD_EXIT_CODE_REGEX = re.compile(r">>>>>(\w+) LAKE BUILD EXIT CODE: (\d+)")
ALLOWED_AXIOMS = {"propext", "Quot.sound", "Classical.choice"}


@dataclasses.dataclass
class Statement:
    kind: str
    name: str
    typ: str
    axioms: list[str]

    def get_id(self) -> tuple[str, str]:
        return (self.kind, self.name)


def extract_axioms(line: str) -> list[str]:
    if "does not depend on any axioms" in line:
        return []
    axiom_list_match = AXIOM_LIST_REGEX.search(line)
    assert axiom_list_match is not None
    axiom_list = axiom_list_match.group(1)
    return [axiom.strip() for axiom in axiom_list.split(",")] if axiom_list else []


def extract_filename_from_block(block: str) -> str:
    filename = (
        block.strip()
        .split("/build/lib/", maxsplit=1)[1]
        .removeprefix("lean/")
        .split("\n")[0]
        .strip()
    )
    assert filename.endswith(".olean"), block
    return filename.removesuffix(".olean").removeprefix("./")


def remove_filename_from_theorem_name(full_name: str, filename: str) -> str:
    return full_name.removeprefix(filename).removeprefix(".lean").removeprefix("/")


def parse_statement_log(statement_log: str) -> Statement:
    lines = [line.strip() for line in statement_log.strip().splitlines() if line.strip()]
    axiom_indices = [i for i, line in enumerate(lines) if line.startswith("#[")]
    assert len(axiom_indices) >= 1, statement_log
    axiom_idx = axiom_indices[-1]
    return Statement(
        kind=lines[0],
        name=lines[1],
        typ="\n".join(lines[2:axiom_idx]),
        axioms=extract_axioms(lines[axiom_idx]),
    )


def give_statement_verdict(
    statement: Statement,
    target_name_to_statement: dict[tuple[str, str], Statement],
) -> TestStatus:
    target_statement = target_name_to_statement.get(statement.get_id())
    if target_statement is None:
        return TestStatus.FAILED
    if statement.typ != target_statement.typ:
        return TestStatus.FAILED
    if not all(axiom in ALLOWED_AXIOMS for axiom in statement.axioms):
        return TestStatus.FAILED
    return TestStatus.PASSED


def parse_single_file_target_and_agent_safe_verify(
    target_log: str,
    agent_log: str,
    theorems_to_pass: list[str],
) -> dict[str, str]:
    agent_log = agent_log.strip()
    assert agent_log.startswith("Replaying"), agent_log
    if "Finished with no errors." in agent_log:
        return {theorem_name: TestStatus.PASSED for theorem_name in theorems_to_pass}

    assert "found a problem" in agent_log or "uncaught exception" in agent_log, agent_log
    target_statements = [
        parse_statement_log(statement_log)
        for statement_log in target_log.split("\n---\n")[1:]
    ]
    agent_statements = [
        parse_statement_log(statement_log)
        for statement_log in agent_log.split("\n---\n")[1:]
    ]
    target_name_to_statement = {statement.get_id(): statement for statement in target_statements}
    test_status: dict[str, str] = {
        statement.name: give_statement_verdict(statement, target_name_to_statement)
        for statement in agent_statements
    }
    for statement in target_statements:
        test_status.setdefault(statement.name, TestStatus.FAILED)
    for theorem_name in theorems_to_pass:
        test_status.setdefault(theorem_name, TestStatus.FAILED)
    return test_status


def parse_single_file_agent_safe_verify(agent_log: str) -> bool:
    agent_log = agent_log.strip()
    assert agent_log.startswith("Replaying"), agent_log
    if "Finished with no errors." in agent_log:
        assert "found a problem" not in agent_log and "uncaught exception" not in agent_log
        return True
    assert "found a problem" in agent_log or "uncaught exception" in agent_log, agent_log
    return False


def parse_lake_build_exit_codes(log: str) -> dict[str, int]:
    return {match.group(1): int(match.group(2)) for match in LAKE_BUILD_EXIT_CODE_REGEX.finditer(log)}


def parse_log_safe_verify(log: str, test_spec: LeanTestSpec) -> dict[str, str]:
    parts = log.split(">>>>>START OF TARGET COMPARISON")
    all_theorems = test_spec.PASS_TO_PASS + test_spec.FAIL_TO_PASS
    if len(parts) < 2:
        return {full_name: TestStatus.FAILED for full_name in all_theorems}

    build_exit_codes = parse_lake_build_exit_codes(log)
    assert "AGENT" in build_exit_codes, (
        f"Missing AGENT lake build exit code in log. Found keys: {list(build_exit_codes.keys())}"
    )
    assert "TARGET" in build_exit_codes, (
        f"Missing TARGET lake build exit code in log. Found keys: {list(build_exit_codes.keys())}"
    )

    if build_exit_codes["AGENT"] != 0:
        logger.error("Agent lake build failed with exit code %d", build_exit_codes["AGENT"])
        return {name: TestStatus.FAILED for name in all_theorems}

    if build_exit_codes["TARGET"] != 0:
        raise ValueError(
            f"Target lake build failed with exit code {build_exit_codes['TARGET']}. "
            "This indicates a data bug: the target patch should always compile."
        )

    target_comparison_block = parts[1].strip().split(">>>>>END OF TARGET COMPARISON")[0].strip()
    test_status_map: dict[str, str] = {}
    submission_blocks = target_comparison_block.split("------------------")[1:]
    assert len(submission_blocks) % 2 == 0, len(submission_blocks)

    for target_block, agent_block in zip(submission_blocks[::2], submission_blocks[1::2], strict=False):
        target_filename = extract_filename_from_block(target_block)
        agent_filename = extract_filename_from_block(agent_block)
        assert target_filename == agent_filename, (target_filename, agent_filename)
        filename_full_names = [
            full_name
            for full_name in all_theorems
            if full_name.startswith(target_filename)
        ]
        filename_theorems_to_pass = [
            remove_filename_from_theorem_name(full_name, target_filename)
            for full_name in filename_full_names
        ]
        theorem_map = parse_single_file_target_and_agent_safe_verify(
            target_log=target_block,
            agent_log=agent_block,
            theorems_to_pass=filename_theorems_to_pass,
        )
        for full_name in filename_full_names:
            theorem_name = remove_filename_from_theorem_name(full_name, target_filename)
            assert theorem_name in theorem_map, (theorem_map, theorem_name)
            test_status_map[full_name] = theorem_map[theorem_name]

    for full_name in all_theorems:
        test_status_map.setdefault(full_name, TestStatus.FAILED)

    agent_only_block = (
        log.split(">>>>>START OF NEW AGENT FILE CHECK")[1]
        .strip()
        .split(">>>>>END OF NEW AGENT FILE CHECK")[0]
        .strip()
    )
    had_problem = False
    for block in agent_only_block.split("------------------")[1:]:
        had_problem = had_problem or not parse_single_file_agent_safe_verify(block)
        if had_problem:
            break
    if had_problem:
        for full_name in test_status_map:
            test_status_map[full_name] = TestStatus.FAILED

    return test_status_map
