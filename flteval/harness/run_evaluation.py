from __future__ import annotations

import argparse
import json
import resource
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PurePosixPath
from typing import Any

import docker
from tqdm.auto import tqdm

from flteval.harness.constants import (
    APPLY_PATCH_FAIL,
    APPLY_PATCH_PASS,
    DOCKER_PATCH,
    DOCKER_USER,
    DOCKER_WORKDIR,
    KEY_INSTANCE_ID,
    KEY_MODEL,
    KEY_PREDICTION,
    LOG_INSTANCE,
    LOG_REPORT,
    LOG_TEST_OUTPUT,
    RUN_EVALUATION_LOG_DIR,
    TESTS_TIMEOUT,
    UTF8,
    FLTInstance,
)
from flteval.harness.dataset import load_flt_dataset
from flteval.harness.docker_utils import (
    cleanup_container,
    close_logger,
    copy_to_container,
    exec_run_with_timeout,
    remove_existing_container,
    setup_logger,
)
from flteval.harness.grading import get_eval_report
from flteval.harness.lean import LeanTestSpec, make_test_spec, safe_container_name
from flteval.harness.predictions import predictions_by_id
from flteval.harness.reporting import make_run_report

GIT_APPLY_CMDS = [
    "git apply --verbose",
    "git apply --verbose --reject",
    "patch --batch --fuzz=5 -p1 -i",
]


def reset_container_worktree(container: Any, logger: Any) -> None:
    commands = [
        f"git config --global --add safe.directory {DOCKER_WORKDIR}",
        "git reset --hard HEAD",
        "git clean -fdq",
    ]
    for command in commands:
        result = container.exec_run(command, workdir=DOCKER_WORKDIR, user=DOCKER_USER)
        output = result.output.decode(UTF8, errors="replace")
        if output:
            logger.info("Reset command output for %s:\n%s", command, output)
        if result.exit_code != 0:
            raise RuntimeError(f"Failed to reset container worktree with `{command}`:\n{output}")


def _write_failure_report(
    report_path: Path,
    test_spec: LeanTestSpec,
    pred: dict[str, str],
    patch_applied: bool,
) -> None:
    instance_id = test_spec.instance_id
    report = {
        instance_id: {
            "patch_is_None": pred.get(KEY_PREDICTION) is None,
            "patch_exists": pred.get(KEY_PREDICTION) is not None,
            "patch_successfully_applied": patch_applied,
            "resolved": False,
        }
    }
    report_path.write_text(json.dumps(report, indent=2))


def run_instance(
    test_spec: LeanTestSpec,
    pred: dict[str, str],
    client: Any,
    run_id: str,
    timeout: int | None,
    pull_images: bool = False,
) -> dict[str, bool]:
    instance_id = test_spec.instance_id
    model_name = pred.get(KEY_MODEL, "unknown").replace("/", "__")
    log_dir = RUN_EVALUATION_LOG_DIR / run_id / model_name / instance_id
    report_path = log_dir / LOG_REPORT
    if report_path.exists():
        existing_report = json.loads(report_path.read_text())
        return {"completed": True, "resolved": bool(existing_report[instance_id]["resolved"])}

    log_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logger(instance_id, log_dir / LOG_INSTANCE)
    container = None
    eval_completed = False
    report: dict = {}
    patch_applied = False

    try:
        if pull_images:
            logger.info("Pulling image %s", test_spec.image)
            client.images.pull(test_spec.image)

        container_name = safe_container_name(instance_id, run_id)
        remove_existing_container(client, container_name)
        container = client.containers.create(
            image=test_spec.image,
            command="/bin/bash -lc 'tail -f /dev/null'",
            name=container_name,
            detach=True,
            tty=True,
            working_dir=DOCKER_WORKDIR,
            user=DOCKER_USER,
        )
        container.start()
        logger.info("Container started: %s", container.id)
        reset_container_worktree(container, logger)

        patch_file = log_dir / "patch.diff"
        patch_file.write_text(pred.get(KEY_PREDICTION) or "")
        copy_to_container(container, patch_file, PurePosixPath(DOCKER_PATCH))

        last_output = ""
        for git_apply_cmd in GIT_APPLY_CMDS:
            result = container.exec_run(
                f"{git_apply_cmd} {DOCKER_PATCH}",
                workdir=DOCKER_WORKDIR,
                user=DOCKER_USER,
            )
            last_output = result.output.decode(UTF8, errors="replace")
            if result.exit_code == 0:
                logger.info("%s:\n%s", APPLY_PATCH_PASS, last_output)
                patch_applied = True
                break
            logger.info("Failed to apply patch with %s:\n%s", git_apply_cmd, last_output)

        if not patch_applied:
            logger.info("%s:\n%s", APPLY_PATCH_FAIL, last_output)
            test_output_path = log_dir / LOG_TEST_OUTPUT
            test_output_path.write_text(f"{APPLY_PATCH_FAIL}\n{last_output}")
            _write_failure_report(report_path, test_spec, pred, patch_applied=False)
            return {"completed": True, "resolved": False}

        git_diff_before = (
            container.exec_run("git -c core.fileMode=false diff", workdir=DOCKER_WORKDIR)
            .output.decode(UTF8, errors="replace")
            .strip()
        )
        (log_dir / "git_diff_before.txt").write_text(git_diff_before)

        eval_file = log_dir / "eval.sh"
        eval_file.write_text(test_spec.eval_script)
        copy_to_container(container, eval_file, PurePosixPath("/eval.sh"))

        test_output, timed_out, total_runtime = exec_run_with_timeout(
            container,
            "/bin/bash /eval.sh",
            timeout,
        )
        logger.info("Test runtime: %.2f seconds", total_runtime)
        test_output_path = log_dir / LOG_TEST_OUTPUT
        if timed_out:
            test_output += f"\n\n{TESTS_TIMEOUT}: {timeout} seconds exceeded."
        test_output_path.write_text(test_output)

        git_diff_after = (
            container.exec_run("git -c core.fileMode=false diff", workdir=DOCKER_WORKDIR)
            .output.decode(UTF8, errors="replace")
            .strip()
        )
        (log_dir / "git_diff_after.txt").write_text(git_diff_after)
        if git_diff_after != git_diff_before:
            logger.info("Git diff changed after eval script")

        report = get_eval_report(test_spec, pred, test_output_path, include_tests_status=True)
        report_path.write_text(json.dumps(report, indent=2))
        eval_completed = True
        return {
            "completed": True,
            "resolved": bool(report.get(instance_id, {}).get("resolved", False)),
        }
    except Exception:
        logger.info(traceback.format_exc())
        if not report_path.exists():
            _write_failure_report(report_path, test_spec, pred, patch_applied=patch_applied)
        return {"completed": eval_completed, "resolved": False}
    finally:
        cleanup_container(container, logger)
        close_logger(logger)


def get_dataset_from_preds(
    dataset_name: str,
    split: str,
    instance_ids: list[str] | None,
    predictions: dict[str, dict[str, str]],
    run_id: str,
    exclude_completed: bool = True,
) -> list[FLTInstance]:
    dataset = load_flt_dataset(dataset_name, split)
    dataset_ids = {row[KEY_INSTANCE_ID] for row in dataset}
    prediction_ids = set(predictions)
    unknown = prediction_ids - dataset_ids
    if unknown:
        raise ValueError(f"Some prediction IDs were not found in dataset: {sorted(unknown)}")

    if instance_ids:
        missing_preds = set(instance_ids) - prediction_ids
        if missing_preds:
            print(f"Warning: Missing predictions for {len(missing_preds)} requested instance IDs.")
        wanted = set(instance_ids)
        dataset = [row for row in dataset if row[KEY_INSTANCE_ID] in wanted]

    filtered: list[FLTInstance] = []
    for row in dataset:
        instance_id = row[KEY_INSTANCE_ID]
        if instance_id not in predictions:
            continue
        pred = predictions[instance_id]
        if pred[KEY_PREDICTION] in ["", None]:
            continue
        report_file = (
            RUN_EVALUATION_LOG_DIR
            / run_id
            / pred[KEY_MODEL].replace("/", "__")
            / instance_id
            / LOG_REPORT
        )
        if exclude_completed and report_file.exists():
            continue
        filtered.append(row)
    return filtered


def run_instances(
    predictions: dict[str, dict[str, str]],
    instances: list[FLTInstance],
    max_workers: int,
    run_id: str,
    timeout: int | None,
    pull_images: bool,
) -> None:
    client = docker.from_env()
    test_specs = [make_test_spec(instance) for instance in instances]
    payloads = [
        (test_spec, predictions[test_spec.instance_id], client, run_id, timeout, pull_images)
        for test_spec in test_specs
    ]
    print(f"Running {len(payloads)} instances...")

    stats = {"resolved": 0, "unresolved": 0, "error": 0}
    with tqdm(total=len(payloads), desc="Evaluation", postfix=stats) as pbar:
        if max_workers <= 1:
            for payload in payloads:
                result = run_instance(*payload)
                _update_stats(stats, result)
                pbar.set_postfix(stats)
                pbar.update()
        else:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(run_instance, *payload) for payload in payloads]
                for future in as_completed(futures):
                    try:
                        result = future.result()
                    except Exception:
                        traceback.print_exc()
                        result = {"completed": False, "resolved": False}
                    _update_stats(stats, result)
                    pbar.set_postfix(stats)
                    pbar.update()


def _update_stats(stats: dict[str, int], result: dict[str, bool]) -> None:
    if not result.get("completed"):
        stats["error"] += 1
    elif result.get("resolved"):
        stats["resolved"] += 1
    else:
        stats["unresolved"] += 1


def main(
    dataset_name: str,
    split: str,
    predictions_path: str,
    instance_ids: list[str] | None,
    max_workers: int,
    run_id: str,
    timeout: int | None,
    report_dir: str,
    open_file_limit: int,
    pull_images: bool,
) -> Path:
    assert run_id, "run_id must be non-empty"
    resource.setrlimit(resource.RLIMIT_NOFILE, (open_file_limit, open_file_limit))

    predictions = predictions_by_id(predictions_path, dataset_name, split)
    full_dataset = load_flt_dataset(dataset_name, split, instance_ids)
    instances = get_dataset_from_preds(dataset_name, split, instance_ids, predictions, run_id)

    if instances:
        run_instances(predictions, instances, max_workers, run_id, timeout, pull_images)
    else:
        print("No instances to run.")

    return make_run_report(predictions, full_dataset, run_id, Path(report_dir))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run FLTEval Docker evaluation.")
    parser.add_argument("-d", "--dataset_name", required=True, help="HF dataset name or local JSON/JSONL.")
    parser.add_argument("-s", "--split", default="test", help="Dataset split.")
    parser.add_argument("-p", "--predictions_path", required=True, help="Path to .json/.jsonl predictions or gold.")
    parser.add_argument("-i", "--instance_ids", nargs="+", help="Instance IDs to run.")
    parser.add_argument("--max_workers", type=int, default=4)
    parser.add_argument("--run_id", required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--report_dir", default=".")
    parser.add_argument("--open_file_limit", type=int, default=4096)
    parser.add_argument("--pull_images", action="store_true")
    return parser


def cli_main() -> None:
    args = build_parser().parse_args()
    main(**vars(args))


if __name__ == "__main__":
    cli_main()
