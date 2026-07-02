import json

from flteval.harness.dataset import load_flt_dataset, normalize_instance


def test_normalize_instance_parses_test_lists():
    row = normalize_instance(
        {
            "instance_id": "i",
            "problem_statement": "prove it",
            "patch": "diff --git ...",
            "test_patch": "diff --git ...",
            "FAIL_TO_PASS": '["A.b"]',
            "PASS_TO_PASS": ["C.d"],
            "install_config": {"lean_version": "4.12.0", "axiom_list": "[]"},
        }
    )
    assert row["FAIL_TO_PASS"] == ["A.b"]
    assert row["PASS_TO_PASS"] == ["C.d"]
    assert row["repo"] == "ImperialCollegeLondon/FLT"


def test_load_flt_dataset_reads_split_jsonl_directory(tmp_path):
    row = {
        "instance_id": "i",
        "problem_statement": "prove it",
        "patch": "diff --git ...",
        "test_patch": "diff --git ...",
        "FAIL_TO_PASS": ["A.b"],
        "PASS_TO_PASS": [],
        "install_config": {"lean_version": "4.12.0", "axiom_list": "[]"},
    }
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir()
    (dataset_dir / "test.jsonl").write_text(json.dumps(row) + "\n")

    loaded = load_flt_dataset(str(dataset_dir), split="test")

    assert [instance["instance_id"] for instance in loaded] == ["i"]
