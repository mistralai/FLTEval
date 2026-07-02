# Dataset Schema

FLTEval rows are SWE-bench-like JSON objects with a small set of Lean-specific
fields. The full dataset should be published as a Hugging Face dataset; this
repository only needs samples, schema documentation, and validation scripts.

The committed sample dataset is `data/flt_sample/test.jsonl`. It is paired with
`submissions/leanstral_sweagent_sample_0.jsonl` and
`evaluation_results/sweagent_sample_0.leanstral_sweagent_sample_0.json` to show
the dataset, submission, and aggregate report shapes. Use the directory path
`data/flt_sample` with both mini-swe-agent and FLTEval:

```bash
mini-extra swebench --subset data/flt_sample --split test ...
uv run python -m flteval.harness.run_evaluation \
  --dataset_name data/flt_sample \
  --predictions_path submissions/leanstral_sweagent_sample_0.jsonl \
  --report_dir evaluation_results \
  ...
```

## Required Fields

- `instance_id`: stable task id.
- `repo`: source repository name.
- `base_commit`: commit used by the Docker image.
- `problem_statement`: task prompt shown to agents.
- `patch`: gold solution patch, used when `--predictions_path gold` is selected.
- `test_patch`: target patch used by evaluation.
- `FAIL_TO_PASS`: theorem or declaration ids that must be proved by the submission.
- `PASS_TO_PASS`: theorem or declaration ids that must remain valid.
- `image_name` or `docker_image`: Docker image for the task.
- `install_config`: Lean and cache metadata.

## `install_config`

Required:

- `lean_version`: Lean version, with or without a leading `v`.
- `axiom_list`: SafeVerify axiom allowlist text.

Optional:

- `cache_scope`: lake cache namespace.
- `cache_rev`: lake cache artifact digest or revision.
- `allow_negation`: pass SafeVerify's negation flag for tasks that need it.

When `cache_rev` is present, `cache_scope` must also be present. The evaluator
downloads cache artifacts from:

```text
https://lake-cache.cwobject.com/{cache_scope}/{cache_rev}.tar.gz
```

## mini-swe-agent Fields

Prepared rows should also include:

- `startup_patch`: patch applied before the agent starts.
- `startup_patch_delimiter`: heredoc delimiter generated so it does not appear
  as a full line inside `startup_patch`.

The FLTEval mini-swe-agent config writes `startup_patch` to `/tmp/startup.patch`
with a single-quoted heredoc and applies it only when it contains a git diff.
It renders `FAIL_TO_PASS` declarations directly into the agent prompt.
Additional fields not referenced by the config, such as `mcp_servers`, are
ignored by mini-swe-agent's SWE-bench runner.
