import json
from pathlib import Path

import pytest

from flteval.harness.constants import KEY_MODEL, KEY_PREDICTION, LOG_REPORT, RUN_EVALUATION_LOG_DIR
from flteval.harness.images import DEFAULT_IMAGE_REPOSITORY
from flteval.harness.run_evaluation import get_dataset_from_preds, reset_container_worktree


class ExecResult:
    def __init__(self, exit_code=0, output=b""):
        self.exit_code = exit_code
        self.output = output


class FakeContainer:
    def __init__(self, results):
        self.results = list(results)
        self.commands = []

    def exec_run(self, command, workdir=None, user=None):
        self.commands.append((command, workdir, user))
        return self.results.pop(0)


class FakeLogger:
    def info(self, *_args, **_kwargs):
        pass


def dataset_row(instance_id="i"):
    return {
        "instance_id": instance_id,
        "repo": "Example/FLT",
        "base_commit": "0" * 40,
        "problem_statement": "Prove it.",
        "patch": "diff --git a/A.lean b/A.lean\n",
        "test_patch": "diff --git a/A.lean b/A.lean\n",
        "FAIL_TO_PASS": ["A.t"],
        "PASS_TO_PASS": [],
        "image_name": f"{DEFAULT_IMAGE_REPOSITORY}:i",
        "install_config": {"lean_version": "4.12.0", "axiom_list": "[]"},
    }


def write_dataset(path: Path, rows):
    with path.open("w") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def test_reset_container_worktree_runs_expected_commands():
    container = FakeContainer([ExecResult(), ExecResult(output=b"HEAD"), ExecResult()])
    reset_container_worktree(container, FakeLogger())
    assert [command for command, _workdir, _user in container.commands] == [
        "git config --global --add safe.directory /testbed",
        "git reset --hard HEAD",
        "git clean -fdq",
    ]


def test_reset_container_worktree_raises_on_failure():
    container = FakeContainer([ExecResult(), ExecResult(1, b"nope")])
    with pytest.raises(RuntimeError, match="git reset"):
        reset_container_worktree(container, FakeLogger())


def test_get_dataset_from_preds_filters_empty_and_missing(tmp_path, monkeypatch):
    dataset_path = tmp_path / "dataset.jsonl"
    write_dataset(dataset_path, [dataset_row("keep"), dataset_row("empty"), dataset_row("missing")])
    predictions = {
        "keep": {"instance_id": "keep", KEY_MODEL: "m", KEY_PREDICTION: "diff"},
        "empty": {"instance_id": "empty", KEY_MODEL: "m", KEY_PREDICTION: ""},
    }
    monkeypatch.chdir(tmp_path)
    rows = get_dataset_from_preds(str(dataset_path), "test", None, predictions, "run")
    assert [row["instance_id"] for row in rows] == ["keep"]


def test_get_dataset_from_preds_skips_completed_reports(tmp_path, monkeypatch):
    dataset_path = tmp_path / "dataset.jsonl"
    write_dataset(dataset_path, [dataset_row("done")])
    predictions = {"done": {"instance_id": "done", KEY_MODEL: "m", KEY_PREDICTION: "diff"}}
    report_dir = RUN_EVALUATION_LOG_DIR / "run" / "m" / "done"
    monkeypatch.chdir(tmp_path)
    report_dir.mkdir(parents=True)
    (report_dir / LOG_REPORT).write_text(json.dumps({"done": {"resolved": True}}))

    rows = get_dataset_from_preds(str(dataset_path), "test", None, predictions, "run")
    assert rows == []


def test_get_dataset_from_preds_rejects_unknown_prediction(tmp_path):
    dataset_path = tmp_path / "dataset.jsonl"
    write_dataset(dataset_path, [dataset_row("known")])
    predictions = {"unknown": {"instance_id": "unknown", KEY_MODEL: "m", KEY_PREDICTION: "diff"}}
    with pytest.raises(ValueError, match="not found"):
        get_dataset_from_preds(str(dataset_path), "test", None, predictions, "run")
